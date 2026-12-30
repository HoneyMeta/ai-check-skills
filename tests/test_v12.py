"""v0.12: --own-writing compares the signals with papers the same author wrote earlier."""
import json
import re
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "ai-check" / "scripts"
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ai_check  # noqa: E402
import own_writing  # noqa: E402
from earlier_writing import earlier_text  # noqa: E402

CJK = re.compile(r"[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")
MARKER = {"en": "The quokka enclosure was never measured by anybody.", "zh": "短尾矮袋鼠馆从来没有人去测量过。"}
AI_EN = ("In today's rapidly evolving landscape, monitoring plays a crucial role, underscoring the need for robust solutions. It is worth noting that leveraging "
         "cutting-edge methods fosters a holistic understanding of the intricate interplay between pumps and people, paving the way for a seamless future in every single building.")
AI_ZH = ("随着人工智能技术的不断发展，设备监测具有重要的理论意义和现实价值，已经成为研究热点。综上所述，本方法能够显著提升管理水平，为智慧校园赋能，"
         "在数字经济时代背景下展现出广阔的应用前景，并为相关研究提供了新的思路。")


def body_of(html_path):
    return re.sub(r"<style>.*?</style>", "", Path(html_path).read_text(encoding="utf-8"), flags=re.S)


def pdf_text(path):
    pypdf = pytest.importorskip("pypdf")
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(path).pages)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text, ensure_ascii=False), encoding="utf-8")
    return path


def new_paper(lang):
    """Mostly in the author's old style, with four passages of another kind."""
    parts = earlier_text(lang, 9000 if lang == "en" else 5000, 77).split("\n")
    head = "## {} " + ("讨论" if lang == "zh" else "Discussion")
    return "\n".join(parts) + "\n" + "\n\n".join(f"{head.format(20 + i)} {i}\n\n{AI_ZH if lang == 'zh' else AI_EN}" for i in range(4)) + "\n"


def judged(scan, reason, value=0.6):
    return {"results": [{"chunkId": c["chunkId"], "aigcValue": value, "verdict": "suspicious", "sensitivity": "medium", "reason": reason, "signals": ["泛化套话", "模板表达"]} for c in scan["chunks"]]}


@pytest.fixture(scope="module", params=["en", "zh"])
def compared(request, tmp_path_factory):
    lang, folder = request.param, tmp_path_factory.mktemp(request.param)
    size = 12000 if lang == "en" else 7000
    old = [write(folder / "old" / f"old{seed}.md", earlier_text(lang, size, seed) + "\n" + MARKER[lang] * 3 + "\n") for seed in (1, 2)]
    paper = write(folder / "paper.md", new_paper(lang))
    return lang, folder, paper, old, ai_check.scan_docx(paper, own_writing=old)


def test_habits_and_departures(compared):
    lang, _folder, _paper, _old, scan = compared
    block = scan["ownWriting"]
    assert block["status"] == "compared" and block["language"] == lang and [d["used"] for d in block["documents"]] == [True, True]
    status = {row["signal"]: row["status"] for row in block["signals"]}
    assert status["连接词密集"] == "habit" and status["泛化套话"] == "departs"
    if lang == "zh":
        assert status["模板表达:不仅而且对称句"] == "habit" and status["模板表达:随着发展开头"] == "departs"
    ai = [c for c in scan["chunks"] if ("crucial role" if lang == "en" else "赋能") in c["text"]]
    assert len(ai) == 4 and all(any(s.startswith("泛化套话:") for s in c["ownWriting"]["departs"]) for c in ai)
    linked = [c for c in scan["chunks"] if "连接词密集" in c["traceFeatures"]["riskSignals"]]
    assert linked and all("连接词密集" in c["ownWriting"]["habit"] for c in linked)
    row = next(r for r in block["signals"] if r["signal"] == "泛化套话")
    assert row["paperPassages"] == 4 and row["earlierPassages"] == 0 and row["paperPer10kChars"] > 0
    assert block["earlier"]["chars"] == sum(d["chars"] for d in block["documents"]) and block["earlier"]["sentenceLength"]["mean"] > 5


def test_old_text_is_never_copied(compared, tmp_path):
    lang, _folder, paper, old, scan = compared
    ai_check.write_sheets(scan, tmp_path / "packs")
    reason = "太笼统，放在哪都成立" if lang == "zh" else "Too general."
    out = ai_check.generate_report(write(tmp_path / "scan.json", scan), write(tmp_path / "res.json", judged(scan, reason)), tmp_path / "r")
    written = "".join(f.read_text(encoding="utf-8") for f in tmp_path.rglob("*.*") if f.suffix in (".json", ".md", ".html"))
    marker = MARKER[lang][:14]
    assert marker in old[0].read_text(encoding="utf-8") and marker not in written and marker not in pdf_text(out["pdfPath"])
    own = "".join(old[0].read_text(encoding="utf-8").split())
    mine = "".join(paper.read_text(encoding="utf-8").split())
    flat = "".join(written.split())
    assert not [own[i:i + 60] for i in range(0, len(own) - 60, 60) if own[i:i + 60] in flat and own[i:i + 60] not in mine]
    assert str(old[0].parent) not in written  # file names only, no folders


