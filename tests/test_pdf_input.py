from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

pytest.importorskip("pypdf")
pytest.importorskip("reportlab")

from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.cidfonts import UnicodeCIDFont  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402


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

PAGES = [
    [
        "第一章 绪论",
        "1.1 研究背景",
        "随着海洋开发的快速发展，水声目标识别技术在国防和",
        "民用领域都有广泛需求，相关研究持续增多，已有工作",
        "主要依赖人工设计的特征。",
    ],
    [
        "1.2 研究现状",
        "传统方法在低信噪比条件下性能明显下降，近年来深度",
        "学习方法逐渐成为主流，但标注样本稀缺的问题仍然突",
        "出，小样本学习因此受到关注。",
        "We evaluate the method on ShipsEar and DeepShip, and the",
        "results are reported in Chapter 4.",
    ],
    [
        "第二章 方法",
        "2.1 数据处理",
        "原始音频按 25 ms 分帧，帧移 10 ms，再提取 64 维对数",
        "梅尔谱作为网络输入，共训练 50 轮。",
    ],
]


def make_pdf(path: Path, pages=PAGES) -> Path:
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    pdf = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    for number, lines in enumerate(pages, start=1):
        pdf.setFont("STSong-Light", 9)
        pdf.drawString(72, height - 40, "某某大学硕士学位论文")  # running header
        pdf.drawCentredString(width / 2, 30, str(number))  # page number
        pdf.setFont("STSong-Light", 12)
        y = height - 90
        for line in lines:
            pdf.drawString(72, y, line)
            y -= 20
        pdf.showPage()
    pdf.save()
    return path


def test_pdf_text_is_rejoined_without_headers_or_page_numbers(tmp_path):
    from pdf_source import read_pdf_text

    text, metadata = read_pdf_text(make_pdf(tmp_path / "thesis.pdf"))
    assert "某某大学硕士学位论文" not in text
    assert "随着海洋开发的快速发展，水声目标识别技术在国防和民用领域都有广泛需求" in text
    assert "ShipsEar and DeepShip, and the results" in text
    extraction = metadata["extraction"]
    assert extraction["backend"] == "pypdf"
    assert extraction["pages"] == 3
    assert extraction["droppedLines"] >= 3
    assert extraction["joinedLines"] >= 3


def test_pdf_scan_keeps_structure_and_extraction_note(tmp_path):
    scan = ai_check.scan_docx(make_pdf(tmp_path / "thesis.pdf"))
    assert scan["sourceFormat"] == "pdf"
    assert "extraction" in scan
    assert [chunk["sectionPath"] for chunk in scan["chunks"]] == [
        ["第一章 绪论", "1.1 研究背景"],
        ["第一章 绪论", "1.2 研究现状"],
        ["第一章 绪论", "1.2 研究现状"],  # the English paragraph is its own chunk
        ["第二章 方法", "2.1 数据处理"],
    ]
    assert [chunk["lang"] for chunk in scan["chunks"]] == ["zh", "zh", "en", "zh"]


def test_pdf_without_text_layer_is_refused(tmp_path):
    path = tmp_path / "scanned.pdf"
    pdf = canvas.Canvas(str(path), pagesize=A4)
    for _ in range(2):
        pdf.rect(72, 72, 300, 500, fill=1)
        pdf.showPage()
    pdf.save()
    with pytest.raises(ValueError, match="text layer"):
        ai_check.scan_docx(path)


def test_rewrite_refuses_pdf(tmp_path):
    rewrite = load_module("ai_rewrite_docx", ROOT / "ai-check" / "scripts" / "ai_rewrite_docx.py")
    with pytest.raises(Exception, match="(?i)pdf"):
        rewrite.apply_replacements(make_pdf(tmp_path / "t.pdf"), [], tmp_path / "out.pdf")
