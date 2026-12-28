"""v0.11: English reports. The report language follows the language of the assistant's reasons."""
import json
import re
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "ai-check" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "load-forecast-en"
sys.path.insert(0, str(SCRIPTS))

import ai_batch  # noqa: E402
import ai_check  # noqa: E402
import report_lang  # noqa: E402

CJK = re.compile(r"[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")


def pdf_text(path):
    pypdf = pytest.importorskip("pypdf")
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(path).pages)


def body_of(html_path):
    return re.sub(r"<style>.*?</style>", "", Path(html_path).read_text(encoding="utf-8"), flags=re.S)


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture()
def english(tmp_path):
    scan = ai_check.scan_docx(EXAMPLE / "paper.md")
    return write(tmp_path / "scan.json", scan), EXAMPLE / "results.json"


def judged(scan, reason, value=0.6, signals=("泛化套话",)):
    return {"results": [{"chunkId": c["chunkId"], "aigcValue": value, "verdict": "suspicious", "sensitivity": "medium", "reason": reason, "signals": list(signals)}
                        for c in scan["chunks"]]}


def test_english_reasons_give_an_english_report(english, tmp_path):
    out = ai_check.generate_report(*english, tmp_path / "r", target=0.2, chapter_target=0.4)
    assert out["reportLanguage"] == "en" and not out["pdfError"]
    page, pdf = body_of(out["htmlPath"]), pdf_text(out["pdfPath"])
    assert not CJK.search(page) and not CJK.search(pdf)
    for text in (page, pdf):
        assert "AI rate (reference)" in text and "Where the flagged passages are" in text and "High risk" in text
        assert "Stock claim: words LLMs overuse" in text  # the script's Chinese signal name, translated
        assert "Not checked: references" in text
    assert '<html lang="en">' in page


def test_every_section_of_the_english_report_is_english(english, tmp_path):
    """Leftovers, repeated sentences, partial coverage, comparison, structure notes and a converted source, all at once."""
    scan = json.loads(english[0].read_text(encoding="utf-8"))
    first = ai_check.generate_report(*english, tmp_path / "first")
    scan["generationResidue"] = [{"kind": kind, "label": label, "text": "as an AI model"} for kind, label in ai_check.RESIDUE_KINDS.items()]
    scan["internalRepetition"] = [{"first": {"text": "One sentence.", "chunkId": "chunk-0001", "sectionTitle": "Abstract"},
                                   "second": {"text": "One sentence!", "chunkId": "chunk-0002", "sectionTitle": "1 Introduction"}, "similarity": 0.97}]
    scan["skipped"] = [{"kind": kind, "label": label, "paragraphs": 2, "chars": 30, "sample": ""} for kind, label in ai_check.SKIPPED_LABELS.items() if kind != "short"][:8]
    scan["structureWarnings"] = [{"code": "no_headings", "message": "没有识别到章节标题，请套用“标题 1/标题 2”样式。/ No chapter headings were recognised."},
                                 {"code": "x", "message": "有的章标题没有识别到。 / Some headings were inferred."}]
    scan["convertedFrom"] = {"path": "C:\\papers\\draft.doc", "converter": "Word"}
    results = json.loads(english[1].read_text(encoding="utf-8"))
    results["judge"] = "another assistant"
    results["results"] = results["results"][:6]
    out = ai_check.generate_report(write(tmp_path / "scan2.json", scan), write(tmp_path / "res2.json", results), tmp_path / "second",
                                   allow_partial=True, previous=Path(first["summaryPath"]), target=0.9)
    page, pdf = body_of(out["htmlPath"]), pdf_text(out["pdfPath"])
    assert not CJK.findall(page) and not CJK.findall(pdf)
    flat = re.sub(r"\s+", " ", pdf)
    for expected in ("Only ", "converted to .docx with Word", "Compared with the last self-check", "judged by different models", "Citation marker of an AI tool",
                     "Repeated sentences (1)", "Structure: Some headings were inferred.", "Not judged", ": met"):
        assert expected in flat, expected
    assert not CJK.search(out["delta"]["note"] + out["target"]["note"])