def test_judging_packs_show_the_comparison(compared, tmp_path):
    _lang, _folder, _paper, _old, scan = compared
    ai_check.write_sheets(scan, tmp_path)
    text = (tmp_path / "judge-01.md").read_text(encoding="utf-8")
    assert "已和作者以往文章对比" in text and "- 作者以往就常用：" in text
    assert re.search(r"- 比作者以往明显多：.*（以往 0/\d+ 段，本文 \d+/\d+ 段", "".join(f.read_text(encoding="utf-8") for f in tmp_path.glob("*.md")))


def test_report_section_in_both_languages_and_same_rate(compared, tmp_path):
    lang, _folder, paper, _old, scan = compared
    plain = ai_check.scan_docx(paper)
    results = write(tmp_path / "res.json", judged(scan, "Too general."))
    before = ai_check.generate_report(write(tmp_path / "plain.json", plain), results, tmp_path / "p", lang="en")
    out = ai_check.generate_report(write(tmp_path / "scan.json", scan), results, tmp_path / "en", lang="en")
    assert (out["aiRate"], out["fragmentCount"]) == (before["aiRate"], before["fragmentCount"]) and "earlier writing" not in body_of(before["htmlPath"])
    assert not out["pdfError"] and "ownWriting" not in before
    for text in (body_of(out["htmlPath"]), re.sub(r"\s+", " ", pdf_text(out["pdfPath"]))):
        start = text.index("Compared with the author")
        part = text[start:text.index("Flagged passages", start)].partition("Repeated sentences")[0]  # that section quotes the paper
        assert "old1.md" in part and "Clearly more" in part and "Already common" in part and "Stock claims, all kinds" in part and "Mean sentence length" in part
        assert not CJK.search(part)
        assert ("words earlier" if lang == "en" else "characters earlier") in part  # the unit follows the paper, not the report
    out = ai_check.generate_report(tmp_path / "scan.json", results, tmp_path / "zh", lang="zh")
    for text in (body_of(out["htmlPath"]), pdf_text(out["pdfPath"])):
        assert "与作者以往文章对比" in text and "明显变多" in text and "以往就常用" in text and "平均句长" in text and "连接词密集" in text


def test_without_the_option_nothing_changes(tmp_path):
    paper = EXAMPLES / "load-forecast-en" / "paper.md"
    scan = ai_check.scan_docx(paper)
    assert "ownWriting" not in json.dumps(scan)
    ai_check.write_sheets(scan, tmp_path / "packs")
    assert "以往" not in (tmp_path / "packs" / "judge-01.md").read_text(encoding="utf-8")
    out = ai_check.generate_report(write(tmp_path / "scan.json", scan), EXAMPLES / "load-forecast-en" / "results.json", tmp_path / "r")
    assert "ownWriting" not in out and "earlier" not in body_of(out["htmlPath"])


