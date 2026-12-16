from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai-check" / "scripts"))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ai_check = load_module("ai_check", ROOT / "ai-check" / "scripts" / "ai_check.py")
source_formats = load_module("source_formats", ROOT / "ai-check" / "scripts" / "source_formats.py")

SENTENCE = "The {} study number {} describes how the scheduler assigns each incoming job to a worker node and records the outcome of that run."
ENTRIES = [f"{i}. Smith J, Brown K. A study of scheduling part {i}. Journal of Systems, 2019, 12(3): 45-52." for i in range(1, 9)]


def prose(topic: str, count: int = 4) -> list[str]:
    return [SENTENCE.format(topic, i) for i in range(count)]


def scan_lines(tmp_path: Path, lines: list[str], name: str = "paper.txt", **options) -> dict:
    path = tmp_path / name
    path.write_text("\n\n".join(lines) + "\n", encoding="utf-8")
    return ai_check.scan_docx(path, **options)


def scan_tex(tmp_path: Path, body: str, head: str = "\\title{A \\emph{B} C}", **options) -> dict:
    path = tmp_path / "main.tex"
    path.write_text(f"\\documentclass{{article}}\n{head}\n\\begin{{document}}\n{body}\n\\end{{document}}\n", encoding="utf-8")
    return ai_check.scan_docx(path, **options)


def titles(scan: dict) -> list[str]:
    return list(dict.fromkeys(chunk["chapterTitle"] for chunk in scan["chunks"]))


def body(scan: dict) -> str:
    return "\n".join(chunk["text"] for chunk in scan["chunks"])


def skipped(scan: dict) -> dict[str, int]:
    return {entry["kind"]: entry["chars"] for entry in scan["skipped"]}


def warnings(scan: dict) -> list[str]:
    return [entry["code"] for entry in scan["structureWarnings"]]


# ---------------------------------------------------------------------------
# LaTeX: text that used to disappear
# ---------------------------------------------------------------------------


def test_line_break_with_length_is_not_display_math(tmp_path):
    text = (
        "\\section{Model}\nThe first paragraph explains the model in plain words.\n"
        "\\begin{align*}\na &= b \\\\[4pt]\nc &= d\n\\end{align*}\n"
        "\\section{Simulation}\nThe simulation section must not disappear.\n\\[ x = y \\]\n"
        "\\section{Discussion}\nThe discussion section must not disappear either.\n"
    )
    scan = scan_tex(tmp_path, text)
    assert titles(scan) == ["Model", "Simulation", "Discussion"]
    assert "must not disappear either" in body(scan)
    assert "x = y" not in body(scan) and "4pt" not in body(scan)


def test_display_math_is_still_removed_inside_a_paragraph(tmp_path):
    scan = scan_tex(tmp_path, "\\section{Model}\nBefore the formula we say this.\n\\[ q = r \\]\nAfter it we say that. A break \\\\\\[ u = v \\] ends here.\n")
    assert "q = r" not in body(scan) and "u = v" not in body(scan)
    assert "Before the formula" in body(scan) and "After it we say that" in body(scan)


@pytest.mark.parametrize("command, title", [
    ("\\section{Simulation}\\label{sec:sim}", "Simulation"),
    ("\\section{Variance of $\\hat{\\Delta}$}\\label{s4}", "Variance of $\\hat{\\Delta}$"),
    ("\\section{Analysis \\& Discussion}", "Analysis & Discussion"),
    ("\\section*{The \\textbf{bold} part}", "The bold part"),
    ("\\section[Short]{Long title}", "Long title"),
])
def test_section_titles(tmp_path, command, title):
    scan = scan_tex(tmp_path, f"{command}\n" + "\n\n".join(prose("title", 2)))
    assert titles(scan) == [title]


def test_run_in_paragraph_heading_keeps_its_sentence(tmp_path):
    text, _ = source_formats.read_latex_text(_tex(tmp_path, "\\section{Setup}\n\\paragraph{Data.} We use \\textbf{X} and \\cite{y} in every run.\n"))
    lines = [source_formats.parse_heading(line) or (None, line) for line in text.split("\n")]
    assert (5, "Data.") in lines
    assert "We use \\textbf{X} and \\cite{y} in every run." in [line for level, line in lines if level is None]


