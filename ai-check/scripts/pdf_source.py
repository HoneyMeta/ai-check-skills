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
    r"^(?:第\s*[一二三四五六七八九十百\d]+\s*[章节]|[一二三四五六七八九十]{1,3}[、.．]|[（(][一二三四五六七八九十]{1,3}[）)]|"
    r"\d{1,2}(?:\.\d{1,2}){0,3}\.?\s+(?=[A-Z一-鿿])|"
    r"摘\s*要|Abstract|关键词|Key\s*words|参考文献|References|致\s*谢|附\s*录|Appendix|Chapter\s+\d|目\s*录$|(?:Table of )?Contents$)",
    re.I,
)
TOC_LINE = re.compile(r"(?:\.{6,}|…{3,}|·{6,})\s*(?:\d{1,4}|[ivxlcIVXLC]{1,6})\s*$")
SPACED_CJK = re.compile(r"(?:[一-鿿，。、；：] ){3,}[一-鿿，。、；：]")
NUMERIC_TOKEN = re.compile(r"(?<![A-Za-z])\d+(?:\.\d+)?%?(?![A-Za-z])")


def _mask_digits(line: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line).strip())


def _cjk(char: str) -> bool:
    return "一" <= char <= "鿿" or char in "，。；：！？、（）“”《》"


def _is_heading_line(text: str) -> bool:
    found = HEADING_LIKE.match(text)
    numbered_latin = bool(re.match(r"\d{1,2}(?:\.\d{1,2}){0,3}\.?\s+[A-Z]", text)) and not re.search(r"[.,;:]$", text)
    if not found or re.search(r"[。！？；，]", text) or ("," in text and not (numbered_latin and len(text) <= 60)):
        return False
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    if len(text) > (80 if latin * 2 > len(text) else 40):
        return False
    return len(NUMERIC_TOKEN.findall(text[found.end():])) < 2  # "4 STFT LFCN+CAM 90.82 0.9073 1.09" is a table row


def _clean_line(line: str) -> str:
    line = re.sub(r"[ \t\u00a0]+", " ", line).strip()
    line = SPACED_CJK.sub(lambda m: m.group(0).replace(" ", ""), line)  # justified "特 征 做 自 适 应"
    return re.sub(r"(?<=[a-z]) -(?=[A-Za-z])", "-", line)  # "deep -learning"


def _number_chain(lines: list[str], leading: bool) -> list[tuple[int, int]]:
    """Margin line numbers (lineno): the longest run where each next numbered line carries the previous number + 1.

    Tried from every line, widest token first; unnumbered lines (affiliations, equations) may sit in between;
    the run is then extended upwards."""
    def has(line: str, want: str) -> bool:
        if len(line) <= len(want):
            return False  # a bare number (page number, table cell) is not a numbered text line
        if leading:
            return line.startswith(want) and not line[len(want):len(want) + 1].isdigit()
        return line.endswith(want)

    best: list[tuple[int, int]] = []
    best_first = 0
    for start in range(len(lines)):
        if len(lines) - start <= len(best):
            break
        for width in (4, 3, 2, 1):
            token = lines[start][:width] if leading else lines[start][-width:]
            if len(lines[start]) <= width or not token.isdecimal() or (width > 1 and token[0] == "0"):
                continue
            value, chain = int(token), [(start, width)]
            for index in range(start + 1, len(lines)):
                want = str(value + 1)
                if has(lines[index], want):
                    chain.append((index, len(want)))
                    value += 1
            if len(chain) > len(best):
                best, best_first = chain, int(token)
    if best:
        value = best_first
        for index in range(best[0][0] - 1, -1, -1):
            if value <= 1:
                break
            want = str(value - 1)
            if has(lines[index], want):
                best.insert(0, (index, len(want)))
                value -= 1
    return best


def _strip_line_numbers(page_lines: list[list[str]]) -> tuple[list[list[str]], int]:
    """Remove lineno margin numbers when most pages carry them ("Abstract5", "underwa-461")."""
    for leading in (False, True):
        chains = [_number_chain(lines, leading) for lines in page_lines]
        busy = [index for index, lines in enumerate(page_lines) if len(lines) >= 8]
        numbered = [index for index in busy if len(chains[index]) >= max(5, 0.5 * len(page_lines[index]))]
        if not busy or len(numbered) < 0.6 * len(busy):
            continue
        removed = 0
        out = []
        for lines, chain in zip(page_lines, chains):
            lines = list(lines)
            if len(chain) >= 3:  # a figure page keeps only a few numbered lines
                for index, width in chain:
                    lines[index] = (lines[index][width:] if leading else lines[index][:-width]).strip()
                    removed += 1
            out.append([line for line in lines if line])
        return out, removed
    return page_lines, 0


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

    page_lines = [[_clean_line(line) for line in page.split("\n")] for page in pages]
    page_lines = [[line for line in lines if line] for lines in page_lines]
    page_lines, line_numbers = _strip_line_numbers(page_lines)
    # Running headers/footers: the same line (digits masked) on at least half of the pages.
    repeated: set[str] = set()
    running_title = ""
    if len(pages) >= 3:
        counts: dict[str, int] = {}
        for lines in page_lines:
            for key in {_mask_digits(line) for line in lines[:3] + lines[-3:]}:
                counts[key] = counts.get(key, 0) + 1
        # A header on every other page (thesis title left, chapter title right) appears on fewer than half of the pages.
        repeated = {key for key, count in counts.items() if len(key) <= 80 and count >= 3 and count >= 0.15 * len(pages)}
        # A chapter title repeated as a running header in a short chapter: seen on two pages or more and shaped like a heading.
        repeated |= {key for key, count in counts.items() if count >= 2 and len(key) <= 80 and _is_heading_line(key.replace("#", "1"))}
        # The thesis title as a running header: Chinese, no digits, on at least 30% of the pages.
        titles = sorted(
            ((count, key) for key, count in counts.items() if count >= 0.3 * len(pages) and "#" not in key and re.search(r"[一-鿿]", key) and not _is_heading_line(key)),
            reverse=True,
        )
        running_title = titles[0][1] if titles else ""
    dropped = 0
    kept_heading: set[str] = set()
    stream: list[str] = []
    for lines in page_lines:
        for index, line in enumerate(lines):
            edge = index < 3 or index >= len(lines) - 3
            key = _mask_digits(line)
            if PAGE_NUMBER.match(line):
                dropped += 1
                continue
            if edge and key in repeated:
                if _is_heading_line(line) and line not in kept_heading:
                    kept_heading.add(line)  # keep the heading itself once, where the chapter starts
                else:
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
        "lineNumbersRemoved": line_numbers,
        "runningTitle": running_title,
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
        if closes or _is_heading_line(line) or _is_heading_line(current) or TOC_LINE.search(line) or TOC_LINE.search(last_line):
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
