from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(ROOT / "ai-check" / "scripts"))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ai_check = load_module("ai_check", ROOT / "ai-check" / "scripts" / "ai_check.py")


def paths(scan):
    return [chunk["sectionPath"] for chunk in scan["chunks"]]


def skipped_kinds(scan):
    return {item["kind"] for item in scan["skipped"]}


def test_journal_layout_metadata_levels_and_languages():
    scan = ai_check.scan_docx(FIXTURES / "journal_cn.txt")

    assert scan["schemaVersion"] == 2
    assert paths(scan) == [
        ["摘要"],
        ["一、引言"],
        ["一、引言", "（一）研究背景"],
        ["二、研究方法"],
        ["Chapter 3 Experiments"],
    ]
    roles = [chunk["sectionRole"] for chunk in scan["chunks"]]
    assert roles == ["abstract", "introduction", "introduction", "methods", "results"]
    assert [chunk["lang"] for chunk in scan["chunks"]][-1] == "en"
    # fund/author lines, keywords, references, appendix and declaration never reach the judge
    assert {"metadata", "keywords", "references", "appendix", "declaration"} <= skipped_kinds(scan)
    text = "".join(chunk["text"] for chunk in scan["chunks"])
    assert "基金项目" not in text and "作者简介" not in text and "本人郑重声明" not in text
    assert all(item["label"] for item in scan["skipped"])


def test_thesis_back_matter_is_skipped_and_chapters_nest():
    scan = ai_check.scan_docx(FIXTURES / "thesis.md")

    assert paths(scan) == [
        ["摘 要"],
        ["ABSTRACT"],
        ["第一章 绪论", "1.1 研究背景及意义"],
        ["第一章 绪论", "1.4 论文组织结构"],
        ["第五章 总结与展望", "5.1 工作总结"],
    ]
    assert {"declaration", "appendix", "achievements", "acknowledgements", "references"} <= skipped_kinds(scan)
    assert scan["documentTitle"] != "摘 要"
    assert scan["chunks"][1]["lang"] == "en"
    assert scan["chunks"][-1]["sectionRole"] == "conclusion"
    # chunks never merge across chapters, and every chunk carries a stable text hash
    assert len({chunk["textHash"] for chunk in scan["chunks"]}) == len(scan["chunks"])


def test_include_appendix_and_section_filters():
    with_appendix = ai_check.scan_docx(FIXTURES / "thesis.md", include_appendix=True)
    assert ["附录A 调查问卷"] in paths(with_appendix)
    assert "appendix" not in skipped_kinds(with_appendix)

    only = ai_check.scan_docx(FIXTURES / "thesis.md", only_sections=["第五章"])
    assert paths(only) == [["第五章 总结与展望", "5.1 工作总结"]]
    assert "filtered" in skipped_kinds(only)

    excluded = ai_check.scan_docx(FIXTURES / "thesis.md", exclude_sections=["1.4"])
    assert ["第一章 绪论", "1.4 论文组织结构"] not in paths(excluded)
    assert ["第一章 绪论", "1.1 研究背景及意义"] in paths(excluded)


def test_markdown_heading_levels_follow_hashes():
    text, _ = ai_check.read_source_text(FIXTURES / "thesis.md")
    marked = [ai_check.parse_heading(line) for line in text.splitlines()]
    levels = {title: level for level, title in filter(None, marked)}
    assert ai_check.parse_heading("普通正文") is None
    assert levels["第一章 绪论"] == 1
    assert levels["1.1 研究背景及意义"] == 2


def test_numbered_headings_without_markup(tmp_path):
    source = tmp_path / "plain.txt"
    source.write_text(
        "第一章 绪论\n"
        "1.1 研究背景\n"
        "随着海洋开发的快速发展，水声目标识别技术在国防和民用领域都有广泛需求，相关研究持续增多。\n"
        "1.2 研究现状\n"
        "已有工作主要依赖人工设计特征，例如梅尔倒谱系数和线谱特征，在低信噪比条件下性能明显下降。\n"
        "第二章 方法\n"
        "2.1 数据处理\n"
        "原始音频按 25 ms 分帧，帧移 10 ms，再提取 64 维对数梅尔谱作为网络输入，训练 50 轮。\n",
        encoding="utf-8",
    )
    scan = ai_check.scan_docx(source)
    assert paths(scan) == [
        ["第一章 绪论", "1.1 研究背景"],
        ["第一章 绪论", "1.2 研究现状"],
        ["第二章 方法", "2.1 数据处理"],
    ]


def test_breakdown_is_per_chapter_with_subsections():
    scan = ai_check.scan_docx(FIXTURES / "thesis.md")
    results = ai_check.normalize_results(
        [
            {"chunkId": chunk["chunkId"], "aigcValue": 0.8 if "论文组织结构" in " ".join(chunk["sectionPath"]) else 0.1}
            for chunk in scan["chunks"]
        ]
    )
    rows = ai_check.get_report_rows(scan, results)
    summary = ai_check.calculate_summary(scan, rows, results, ai_check.coverage(scan, results))
    chapters = {entry["section"]: entry for entry in summary["sectionBreakdown"]}
    assert "第一章 绪论" in chapters
    subsections = [sub["section"] for sub in chapters["第一章 绪论"].get("subsections", [])]
    assert any("1.4" in label for label in subsections)
    assert list(summary["chapterRates"])[0] in ("摘 要", "摘要")
