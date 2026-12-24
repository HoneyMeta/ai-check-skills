from __future__ import annotations

import importlib.util
import sys
from collections import Counter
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
ai_batch = load_module("ai_batch", ROOT / "ai-check" / "scripts" / "ai_batch.py")

BODY = "本研究采用公开数据集开展实验，数据经过预处理后输入网络，训练过程中记录损失与准确率的变化，并与基线方法进行比较。"


def scan_text(tmp_path: Path, text: str, name: str = "paper.txt") -> dict:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return ai_check.scan_docx(path)


def chapters(scan: dict) -> list[str]:
    seen: list[str] = []
    for chunk in scan["chunks"]:
        title = chunk.get("chapterTitle")
        if title and title not in seen:
            seen.append(title)
    return seen


# --- numbered headings in unstyled text -----------------------------------------


@pytest.mark.parametrize(
    "line",
    ["1.2 人工智能发展现状", "2.3 类别不平衡问题", "3.1 组件设计", "4.1 项目背景", "2 人工智能技术概述", "第 1 章 绪论", "1 Introduction", "2.1. Constant Q Transform", "3.2 位置编码"],
)
def test_headings_that_start_with_a_measure_character(line):
    assert ai_check.looks_like_numbered_heading(line)


@pytest.mark.parametrize(
    "line",
    ["2.5 倍于基线", "3 种方法的对比", "4 STFT LFCN+CAM 90.82 0.9073 1.09", "0 dB", "10 dB", "2019 年以来", "20% 的样本", "3 layers", "1. 数据采集。"],
)
def test_sentences_and_table_rows_are_not_headings(line):
    assert not ai_check.looks_like_numbered_heading(line)


def test_chapters_from_plain_text_ignore_table_rows_and_measurements(tmp_path):
    text = "\n".join(
        [
            "第 1 章 绪论",
            "1.1 研究背景",
            BODY,
            "4 STFT LFCN+CAM 90.82 0.9073 1.09",
            "0 dB",
            BODY,
            "第 2 章 方法",
            "2.1 数据处理",
            BODY,
        ]
    )
    scan = scan_text(tmp_path, text)
    assert chapters(scan) == ["第 1 章 绪论", "第 2 章 方法"]


def test_missing_chapter_headings_are_inferred_from_section_numbers(tmp_path):
    text = "\n".join(["1.1 研究背景", BODY, "1.2 研究现状", BODY, "2.1 数据处理", BODY])
    scan = scan_text(tmp_path, text)
    assert chapters(scan) == ["第 1 章（未识别到章标题）", "第 2 章（未识别到章标题）"]
    assert "chapters_inferred" in {item["code"] for item in scan["structureWarnings"]}


def test_a_numbered_list_inside_a_chapter_is_not_a_chapter(tmp_path):
    text = "\n".join(["第 1 章 绪论", BODY, "第 2 章 相关工作", BODY, "第 3 章 方法", "3.1 总体流程", BODY, "1. 数据采集", BODY, "2. 特征提取", BODY])
    scan = scan_text(tmp_path, text)
    assert chapters(scan) == ["第 1 章 绪论", "第 2 章 相关工作", "第 3 章 方法"]


def test_keywords_close_the_abstract(tmp_path):
    text = "\n".join(["摘要", BODY, "关键词：水声目标识别；深度学习", BODY + BODY])
    scan = scan_text(tmp_path, text)
    types = [chunk["sectionType"] for chunk in scan["chunks"]]
    assert types[0] == "abstract" and types[-1] == "body"


def test_dot_leader_lines_are_table_of_contents(tmp_path):
    text = "\n".join(["目录", "1.1 研究背景..........3", "1.2 研究现状..........5", "第 1 章 绪论", "1.1 研究背景", BODY])
    scan = scan_text(tmp_path, text)
    assert all("....." not in chunk["text"] for chunk in scan["chunks"])
    assert chapters(scan) == ["第 1 章 绪论"]


def test_table_rows_are_skipped_but_number_heavy_sentences_are_kept():
    assert ai_check.looks_like_table_rows("ResNet 92.31 0.9012 88.20 1.23 4.5M")
    assert not ai_check.looks_like_table_rows("2019年1月至2023年12月收治的1200例患者纳入研究。")
    assert not ai_check.looks_like_table_rows("We trained for 50 epochs with batch size 32, and accuracy rose from 81.2% to 90.4% on the test set.")