def test_too_little_and_other_language(tmp_path, capsys):
    paper = write(tmp_path / "paper.md", new_paper("en"))
    short = write(tmp_path / "short.md", earlier_text("en", 5000, 1))
    chinese = write(tmp_path / "zh.md", earlier_text("zh", 12000, 1))
    scan = ai_check.scan_docx(paper, own_writing=[short])
    assert scan["ownWriting"]["status"] == "not_compared" and scan["ownWriting"]["reason"] == "too_little_text" and "signals" not in scan["ownWriting"]
    assert not any("ownWriting" in chunk for chunk in scan["chunks"])
    out = ai_check.generate_report(write(tmp_path / "s.json", scan), write(tmp_path / "r.json", judged(scan, "Too general.")), tmp_path / "r")
    assert "at least 15000 are needed" in body_of(out["htmlPath"]) and "Clearly more" not in body_of(out["htmlPath"])
    assert "at least 15000" in re.sub(r"\s+", " ", pdf_text(out["pdfPath"]))
    assert ai_check.main(["scan", str(paper), "--out", str(tmp_path / "s2.json"), "--own-writing", str(chinese)]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["ownWriting"]["reason"] == "other_language"
    assert "the paper is in English" in captured.err and "论文是英文的" in captured.err


def test_the_paper_itself_and_copies_are_left_out(tmp_path):
    docx = pytest.importorskip("docx")
    text = new_paper("en")
    paper = write(tmp_path / "paper.md", text)
    document = docx.Document()
    for line in text.replace("Table", "Tab.").split("\n"):
        if line and not line.startswith("#"):
            document.add_paragraph(line)
    document.save(tmp_path / "earlier draft.docx")  # another format, small edits
    old = [write(tmp_path / f"old{seed}.md", earlier_text("en", 12000, seed)) for seed in (1, 2)]
    copy = write(tmp_path / "copy of old1.txt", old[0].read_text(encoding="utf-8").replace("#", ""))
    scan = ai_check.scan_docx(paper, own_writing=[tmp_path / "earlier draft.docx", *old, copy])
    reasons = {d["name"]: d.get("reason") for d in scan["ownWriting"]["documents"]}
    assert reasons == {"earlier draft.docx": "same_as_paper", "old1.md": None, "old2.md": None, "copy of old1.txt": "duplicate"}
    assert scan["ownWriting"]["status"] == "compared"
    alone = ai_check.scan_docx(paper, own_writing=[paper])["ownWriting"]
    assert alone["status"] == "not_compared" and alone["reason"] == "same_as_paper"
    # one chapter of the paper inside an otherwise different old report: only those passages are left out
    paragraphs = [line for line in text.split("\n") if line and not line.startswith("#")]
    mixed = write(tmp_path / "mixed.md", earlier_text("en", 20000, 3) + "\n\n".join(paragraphs[:3]) + "\n")
    entry = ai_check.scan_docx(paper, own_writing=[mixed])["ownWriting"]["documents"][0]
    assert entry["used"] and entry["passagesAlsoInPaper"] >= 2


def test_a_thesis_that_contains_the_paper_and_an_excerpt(tmp_path):
    text = new_paper("en")
    paper = write(tmp_path / "paper.md", text)
    # an old thesis of several times the length with the paper as one chapter: only that chapter is left out
    thesis = write(tmp_path / "thesis.md", earlier_text("en", 40000, 4) + "\n" + text)
    excerpt = write(tmp_path / "excerpt.md", earlier_text("en", 40000, 4)[:6000])
    scan = ai_check.scan_docx(paper, own_writing=[excerpt, thesis])
    block = scan["ownWriting"]
    found = {d["name"]: d for d in block["documents"]}
    assert block["status"] == "compared" and [d["name"] for d in block["documents"]] == ["excerpt.md", "thesis.md"]
    assert found["thesis.md"]["used"] and found["thesis.md"]["passagesAlsoInPaper"] >= 0.8 * len(scan["chunks"])
    assert found["excerpt.md"]["reason"] == "duplicate"  # the longer one is kept, whatever the order
    warning = " ".join(own_writing.warnings_of(block))
    assert "thesis.md 里和本文相同的" in warning and "passages also found in this paper" in warning


def test_tables_run_together_do_not_count_as_sentences():
    table = "SE normal margins " + " ".join(f"0.{number}" for number in range(100, 400))
    chunks = [{"text": "We measured the load of the feeder every hour. The errors were small in both years. " + table + "."}]
    stats = own_writing.sentence_stats(chunks, "en")
    assert stats["sentences"] == 2 and stats["mean"] < 10


def test_unreadable_files_are_reported(tmp_path, capsys):
    paper = write(tmp_path / "paper.md", new_paper("en"))
    old = write(tmp_path / "old1.md", earlier_text("en", 16000, 1))
    broken = write(tmp_path / "broken.docx", "this is no Word file")
    code = ai_check.main(["scan", str(paper), "--out", str(tmp_path / "s.json"), "--own-writing", str(old), str(broken), "--own-writing", str(tmp_path / "missing.pdf")])
    captured = capsys.readouterr()
    own = json.loads(captured.out)["ownWriting"]
    assert code == 0 and own["status"] == "compared"
    assert [d["name"] for d in own["documents"] if d.get("reason") == "unreadable"] == ["broken.docx", "missing.pdf"]
    assert "broken.docx (could not be read); missing.pdf (could not be read)" in captured.err
    assert str(tmp_path) not in json.dumps(own["documents"])


def test_a_folder_with_subfolders(tmp_path):
    paper = write(tmp_path / "works" / "paper.md", new_paper("en"))
    write(tmp_path / "works" / "2019" / "main.tex", "\\documentclass{article}\\begin{document}\n\\input{part}\n\\end{document}")
    write(tmp_path / "works" / "2019" / "part.tex", earlier_text("en", 9000, 1).replace("#", "").replace("%", ""))
    write(tmp_path / "works" / "2020" / "main.tex", "\\documentclass{article}\\begin{document}\n" + earlier_text("en", 9000, 2).replace("#", "") + "\\end{document}")
    write(tmp_path / "works" / "~$draft.docx", "lock")
    own = ai_check.scan_docx(paper, own_writing=[tmp_path / "works"])["ownWriting"]
    names = {d["name"]: d.get("reason") for d in own["documents"]}
    assert names["2019/main.tex"] is None and names["2020/main.tex"] is None and names["paper.md"] == "same_as_paper"
    assert names["part.tex"] == "skipped" and own["status"] == "compared"
    (tmp_path / "empty").mkdir()
    own = ai_check.scan_docx(paper, own_writing=[tmp_path / "empty"])["ownWriting"]
    assert own["status"] == "not_compared" and own["documents"][0]["reason"] == "empty_folder"


def test_recheck_judges_passages_again_when_the_comparison_is_new(compared):
    _lang, _folder, paper, old, _scan = compared
    first = ai_check.scan_docx(paper)
    results = judged(first, "Too general.", 0.8)
    second = ai_check.scan_docx(paper, previous=first, previous_results=results, own_writing=old)
    decided = [c["chunkId"] for c in second["chunks"] if c["ownWriting"]["habit"] or c["ownWriting"]["departs"]]
    assert decided and second["recheck"]["changedChunkIds"] == decided
    assert second["recheck"]["carriedChunks"] == len(second["chunks"]) - len(decided) == len(second["recheck"]["carriedResults"])
    assert all(c.get("previousValue") == 0.8 and c["carried"] is False for c in second["chunks"] if c["chunkId"] in decided)
    third = ai_check.scan_docx(paper, previous=second, previous_results=results, own_writing=old)
    assert third["recheck"]["changedChunkIds"] == []  # same text, same comparison


def test_high_value_from_habits_only_is_questioned(compared):
    _lang, _folder, _paper, _old, scan = compared
    results = ai_check.normalize_results(judged(scan, "Too general.", 0.8))
    found = [w for w in ai_check.judgment_warnings(scan, results) if w["kind"] == "high_value_only_habits"]
    only = [c["chunkId"] for c in scan["chunks"] if c["ownWriting"]["habit"] and not c["ownWriting"]["departs"] and not c["ownWriting"]["unclear"]]
    assert found and found[0]["chunkIds"] == only
    low = ai_check.normalize_results(judged(scan, "Too general.", 0.4))
    assert not [w for w in ai_check.judgment_warnings(scan, low) if w["kind"] == "high_value_only_habits"]


def test_the_rule_for_one_signal():
    judge = own_writing.judge_signal
    assert judge("连接词密集", 5, 20, 40, 150) == "habit"
    assert judge("连接词密集", 1, 1, 40, 150) == "unclear"  # once before is no habit
    assert judge("连接词密集", 12, 3, 40, 150) == "departs"
    assert judge("连接词密集", 1, 0, 40, 150) == "unclear"  # a single new hit says nothing
    assert judge("缺少具体信息", 12, 0, 40, 150) == "unclear"  # never called a departure
    assert own_writing.chance_of(0, 5, 10, 10) == pytest.approx(1.0) and own_writing.chance_of(3, 0, 10, 10) == pytest.approx(0.125)
    assert 0 <= own_writing.chance_of(900, 900, 5000, 5000) <= 1  # a long thesis does not overflow


def test_a_known_word_does_not_excuse_others():
    old = {"chunks": [], "text": "We leverage the pump. It leverages the valve."}
    assert own_writing.listed_words(old) == own_writing.listed_words({"text": "leveraging"})
    assert not own_writing.listed_words({"text": "We delve into this."}) <= own_writing.listed_words(old)


def test_dashes_typed_as_hyphens_and_markup_do_not_count(tmp_path):
    body = " ".join(["The pump --- an old one --- was read twice a day by the caretaker of the library, see \\cite{a}."] * 4)
    source = write(tmp_path / "old.tex", "\\documentclass{article}\\begin{document}\\section{Data}\n" + body + "\n\\end{document}")
    chunk = own_writing.read_old_document(source, 900)[0]
    assert "破折号偏多" in own_writing.passage_signals(chunk)
    assert own_writing.plain(r"As in \cite[p.~3]{a}, the value $x_1$ is \emph{small} [3, 4].") == "As in , the value x is small ."


def test_every_text_of_the_section_has_an_english_form():
    documents = [{"name": f"{reason}.md", "used": False, "reason": reason} for reason in ("unreadable", "other_language", "no_text", "same_as_paper", "duplicate", "empty_folder")]
    with own_writing.using("en"):
        for reason in ("no_paper_text", "other_language", "same_as_paper", "too_little_text"):
            for lang in ("zh", "en"):
                section = own_writing.report_section({"status": "not_compared", "reason": reason, "language": lang, "minChars": 8000, "earlier": {"chars": 10}, "documents": documents})
                assert section["lead"] and section["lines"] and not CJK.search(json.dumps(section, ensure_ascii=False))