def test_chinese_reasons_keep_the_chinese_report_for_an_english_paper(english, tmp_path):
    scan = json.loads(english[0].read_text(encoding="utf-8"))
    results = write(tmp_path / "zh.json", judged(scan, "开头两句放在任何论文里都成立，缺少 baseline 对比"))
    out = ai_check.generate_report(english[0], results, tmp_path / "r")
    assert out["reportLanguage"] == "zh"
    assert "AI率（参考值）" in body_of(out["htmlPath"]) and "疑似片段分布" in pdf_text(out["pdfPath"])
    forced = ai_check.generate_report(english[0], results, tmp_path / "r2", lang="en")
    assert forced["reportLanguage"] == "en" and "AI rate (reference)" in body_of(forced["htmlPath"])


def test_without_reasons_the_language_of_the_paper_decides(english, tmp_path):
    scan = json.loads(english[0].read_text(encoding="utf-8"))
    out = ai_check.generate_report(english[0], write(tmp_path / "none.json", judged(scan, "", 0.1, ())), tmp_path / "r")
    assert out["reportLanguage"] == "en" and "nothing was flagged" in body_of(out["htmlPath"])
    chinese = ai_check.scan_docx(FIXTURES / "thesis.md")
    out = ai_check.generate_report(write(tmp_path / "zh.scan.json", chinese), write(tmp_path / "zh.json", judged(chinese, "", 0.1, ())), tmp_path / "r2")
    assert out["reportLanguage"] == "zh"
    assert report_lang.language() == "zh"  # nothing sticks after a report


def test_every_label_of_the_script_has_an_english_name():
    labels = [label for label, _ in ai_check.TEMPLATE_PATTERNS + ai_check.GENERIC_CLAIM_PATTERNS + ai_check.EVIDENCE_MARKER_PATTERNS]
    labels += [*ai_check.SKIPPED_LABELS.values(), *ai_check.RESIDUE_KINDS.values(), *ai_check.SECTION_LABELS.values()]
    labels += [tier[2] for tier in ai_check.RISK_TIERS] + [ai_check.CLEAR_TIER[1], ai_check.UNJUDGED_TIER[1]]
    source = (SCRIPTS / "ai_check.py").read_text(encoding="utf-8")
    start = source.index("def scan_trace_features(")
    body = source[start:source.index("\ndef ", start + 10)]
    labels += [m for m in re.findall(r'"([\u4e00-\u9fff]{4,12})"', body)]
    assert len(labels) > 60
    with report_lang.using("en"):
        left = [label for label in labels if CJK.search(report_lang.T(label))]
    assert left == []


def test_labels_with_a_prefix_and_unknown_labels():
    T = report_lang.T
    assert T("泛化套话:LLM 高频词") == "泛化套话:LLM 高频词"
    with report_lang.using("en"):
        assert T("泛化套话:重要意义套话/LLM 高频词") == 'Stock claim: "great significance", words LLMs overuse'
        assert T("模板表达:In conclusion/summary") == "Template phrase: In conclusion/summary"
        assert T("句首重复:we/the") == "Repeated sentence opener: we/the"
        assert T("my own signal") == "my own signal"