def test_traditional_chinese_section_roles():
    rules = dict((role, pattern) for role, pattern in ai_check.SECTION_ROLE_RULES)
    assert rules["introduction"].search("緒論") and rules["conclusion"].search("結論") and rules["discussion"].search("討論")


def test_marked_headings_are_unchanged(tmp_path):
    text = "# 1 绪论\n\n" + BODY + "\n\n## 1.1 研究背景\n\n" + BODY + "\n\n# 2 方法\n\n" + BODY + "\n"
    scan = scan_text(tmp_path, text, "paper.md")
    assert chapters(scan) == ["1 绪论", "2 方法"]
    assert scan["structureWarnings"] == []


# --- structure warnings and batch notices -----------------------------------------


def test_no_headings_warning():
    chunks = [{"chunkId": f"c{i}", "charCount": 300, "sectionType": "body", "chapterTitle": None} for i in range(25)]
    assert [item["code"] for item in ai_check.structure_warnings(chunks)] == ["no_headings"]


def test_long_abstract_and_line_numbers_warnings():
    chunks = [{"chunkId": "a", "charCount": 5000, "sectionType": "abstract", "chapterTitle": "摘要"}] + [
        {"chunkId": f"c{i}", "charCount": 300, "sectionType": "body", "chapterTitle": "第 1 章"} for i in range(5)
    ]
    codes = {item["code"] for item in ai_check.structure_warnings(chunks, {"lineNumbersRemoved": 120})}
    assert codes == {"abstract_too_long", "line_numbers_removed"}


