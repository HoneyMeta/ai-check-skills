#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PDF reader for AI-check (report only).

Reads the text layer with pypdf (optional dependency, BSD licence), removes running headers,
footers and page numbers, and rejoins hard-wrapped lines into paragraphs. Scanned PDFs without
a text layer are refused: AI-check does no OCR. Rewrites need the DOCX/LaTeX source, so a PDF
can be checked but never revised in place.
"""

from __future__ import annotations

import re
import statistics
from pathlib import Path
from typing import Any

SENTENCE_END = re.compile(r"[。！？!?…]$|[.:：;；]$")
PAGE_NUMBER = re.compile(r"^(?:[-–—]?\s*\d{1,4}\s*[-–—]?|第\s*\d+\s*页(?:\s*共\s*\d+\s*页)?|Page\s+\d+(?:\s+of\s+\d+)?|\d+\s*/\s*\d+|[ivxlc]{1,6})$", re.I)
HEADING_LIKE = re.compile(
    r"^(?:第[一二三四五六七八九十百\d]+[章节]|[一二三四五六七八九十]{1,3}[、.．]|[（(][一二三四五六七八九十]{1,3}[）)]|\d+(?:\.\d+){0,3}\s|"
    r"摘\s*要|Abstract|关键词|Key\s*words|参考文献|References|致\s*谢|附\s*录|Appendix|Chapter\s+\d)",
    re.I,
)


def _mask_digits(line: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line).strip())


def _cjk(char: str) -> bool:
    return "一" <= char <= "鿿" or char in "，。；：！？、（）“”《》"


def _is_heading_line(text: str) -> bool:
    return bool(HEADING_LIKE.match(text)) and len(text) <= 40 and not re.search(r"[。！？；，,]", text)


def read_pdf_text(path: Path) -> tuple[str, dict[str, Any]]:
    try:
        from pypdf import PdfReader  # type: ignore
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("PDF input needs pypdf: python -m pip install pypdf") from exc

    reader = PdfReader(str(path))
    pages = [(page.extract_text() or "").replace("\r\n", "\n").replace("\r", "\n") for page in reader.pages]
    warnings: list[str] = []
    if not pages:
        raise ValueError("the PDF has no pages")
    text_pages = sum(1 for page in pages if len(re.sub(r"\s+", "", page)) >= 50)
    if text_pages * 2 < len(pages):
        raise ValueError(
            "this PDF has no usable text layer (scanned images?). AI-check does no OCR: "
            "use the DOCX/LaTeX source or a PDF exported from Word/LaTeX"
        )

    page_lines = [[re.sub(r"[ \t ]+", " ", line).strip() for line in page.split("\n")] for page in pages]
    page_lines = [[line for line in lines if line] for lines in page_lines]
    # Running headers/footers: the same line (digits masked) on at least half of the pages.
    repeated: set[str] = set()
    if len(pages) >= 3:
        counts: dict[str, int] = {}
        for lines in page_lines:
            for key in {_mask_digits(line) for line in lines[:3] + lines[-3:]}:
                counts[key] = counts.get(key, 0) + 1
        repeated = {key for key, count in counts.items() if count * 2 >= len(pages) and len(key) <= 80}
    dropped = 0
    stream: list[str] = []
    for lines in page_lines:
        for index, line in enumerate(lines):
            edge = index < 3 or index >= len(lines) - 3
            if PAGE_NUMBER.match(line) or (edge and _mask_digits(line) in repeated):
                dropped += 1
                continue
            stream.append(line)
    paragraphs, joined = _join(stream)
    metadata: dict[str, Any] = {"title": "", "author": "", "subject": ""}
    try:
        info = reader.metadata or {}
        metadata["title"] = str(info.get("/Title") or "").strip()
        metadata["author"] = str(info.get("/Author") or "").strip()
    except Exception:  # pragma: no cover - broken info dictionaries
        pass
    if len(pages) > text_pages:
        warnings.append(f"{len(pages) - text_pages} 页几乎没有文字（可能是图片页）/ pages with almost no text")
    metadata["extraction"] = {
        "backend": "pypdf",
        "pages": len(pages),
        "droppedLines": dropped,
        "joinedLines": joined,
        "warnings": warnings,
        "note": "PDF 只能出报告；改写需要 DOCX/LaTeX 原文件 / PDF input is report-only",
    }
    return "\n".join(paragraphs), metadata


def _join(lines: list[str]) -> tuple[list[str], int]:
    """Rejoin wrapped lines: a paragraph ends at a short line that closes a sentence, or around a heading."""
    lengths = [len(line) for line in lines if len(line) >= 8]
    full = statistics.median(lengths) if lengths else 40
    paragraphs: list[str] = []
    current = ""
    last_line = ""
    joined = 0
    for line in lines:
        if not current:
            current, last_line = line, line
            continue
        closes = bool(SENTENCE_END.search(last_line)) and len(last_line) < 0.85 * full
        if closes or _is_heading_line(line) or _is_heading_line(current):
            paragraphs.append(current)
            current, last_line = line, line
            continue
        joined += 1
        if current.endswith("-") and line[:1].islower():
            current = current[:-1] + line  # de-hyphenate "accu-" + "racy"
        elif _cjk(current[-1]) or _cjk(line[0]):
            current += line
        else:
            current += " " + line
        last_line = line
    if current:
        paragraphs.append(current)
    return paragraphs, joined
