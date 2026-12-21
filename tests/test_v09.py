"""0.9: redesigned HTML/PDF report (shared report model, position strip, hero, risk tiers)."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai-check" / "scripts"))
EXAMPLE = ROOT / "examples" / "insulator-demo"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ai_check = load_module("ai_check", ROOT / "ai-check" / "scripts" / "ai_check.py")

H2_TITLES = ("疑似片段分布", "章节分布", "高频写作模式", "原文内容 / 疑似AI写作率", "说明", "达标差距与优先修改清单")


def example_report(tmp_path: Path, **options) -> dict:
    scan = ai_check.scan_docx(EXAMPLE / "thesis.md", author="示例作者", max_chars=200)
    scan_path = tmp_path / "scan.json"
    scan_path.write_text(json.dumps(scan, ensure_ascii=False), encoding="utf-8")
    return ai_check.generate_report(scan_path, EXAMPLE / "results.json", tmp_path / "report", **options)


def chunk(index: int, value_text: str = "研究具有重要意义。", chapter: str | None = "第1章 绪论", chars: int = 100) -> dict:
    data = {"chunkId": f"chunk-{index:04d}", "sectionType": "body", "text": value_text, "charCount": chars}
    if chapter is not None:
        data["chapterTitle"] = chapter
    return data


def test_example_results_match_the_example_scan():
    scan = ai_check.scan_docx(EXAMPLE / "thesis.md", author="示例作者", max_chars=200)
    results = json.loads((EXAMPLE / "results.json").read_text(encoding="utf-8"))["results"]
    assert [c["chunkId"] for c in scan["chunks"]] == [r["chunkId"] for r in results]
    assert len(scan["chunks"]) >= 30  # enough blocks for the position strip in the README screenshot


def test_example_html_report_layout(tmp_path):
    output = example_report(tmp_path)
    page = Path(output["htmlPath"]).read_text(encoding="utf-8")
    summary = json.loads(Path(output["summaryPath"]).read_text(encoding="utf-8"))

    assert '<svg class="strip"' in page
    assert "unknown" not in page
    assert "作者 <b>示例作者</b>" in page
    assert 'class="sub"' in page  # subsection rows of the chapter breakdown
    assert 'href="#chunk-0003"' in page and 'id="chunk-0003"' in page
    assert "AIGC值：0.860" in page
    # the headline counts the same fragments as the passages table title
    headline = re.search(r"共标出 (\d+) 个疑似片段", page)
    table = re.search(r"原文内容 / 疑似AI写作率（(\d+) 个片段）", page)
    assert headline and table and headline.group(1) == table.group(1) == str(summary["fragmentCount"])
    # no target: the big number stays in ink
    assert f'<div class="value" style="color:{ai_check.REPORT_INK}">' in page
    # the only outside link is the EasyIdea site
    assert set(re.findall(r"https?://[^\s\"'<>)]+", page)) == {ai_check.OFFICIAL_SITE}


def test_target_colours_the_big_number(tmp_path):
    output = example_report(tmp_path, target=0.2)
    page = Path(output["htmlPath"]).read_text(encoding="utf-8")
    assert f'<div class="value" style="color:{ai_check.REPORT_BAD}">' in page
    assert "还差" in page and "个百分点" in page
    met = {"target": {"overall": 0.5, "overallMet": True, "excessRate": 0.0}}
    assert ai_check.target_status(met) == ("目标 ≤50.0%，已达标", ai_check.REPORT_OK)
    assert ai_check.target_status({}) == ("", ai_check.REPORT_INK)


def test_example_pdf_text_and_section_titles(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    output = example_report(tmp_path)
    summary = json.loads(Path(output["summaryPath"]).read_text(encoding="utf-8"))
    reader = pypdf.PdfReader(output["pdfPath"])
    pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n".join(pages)

    assert ai_check.percent(summary["aiRate"]) in pages[0]
    assert "AIGC值：" in text and "示例作者" in pages[0]
    assert "unknown" not in text
    assert "https://honeymeta.com/easyidea/" in text
    for number, page_text in enumerate(pages[:-1], start=1):
        lines = [line.strip() for line in page_text.splitlines() if line.strip() and not line.strip().startswith("AI-check / EasyIdea")]
        tail = lines[-1] if lines else ""
        assert not tail.startswith(H2_TITLES), f"section title left at the bottom of page {number}: {tail}"


def test_position_strip_edge_cases():
    assert ai_check.position_strip({"chunks": []}, {}) == {"blocks": [], "marks": [], "chunks": 0}

    one = ai_check.position_strip({"chunks": [chunk(1)]}, {"chunkValues": [{"chunkId": "chunk-0001", "aigcValue": 0.9}]})
    assert len(one["blocks"]) == 1 and one["blocks"][0]["width"] == pytest.approx(1.0) and one["blocks"][0]["risk"] == "high"

    no_titles = ai_check.position_strip({"chunks": [chunk(1, chapter=None), chunk(2, chapter=None)]}, {})
    assert no_titles["marks"] and all(block["risk"] == "none" for block in no_titles["blocks"])  # unjudged

    clear = ai_check.position_strip({"chunks": [chunk(1), chunk(2)]}, {"chunkValues": [
        {"chunkId": "chunk-0001", "aigcValue": 0.1}, {"chunkId": "chunk-0002", "aigcValue": 0.29}]})
    assert [block["risk"] for block in clear["blocks"]] == ["clear", "clear"]

    tiers = [0.9, 0.9, 0.5, 0.1, 0.1, 0.35]
    many = [chunk(i, chapter=f"第{i // 100 + 1}章", chars=50 + i % 7) for i in range(1, 321)]
    values = [{"chunkId": c["chunkId"], "aigcValue": tiers[i % len(tiers)]} for i, c in enumerate(many)]
    big = ai_check.position_strip({"chunks": many}, {"chunkValues": values})
    assert len(big["blocks"]) < 320  # neighbours of the same tier merge above STRIP_MERGE_ABOVE
    assert sum(block["width"] for block in big["blocks"]) == pytest.approx(1.0)
    assert sum(len(block["chunkIds"]) for block in big["blocks"]) == 320
    assert len(big["marks"]) == 4


def test_mark_labels_never_overrun_their_segment():
    marks = [{"start": 0.0, "label": "第1章 绪论", "index": 1}, {"start": 0.02, "label": "第2章 一个很长很长的章节标题", "index": 2},
             {"start": 0.3, "label": "第3章 实验", "index": 3}]
    labels = ai_check.mark_labels(marks, 800, 11)
    assert labels[0] in ("1", "")  # 16 px of room
    assert labels[1].endswith("…") or labels[1] == marks[1]["label"]
    assert labels[2] == "第3章 实验"
    for index, (mark, label) in enumerate(zip(marks, labels)):
        end = marks[index + 1]["start"] if index + 1 < len(marks) else 1.0
        assert ai_check.label_units(label) * 11 <= (end - mark["start"]) * 800


def test_report_without_flagged_fragments(tmp_path):
    scan = {"documentTitle": "无标出", "author": "unknown", "totalChars": 40, "chunks": [chunk(1, "我们在 3 个工地测了 12 次。", chars=40)]}
    results = [ai_check.Result(chunkId="chunk-0001", sensitivity="low", aigcValue=0.12, verdict="human", reason="", signals=[])]
    rows = ai_check.get_report_rows(scan, results)
    summary = ai_check.calculate_summary(scan, rows, results)
    assert rows == []
    assert ai_check.report_headline(summary, rows).startswith("没有 AIGC 值在 0.30 以上的片段")
    page = ai_check.render_html(scan, rows, summary)
    assert "没有 AIGC 值在 0.30 以上的片段" in page and "unknown" not in page
    pdf = tmp_path / "empty.pdf"
    ai_check.render_pdf(pdf, scan, rows, summary)
    assert pdf.stat().st_size > 1000


def test_html_escapes_document_text():
    text = "我们比较了 a<b 与 x&y 两种情况，<script>alert(1)</script> 只是一段示例文字，结果见表 3。"
    scan = {"documentTitle": "T<1>", "totalChars": 60, "chunks": [chunk(1, text, chars=60)]}
    results = [ai_check.Result(chunkId="chunk-0001", sensitivity="medium", aigcValue=0.8, verdict="ai", reason="<b>原因</b>", signals=["A&B"])]
    rows = ai_check.get_report_rows(scan, results)
    page = ai_check.render_html(scan, rows, ai_check.calculate_summary(scan, rows, results))
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "a&lt;b" in page and "x&amp;y" in page and "&lt;b&gt;原因&lt;/b&gt;" in page and "A&amp;B" in page
    assert "<title>AI-check / EasyIdea 论文AI率检测报告 · T&lt;1&gt;</title>" in page


def test_pdf_builds_with_the_fallback_font_and_a_row_taller_than_a_page(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_check, "cjk_font_candidates", lambda: [])
    scan = {"documentTitle": "长段落", "totalChars": 120, "chunks": [chunk(1, "综上所述，本研究具有重要意义，为后续研究提供了有益参考。" * 2, chars=120)]}
    reason = "原因说明。" * 1500  # one passage row taller than a page: rows must then split inside
    results = [ai_check.Result(chunkId="chunk-0001", sensitivity="high", aigcValue=0.82, verdict="ai", reason=reason, signals=["套话"])]
    rows = ai_check.get_report_rows(scan, results)
    pdf = tmp_path / "fallback.pdf"
    ai_check.render_pdf(pdf, scan, rows, ai_check.calculate_summary(scan, rows, results))
    assert pdf.stat().st_size > 1000
    pypdf = pytest.importorskip("pypdf")
    assert len(pypdf.PdfReader(str(pdf)).pages) >= 2