def test_batch_lists_old_word_files_without_a_converter(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_batch, "available_converters", lambda: [])
    folder = tmp_path / "papers"
    folder.mkdir()
    (folder / "a.txt").write_text("第 1 章 绪论\n" + BODY, encoding="utf-8")
    (folder / "old.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    documents, skipped = ai_batch.collect_documents(folder, tmp_path / "out")
    assert [path.name for path in documents] == ["a.txt"]
    assert any(item["path"] == "old.doc" and ".docx" in item["reason"] for item in skipped)


# --- matched words behind a signal --------------------------------------------------


SIGNAL_TEXT = (
    "在数字经济快速发展的背景下，人工智能技术不仅推动了产业升级，而且深刻改变了社会治理方式。"
    "首先，本文梳理了相关研究；其次，构建了评价框架；最后，提出了政策建议。"
    "该方法显著提升了识别效果，具有重要的理论意义和实践价值。"
)


def test_signal_examples_hold_the_matched_words():
    features = ai_check.scan_trace_features(SIGNAL_TEXT, None, "introduction")
    examples = features.signalExamples
    assert examples["模板表达:背景浪潮套语"] == "在数字经济快速发展的背景下"
    assert examples["模板表达:首先其次最后模板"].startswith("首先")
    assert ai_check.signal_excerpt("甲" * 50) == "甲" * 16 + "…" + "甲" * 16
    assert set(examples) <= set(features.riskSignals)


def test_examples_reach_packs_and_report_without_changing_the_rate(tmp_path):
    path = tmp_path / "p.txt"
    path.write_text("第 1 章 绪论\n" + SIGNAL_TEXT + "\n", encoding="utf-8")
    scan = ai_check.scan_docx(path)
    scan_path = tmp_path / "scan.json"
    ai_check.write_json(scan_path, scan)
    packs = ai_check.write_sheets(scan, tmp_path / "packs")
    pack_text = "".join(Path(p).read_text(encoding="utf-8") for p in sorted((tmp_path / "packs").glob("judge-*.md")))
    assert "命中片段：" in pack_text and "「在数字经济快速发展的背景下」" in pack_text
    assert packs
    results = tmp_path / "results.json"
    ai_check.write_json(
        results,
        {"results": [{"chunkId": c["chunkId"], "aigcValue": 0.8, "verdict": "ai", "reason": "模板化", "signals": ["模板表达"]} for c in scan["chunks"]]},
    )
    report = ai_check.generate_report(scan_path, results, tmp_path / "out", annotate=False)
    page = Path(report["htmlPath"]).read_text(encoding="utf-8")
    assert "原文示例" in page and "命中：" in page and "「在数字经济快速发展的背景下」" in page

    # the same scan without examples (an older scan) gives the same rate
    for chunk in scan["chunks"]:
        chunk["traceFeatures"].pop("signalExamples", None)
    ai_check.write_json(scan_path, scan)
    old = ai_check.generate_report(scan_path, results, tmp_path / "out_old", annotate=False)
    assert old["aiRate"] == report["aiRate"]


# --- PDF reader -------------------------------------------------------------------------

pytest.importorskip("pypdf")
pytest.importorskip("reportlab")

from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.cidfonts import UnicodeCIDFont  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402


def make_pdf(path: Path, pages: list[list[str]], headers: list[str] | None = None, line_numbers: bool = False) -> Path:
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    pdf = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    counter = 1
    for number, lines in enumerate(pages, start=1):
        if headers:
            pdf.setFont("STSong-Light", 9)
            pdf.drawString(72, height - 40, headers[(number - 1) % len(headers)])
        pdf.setFont("STSong-Light", 9)
        pdf.drawCentredString(width / 2, 30, str(number))
        pdf.setFont("STSong-Light", 11)
        y = height - 90
        for line in lines:
            if line_numbers:  # lineno puts the number in the same text run, so extraction glues it on: "respects.3"
                pdf.drawString(72, y, f"{line}{counter}")
                counter += 1
            else:
                pdf.drawString(72, y, line)
            y -= 18
        pdf.showPage()
    pdf.save()
    return path


EN_LINES = [
    "Underwater acoustic target recognition remains difficult when labels are scarce and",
    "recordings are noisy, because the models must generalise from a handful of examples",
    "collected in conditions that differ from deployment in many practical respects.",
    "We study this problem with a frozen encoder and a light prototype classifier that is",
    "trained on few labelled clips per class, and we report results on two public sets.",
    "The classifier adds almost no parameters, and it is evaluated against strong",
    "baselines under the same protocol, with confidence intervals over repeated draws.",
    "Results show consistent gains in the low-label regime across both data sets.",
    "We release code and splits so that others can reproduce every number reported.",
]


def test_pdf_line_numbers_are_removed(tmp_path):
    from pdf_source import read_pdf_text

    pages = [["1. Introduction", *EN_LINES], ["2. Related work", *EN_LINES], ["3. Method", *EN_LINES]]
    text, metadata = read_pdf_text(make_pdf(tmp_path / "m.pdf", pages, line_numbers=True))
    assert metadata["extraction"]["lineNumbersRemoved"] >= 20
    assert "examples collected" in text and "examples5" not in text
    scan = ai_check.scan_docx(tmp_path / "m.pdf")
    assert chapters(scan) == ["1. Introduction", "2. Related work", "3. Method"]
    assert "line_numbers_removed" in {item["code"] for item in scan["structureWarnings"]}


def test_pdf_alternating_headers_toc_and_spaced_cjk(tmp_path):
    from pdf_source import read_pdf_text

    def body(topic: str) -> list[str]:
        return [f"{topic}是本文关注的重点问题之一，海洋开发的快速发展使水声", f"目标识别在国防和民用领域都有广泛需求，{topic}的相关", "研究持续增多，已有工作主要依赖人工设计的特征。"]

    pages = [
        ["目 录", "第 1 章 绪论..........1", "1.1 研究背景..........1", "第 2 章 方法..........3"],
        ["第 1 章 绪论", "1.1 研究背景", *body("研究背景"), "特 征 做 自 适 应 加 权"],
        ["1.2 研究现状", *body("研究现状")],
        ["第 2 章 方法", "2.1 数据处理", *body("数据处理")],
        ["2.2 网络结构", *body("网络结构")],
    ]
    headers = ["某某大学硕士学位论文", "第 1 章 绪论"]
    text, _ = read_pdf_text(make_pdf(tmp_path / "t.pdf", pages, headers=headers))
    assert "某某大学硕士学位论文" not in text
    assert "特征做自适应加权" in text
    scan = ai_check.scan_docx(tmp_path / "t.pdf")
    assert chapters(scan) == ["第 1 章 绪论", "第 2 章 方法"]
    assert Counter(chunk["chapterTitle"] for chunk in scan["chunks"])["第 1 章 绪论"] >= 2


def test_cover_dates_and_word_printer_names_are_not_titles(tmp_path):
    for bad in ("Microsoft Word - 毕业论文终稿.doc", "2026年7月1 日", "2026-07-01", "July 2026", "thesis_final.docx"):
        assert ai_check.NOT_A_TITLE_RE.search(bad), bad
    pdf = tmp_path / "论文.pdf"
    assert ai_check.summarize_title(pdf, "2026年7月1日\n某某研究", metadata_title="Microsoft Word - a.doc", running_title="基于深度学习的水声目标识别方法研究") == "基于深度学习的水声目标识别方法研究"
    assert ai_check.summarize_title(pdf, "2026年7月1日", metadata_title="", running_title="") == "论文"