def _tex(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "main.tex"
    path.write_text(f"\\documentclass{{article}}\n\\begin{{document}}\n{text}\n\\end{{document}}\n", encoding="utf-8")
    return path


def test_unclosed_float_does_not_swallow_the_next_sections(tmp_path):
    scan = scan_tex(tmp_path, "\\section{Method}\nThe method is described here in one sentence.\n\\begin{figure}\n\\caption{A}\n\\section{Results}\nThe results are described here in one sentence.\n")
    assert titles(scan) == ["Method", "Results"]
    assert "latex_unclosed_environment" in warnings(scan)
    assert "extraction" not in scan  # that key means "read from a PDF"
    code = scan_tex(tmp_path, "\\section{Method}\nThe method is described here in one sentence.\n\\begin{verbatim}\n\\section{x}\n\\end{verbatim}\nStill the method after the listing.\n")
    assert titles(code) == ["Method"] and "latex_unclosed_environment" not in warnings(code)


def test_words_after_the_end_of_an_environment_are_kept(tmp_path):
    scan = scan_tex(tmp_path, "\\section{Method}\nWe compute\n\\begin{equation}\na = b\n\\end{equation} where $x$ is the input of the network.\n")
    assert "where $x$ is the input of the network." in body(scan)
    assert "a = b" not in body(scan)


# ---------------------------------------------------------------------------
# LaTeX: appendix is listed, and judged on request
# ---------------------------------------------------------------------------


def test_text_after_the_bibliography_is_listed_as_appendix(tmp_path):
    text = "\\section{Intro}\n" + "\n\n".join(prose("intro")) + "\n\\section{Method}\n" + "\n\n".join(prose("method")) + "\n\\bibliography{refs}\n\\section{Extra experiments}\nThe extra experiments repeat the main ones with a larger cluster.\n\\subsection{Details}\nMore details.\n"
    scan = scan_tex(tmp_path, text)
    assert titles(scan) == ["Intro", "Method"]
    assert "extra experiments repeat" not in body(scan) and skipped(scan)["appendix"] > 50
    everything = scan_tex(tmp_path, text, include_appendix=True)
    assert "extra experiments repeat" in body(everything)


def test_no_appendix_entry_when_nothing_follows(tmp_path):
    scan = scan_tex(tmp_path, "\\section{Intro}\n" + "\n\n".join(prose("intro")) + "\n\\bibliographystyle{plain}\n\\bibliography{refs}\n")
    assert "appendix" not in skipped(scan)
    assert "Appendix" not in source_formats.read_latex_text(tmp_path / "main.tex")[0]


# ---------------------------------------------------------------------------
# Numbered references / acknowledgements headings
# ---------------------------------------------------------------------------


def test_numbered_references_and_acknowledgements_are_not_body(tmp_path):
    scan = scan_lines(tmp_path, ["1 Introduction", *prose("intro"), "2 Methods", *prose("methods"), "3 Acknowledgements", "We thank the cluster team for their patient help.", "4 References", *ENTRIES])
    assert titles(scan) == ["1 Introduction", "2 Methods"]
    assert "Smith J" not in body(scan) and "We thank" not in body(scan)
    assert {"references", "acknowledgements"} <= set(skipped(scan))


@pytest.mark.parametrize("line, kind", [
    ("8 References", "references"), ("VI. REFERENCES", "references"), ("七、参考文献", "references"), ("第六章 参考文献", "references"),
    ("3D Reconstruction", "body"), ("2 References to earlier work", "body"),
])
def test_numbered_back_matter_titles(line, kind):
    assert (ai_check.infer_section_type(line) == "references") == (kind == "references")


def test_numbered_items_after_the_last_reference_list_do_not_reopen_the_body(tmp_path):
    chapters = [line for i, name in enumerate(["Introduction", "Methods", "Results", "Discussion", "Conclusion"], 1) for line in (f"{i} {name}", *prose(name.lower(), 3))]
    tail = ["5. Ablation studies with different backbones", *prose("ablation", 3), "8. An investigation into the batch size", *prose("batch", 3), "6. Effect of the encoder, 2023 version", *prose("encoder", 3)]
    scan = scan_lines(tmp_path, [*chapters, "References", *ENTRIES, *tail])
    assert len(titles(scan)) == 5
    assert "ablation study" not in body(scan) and "batch study" not in body(scan) and "encoder study" not in body(scan)


LONG = ["1 Introduction", "2 Design and Implementation of the Proposed Job Scheduling Algorithm", "3 Evaluation of the Scheduler on Heterogeneous Cluster Workloads", "4 Conclusion and Future Work"]


@pytest.mark.parametrize("lists", [3, 4])
def test_thesis_with_a_reference_list_per_chapter_keeps_every_chapter(tmp_path, lists):
    lines = []
    for number, title in enumerate(LONG):
        lines += [title, *prose(f"part{number}")]
        if number < lists:
            lines += ["References", *ENTRIES]
    scan = scan_lines(tmp_path, lines)
    assert titles(scan) == LONG
    assert all(body(scan).count(f"part{number} study") == 4 for number in range(4))
    assert "Smith J" not in body(scan)


# ---------------------------------------------------------------------------
# First-run papercuts
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("head, title", [
    ("\\title{\\begin{center} Graph Networks \\end{center}\\vspace{-10mm}}", "Graph Networks"),
    ("\\title{\\raisebox{-0.20em}[0pt][0pt]{\\includegraphics[height=1em]{figures/icon}}\\,PaperName: A Study}", "PaperName: A Study"),
    ("\\twocolumn[\\icmltitle{Path Planning for Robots}]", "Path Planning for Robots"),
    ("\\title{A \\emph{B} C}", "A B C"),
])
def test_document_titles(tmp_path, head, title):
    scan = scan_tex(tmp_path, "\\section{Intro}\n" + "\n\n".join(prose("intro", 2)), head=head)
    assert scan["documentTitle"] == title


def test_a_scan_without_body_text_says_so(tmp_path):
    assert warnings(scan_lines(tmp_path, [""])) == ["no_body_text"]
    assert "no_body_text" not in warnings(scan_lines(tmp_path, ["1 Introduction", *prose("intro")]))


def test_report_stdout_leaves_chunk_values_in_the_file(tmp_path, capsys):
    scan = scan_lines(tmp_path, ["1 Introduction", *prose("intro")])
    scan_path, results_path = tmp_path / "scan.json", tmp_path / "results.json"
    scan_path.write_text(json.dumps(scan, ensure_ascii=False), encoding="utf-8")
    results_path.write_text(json.dumps({"results": [{"chunkId": chunk["chunkId"], "sensitivity": "low", "aigcValue": 0.1, "reason": "ok"} for chunk in scan["chunks"]]}), encoding="utf-8")
    assert ai_check.main(["report", str(scan_path), str(results_path), "--out-dir", str(tmp_path / "out")]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert "chunkValues" not in printed and "chapterRates" in printed
    assert json.loads(Path(printed["summaryPath"]).read_text(encoding="utf-8"))["chunkValues"]
