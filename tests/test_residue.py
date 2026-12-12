from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from docx import Document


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

BODY = "本研究在河南省三个县的 120 户农户中开展问卷调查，回收有效问卷 112 份，有效率 93.3%。"


def make_docx(path: Path, paragraphs: list[str]) -> Path:
    document = Document()
    document.add_heading("第一章 绪论", level=1)
    for text in paragraphs:
        document.add_paragraph(text)
    document.save(str(path))
    return path


def kinds(residue):
    return sorted({item["kind"] for item in residue})


def test_docx_with_four_kinds_of_residue(tmp_path):
    source = make_docx(
        tmp_path / "paper.docx",
        [
            BODY,
            "以下是为您润色后的段落：农户的种植决策受到多种因素影响。",
            "已有研究表明土地流转提高了生产效率 :contentReference[oaicite:3]{index=3}，但样本多集中在东部。",
            "调查区域的基本情况见表 1【此处插入表格】，下文按县分别讨论。",
            "**研究对象**为种粮大户，**样本量**为 112 户，抽样方法见 2.2 节。",
            "希望以上内容对您有所帮助！",
        ],
    )
    scan = ai_check.scan_docx(source)
    residue = scan["generationResidue"]
    assert kinds(residue) == ["chat_reply", "markdown_marker", "placeholder", "tool_marker"]
    assert sum(1 for item in residue if item["kind"] == "chat_reply") == 2
    tool = next(item for item in residue if item["kind"] == "tool_marker")
    assert tool["match"] == ":contentReference[oaicite:3]{index=3}" and tool["label"] == "AI 工具引用标记"

    # the residue goes into the report but never into the rate
    results = tmp_path / "results.json"
    ai_check.write_json(
        results,
        {"results": [{"chunkId": c["chunkId"], "aigcValue": 0.1, "verdict": "human", "reason": "具体", "signals": []} for c in scan["chunks"]]},
    )
    scan_path = tmp_path / "scan.json"
    ai_check.write_json(scan_path, scan)
    report = ai_check.generate_report(scan_path, results, tmp_path / "report", annotate=False)
    assert report["aiRate"] == 0
    assert len(report["generationResidue"]) == len(residue)
    page = Path(report["htmlPath"]).read_text(encoding="utf-8")
    assert "生成痕迹残留（提交前请处理）" in page and "oaicite" in page


def test_quoted_reply_and_anonymised_names_are_not_residue(tmp_path):
    source = make_docx(
        tmp_path / "control.docx",
        [
            BODY,
            "受访者复述了模型的回答：“作为一个人工智能助手，我无法提供医疗建议。”这说明拒答模板仍然常见。",
            'One participant pasted the reply "As an AI language model, I cannot browse the web." into the form.',
            "论文作者来自XX大学XX学院，导师为XXX教授，研究得到XX基金资助。",
            "本文第三章（3.2 节）给出模型结构，第四章给出实验结果。",
        ],
    )
    assert ai_check.scan_docx(source)["generationResidue"] == []


def test_markdown_markers_only_count_in_word_and_pdf(tmp_path):
    text = "# 绪论\n\n**研究对象**为种粮大户，**样本量**为 112 户。\n\n## 研究方法\n\n" + BODY + "\n"
    source = tmp_path / "paper.md"
    source.write_text(text, encoding="utf-8")
    assert ai_check.scan_docx(source)["generationResidue"] == []

    paragraphs = ["## 研究方法", "**研究对象**为种粮大户，**样本量**为 112 户。", "只有一个 **加粗** 的句子不算。"]
    found = ai_check.find_generation_residue(paragraphs, "docx")
    assert [item["paragraphIndex"] for item in found] == [0, 1]
    assert ai_check.find_generation_residue(paragraphs, "md") == []


def test_english_residue_and_placeholders():
    paragraphs = [
        "Here is the revised version of your abstract: Deep models fail on rare classes.",
        "Prior work [insert citation] reports similar gains.",
        "Sources: https://example.org/report?utm_source=chatgpt.com and turn0search3.",
        "The sample size was 112 [citation needed].",
    ]
    found = ai_check.find_generation_residue(paragraphs, "txt")
    assert [(item["paragraphIndex"], item["kind"]) for item in found] == [
        (0, "chat_reply"),
        (1, "placeholder"),
        (2, "tool_marker"),
        (3, "placeholder"),
    ]