def test_word_comments_follow_the_language(tmp_path):
    docx = pytest.importorskip("docx")
    if not hasattr(docx.document.Document, "add_comment"):
        pytest.skip("python-docx >= 1.2 is needed")
    doc = docx.Document()
    doc.add_heading("1 Introduction", 1)
    doc.add_paragraph("In recent years, the realm of building energy management has witnessed unprecedented growth, underscoring the need for robust and scalable solutions in every sector.")
    doc.save(tmp_path / "paper.docx")
    scan = ai_check.scan_docx(tmp_path / "paper.docx")
    results = write(tmp_path / "res.json", judged(scan, "General claims without a source.", 0.8, ("泛化套话:LLM 高频词", "句式节奏过于均匀")))
    out = ai_check.generate_report(write(tmp_path / "scan.json", scan), results, tmp_path / "r")
    text = "\n".join(p.text for c in docx.Document(out["annotatedDocxPath"]).comments for p in c.paragraphs)
    assert "AI-check reference value 80.0% (suspicious)" in text and "Reason: General claims" in text and not CJK.search(text)
    assert ai_check.main(["annotate", str(tmp_path / "scan.json"), str(results), "--out", str(tmp_path / "zh.docx"), "--lang", "zh"]) == 0
    text = "\n".join(p.text for c in docx.Document(tmp_path / "zh.docx").comments for p in c.paragraphs)
    assert "AI-check 参考值 80.0%" in text


def test_batch_summary_is_english_only_when_every_report_is(tmp_path):
    papers = tmp_path / "papers"
    papers.mkdir()
    (papers / "a.md").write_text((EXAMPLE / "paper.md").read_text(encoding="utf-8"), encoding="utf-8")
    manifest = ai_batch.batch_scan(papers, tmp_path / "out")
    entry = manifest["documents"][0]
    scan = json.loads(Path(entry["scanPath"]).read_text(encoding="utf-8"))
    write(Path(entry["resultsPath"]), judged(scan, "General claims without a source."))
    out = ai_batch.batch_report(tmp_path / "out", rate_target=0.2)
    page = body_of(out["summaryHtml"])
    assert out["reportLanguage"] == "en" and not CJK.search(page)
    assert "Section to revise first" in page and "not met" in page
    out = ai_batch.batch_report(tmp_path / "out", lang="zh")
    assert "批量自查汇总" in body_of(out["summaryHtml"])


def test_english_text_is_cut_between_words_in_both_languages(english, tmp_path):
    out = ai_check.generate_report(*english, tmp_path / "r", target=0.1, lang="zh")
    text = json.loads(english[0].read_text(encoding="utf-8"))["chunks"]
    starts = [re.sub(r"\s+", " ", c["text"]) for c in text]
    for item in out["revisionPlan"]:
        whole = next(s for s in starts if s.startswith(item["excerpt"]))
        assert len(item["excerpt"]) <= 90 and whole[len(item["excerpt"])] == " "
    lines = pdf_text(out["pdfPath"]).split("\n")
    words = set(re.findall(r"[a-z]{6,}", " ".join(starts).lower()))
    ends = [re.search(r"([a-z]+)\s*$", line) for line in lines if line.startswith(("In recent years", "In conclusion, this study"))]
    assert ends and all(m is None or m.group(1) in words or len(m.group(1)) < 6 for m in ends)


def test_command_line_language_option(english, tmp_path, capsys):
    assert ai_check.main(["report", str(english[0]), str(english[1]), "--out-dir", str(tmp_path / "r"), "--lang", "zh"]) == 0
    assert json.loads(capsys.readouterr().out)["reportLanguage"] == "zh"
    with pytest.raises(SystemExit):
        ai_check.main(["report", str(english[0]), str(english[1]), "--out-dir", str(tmp_path / "r"), "--lang", "fr"])


def test_english_signal_examples_are_cut_between_words() -> None:
    short = "The results demonstrate that the model is robust across all scenarios."
    assert ai_check.signal_excerpt(short) == short
    long = "The results clearly demonstrate that the proposed model is highly robust and generalises well across all scenarios."
    head, tail = ai_check.signal_excerpt(long).split("…")
    assert long.startswith(head + " ") and long.endswith(" " + tail) and len(head + tail) <= 70
    assert ai_check.signal_excerpt("一" * 40) == "一" * 16 + "…" + "一" * 16
