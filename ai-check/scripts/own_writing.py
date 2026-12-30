#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compare a scan with papers the same author wrote earlier (``scan --own-writing old1.docx old2.pdf folder/``).

A person's natural style is easily taken for AI writing. The old documents go through the same signal scan; a signal
that was as frequent there is a habit of the author, one that is clearly more frequent in the new paper departs from
the author's own writing. Both are hints for the assistant that judges: no value or rate is changed here.
Only counts and file names of the old documents are kept, never their text.

The limits below were set on papers written before 2021 (30 authors with 131 later papers in English; 22 authors in
Chinese, with much less text). CHANGELOG.md, 0.12.0, has the numbers.
"""

from __future__ import annotations

import math
import re
import statistics
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ai_check import GENERIC_CLAIM_PATTERNS, MAX_CHARS_PER_CHUNK, build_chunks, chunk_to_dict, count_chars, percent, read_source_text, split_sentences  # noqa: E402
from legacy_doc import convert_to_docx, is_legacy  # noqa: E402
from report_lang import LANGUAGES, L, T, join, using  # noqa: E402

# Below this much old text most signals could not be decided either way (see the changelog): about one Chinese journal
# paper, or a short English paper of some 3,000 words (characters are counted without spaces).
MIN_CHARS = {"zh": 8000, "en": 15000}
HABIT_MIN_PASSAGES = 2  # seen in at least two old passages …
HABIT_MIN_RATIO = 0.5  # … and at least half as often as in the paper
DEPARTS_MIN_RATIO = 2.0  # at least twice as often as in the old writing …
DEPARTS_MAX_CHANCE = 0.05  # … and less than a 5% chance of so many at the old frequency
SAME_TEXT = 0.4  # share of common text from which an old document counts as (a version of) the paper itself
SAME_PASSAGE = 0.5  # the same for one passage of an otherwise different old document
LONGER_WORK = 2.0  # an old document this many times as long as the paper may contain it (a thesis): only the common passages go
SAME_PASSAGE_IN_LONGER_WORK = 0.25
LONGEST_SENTENCE = {"zh": 250, "en": 100}  # anything longer is a table or formula that a PDF ran together
SHINGLE = {"zh": 12, "en": 24}
# Depends on recognising the section titles of the old file: a third of these were "new" in genuine papers of the same author.
NEVER_DEPARTS = ("缺少具体信息",)
WORD_LIST_SIGNAL = "泛化套话:LLM 高频词"
GROUPS = ("模板表达", "泛化套话")
CLAIM_PATTERNS = dict(GENERIC_CLAIM_PATTERNS)

MARKUP_RE = re.compile(r"\\(?:cite[a-zA-Z]*|parencite|textcite|autocite|ref|eqref|autoref|[cC]ref|label|footnotemark)\*?(?:\[[^\]]*\])*\{[^{}]*\}")
MATH_RE = re.compile(r"\$[^$]*\$")
NUMBERED_CITATION_RE = re.compile(r"\[\d+(?:\s*[-–,，、]\s*\d+)*\]")
COMMAND_RE = re.compile(r"\\[A-Za-z]+\*?|[{}~]")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*|\d+(?:\.\d+)?")


def plain(text: str) -> str:
    """Citations, inline math and LaTeX commands removed, so that a PDF and a LaTeX source can be compared."""
    text = NUMBERED_CITATION_RE.sub(" ", MATH_RE.sub(" x ", MARKUP_RE.sub(" ", text or "")))
    return re.sub(r"\s+", " ", COMMAND_RE.sub(" ", text)).strip()


def shingles(text: str, lang: str) -> set[int]:
    size = SHINGLE[lang]
    key = re.sub(r"[\W_]+", "", plain(text).lower())
    return {hash(key[start:start + size]) for start in range(len(key) - size + 1)}


def common_share(left: set[int], right: set[int]) -> float:
    """Common text as a share of the shorter one: a chapter published earlier is found in the thesis."""
    return len(left & right) / max(1, min(len(left), len(right)))


# ---------------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------------


def group_of(signal: str) -> str:
    head = signal.partition(":")[0]
    return head if head in GROUPS and head != signal else ""


def passage_signals(chunk: dict[str, Any]) -> list[str]:
    """The risk signals of a passage, one entry per stock claim ("泛化套话:A/B" is two) and without the repeated words."""
    found: list[str] = []
    text = re.sub(r"\s+", " ", str(chunk.get("text") or ""))
    for signal in (chunk.get("traceFeatures") or {}).get("riskSignals") or []:
        head = str(signal).partition(":")[0]
        if head == "泛化套话":
            found += [f"泛化套话:{label}" for label, pattern in CLAIM_PATTERNS.items() if pattern.search(text)]
        else:
            found.append("句首重复" if head == "句首重复" else str(signal))
    return list(dict.fromkeys(found))


def listed_words(chunk: dict[str, Any]) -> set[str]:
    """The words behind the "words LLMs overuse" signal, by their first letters (leverages = leveraging)."""
    return {re.sub(r"\W", "", match.group(0).lower())[:4] for match in CLAIM_PATTERNS["LLM 高频词"].finditer(re.sub(r"\s+", " ", str(chunk.get("text") or "")))}


def count_signals(chunks: Iterable[dict[str, Any]]) -> Counter[str]:
    """Number of passages with each signal; a group (template phrases, stock claims) counts a passage once."""
    counts: Counter[str] = Counter()
    for chunk in chunks:
        signals = passage_signals(chunk)
        counts.update(signals)
        counts.update({group_of(signal) for signal in signals} - {""})
    return counts


def chance_of(now: int, before: int, passages_now: int, passages_before: int) -> float:
    """Probability of at least ``now`` of the now + before hits falling into the paper when both use the signal equally often."""
    total = now + before
    share = passages_now / (passages_now + passages_before)
    if share >= 1.0:
        return 1.0
    return sum(
        math.exp(math.lgamma(total + 1) - math.lgamma(hits + 1) - math.lgamma(total - hits + 1) + hits * math.log(share) + (total - hits) * math.log(1 - share))
        for hits in range(now, total + 1)
    )


def judge_signal(signal: str, now: int, before: int, passages_now: int, passages_before: int) -> str:
    """habit: about as frequent in the old writing; departs: clearly more frequent now; unclear: too rare to say."""
    rate_now, rate_before = now / max(1, passages_now), before / max(1, passages_before)
    if before >= HABIT_MIN_PASSAGES and rate_before >= HABIT_MIN_RATIO * rate_now:
        return "habit"
    if signal not in NEVER_DEPARTS and rate_now >= DEPARTS_MIN_RATIO * rate_before and chance_of(now, before, passages_now, passages_before) <= DEPARTS_MAX_CHANCE:
        return "departs"
    return "unclear"


def sentence_stats(chunks: Iterable[dict[str, Any]], lang: str) -> dict[str, Any]:
    """Sentence length: characters in Chinese, words in English."""
    lengths = []
    for chunk in chunks:
        for sentence in split_sentences(str(chunk.get("text") or "")):
            size = count_chars(plain(sentence)) if lang == "zh" else len(WORD_RE.findall(plain(sentence)))
            if 0 < size <= LONGEST_SENTENCE[lang]:
                lengths.append(size)
    if not lengths:
        return {"sentences": 0, "mean": 0.0, "median": 0.0, "variation": 0.0}
    mean = statistics.fmean(lengths)
    return {"sentences": len(lengths), "mean": round(mean, 1), "median": round(float(statistics.median(lengths)), 1),
            "variation": round(statistics.pstdev(lengths) / mean, 2)}


# ---------------------------------------------------------------------------
# The old documents
# ---------------------------------------------------------------------------


def old_files(paths: Iterable[Path]) -> tuple[list[Path], list[dict[str, Any]]]:
    """The files to read, folders with their subfolders included, and what was left out of a folder and why."""
    from ai_batch import collect_documents  # the same rules as a batch check: no lock files, our own output, chapter files of a main .tex

    files: list[Path] = []
    left_out: list[dict[str, Any]] = []
    for path in paths:
        if not path.is_dir():
            files.append(path)
            continue
        found, skipped = collect_documents(path, path / ".no-output", recursive=True)
        files += found
        left_out += [{"name": Path(item["path"]).name, "used": False, "reason": "skipped", "detail": item["reason"]} for item in skipped]
        if not found:
            left_out.append({"name": path.name, "used": False, "reason": "empty_folder"})
    unique = {file.resolve(): file for file in files}
    return list(unique.values()), left_out


def read_old_document(path: Path, max_chars: int, include_tables: bool = False) -> list[dict[str, Any]]:
    """The passages of one old document, split and scanned like the paper. A converted copy is not kept."""
    if not path.is_file():
        raise ValueError("file not found")
    with tempfile.TemporaryDirectory(prefix="ai-check-") as folder:
        source = Path(convert_to_docx(path, Path(folder))["path"]) if is_legacy(path) else path
        text, _metadata = read_source_text(source, include_tables=include_tables)
    if path.suffix.lower() in (".tex", ".md", ".markdown"):
        text = re.sub(r"(?<!-)---(?!-)", "—", text)  # typed as three hyphens there; Word and PDF text has the dash itself
    return [chunk_to_dict(chunk) for chunk in build_chunks(text, max_chars=max_chars)]


def main_language(chunks: Iterable[dict[str, Any]]) -> str:
    sizes: Counter[str] = Counter()
    for chunk in chunks:
        sizes["en" if chunk.get("lang") == "en" else "zh"] += int(chunk.get("charCount") or 0)
    return "en" if sizes["en"] > sizes["zh"] else "zh"


def chars_of(chunks: Iterable[dict[str, Any]]) -> int:
    return sum(int(chunk.get("charCount") or 0) for chunk in chunks)


def add_comparison(scan: dict[str, Any], paths: Iterable[Path], *, include_tables: bool = False) -> dict[str, Any]:
    """Add ``ownWriting`` to a scan (counts, file names, one status per signal) and to each of its passages in the paper's language."""
    max_chars = int((scan.get("chunking") or {}).get("maxCharsPerChunk") or MAX_CHARS_PER_CHUNK)
    chunks = scan.get("chunks", [])
    lang = main_language(chunks)
    paper = [chunk for chunk in chunks if (chunk.get("lang") == "en") == (lang == "en")]
    paper_text = shingles("".join(str(chunk.get("text") or "") for chunk in paper), lang)
    files, documents = old_files([Path(path) for path in paths])
    earlier: list[dict[str, Any]] = []
    readable: list[tuple[dict[str, Any], list[dict[str, Any]], set[int]]] = []
    accepted: list[set[int]] = []
    other_language = 0
    names = Counter(path.name for path in files)
    for path in files:
        # every LaTeX project has a main.tex: the folder tells them apart
        entry: dict[str, Any] = {"name": path.name if names[path.name] == 1 else f"{path.resolve().parent.name}/{path.name}", "used": False}
        documents.append(entry)
        try:
            everything = read_old_document(path, max_chars, include_tables)
        except Exception as exc:  # one broken file must not stop the scan; it is listed with the reason
            entry.update(reason="unreadable", detail=str(exc).replace(str(path), path.name).replace(str(path.resolve()), path.name)[:300])
            continue
        old = [chunk for chunk in everything if (chunk.get("lang") == "en") == (lang == "en")]
        entry.update(chars=chars_of(old), passages=len(old))
        if chars_of(old) < 0.2 * chars_of(everything):
            other_language += chars_of(everything)
            entry["reason"] = "other_language"
            continue
        if not old:
            entry["reason"] = "no_text"
            continue
        readable.append((entry, old, shingles("".join(str(chunk.get("text") or "") for chunk in old), lang)))
    # the longest first: of a paper and an excerpt of it the paper is kept, whatever the order given
    for entry, old, text in sorted(readable, key=lambda item: -len(item[2])):
        limit = SAME_PASSAGE
        if common_share(text, paper_text) >= SAME_TEXT:
            if len(text) < LONGER_WORK * len(paper_text):
                entry["reason"] = "same_as_paper"
                continue
            limit = SAME_PASSAGE_IN_LONGER_WORK
        if any(common_share(text, other) >= SAME_TEXT for other in accepted):
            entry["reason"] = "duplicate"
            continue
        kept = [chunk for chunk in old if common_share(shingles(str(chunk.get("text") or ""), lang), paper_text) < limit]
        if not kept:
            entry["reason"] = "same_as_paper"
            continue
        if len(kept) < len(old):
            entry["passagesAlsoInPaper"] = len(old) - len(kept)
        accepted.append(text)
        entry.update(used=True, chars=chars_of(kept), passages=len(kept))
        earlier += kept

    block: dict[str, Any] = {"status": "compared", "language": lang, "minChars": MIN_CHARS[lang], "documents": documents}
    chars, paper_chars = chars_of(earlier), chars_of(paper)
    block["earlier"] = {"chars": chars, "passages": len(earlier)}
    block["paper"] = {"chars": paper_chars, "passages": len(paper)}
    scan["ownWriting"] = block
    if not paper or chars < MIN_CHARS[lang]:
        used = [entry for entry in documents if entry["used"]]
        block["status"] = "not_compared"
        block["reason"] = ("no_paper_text" if not paper else "other_language" if not used and other_language
                           else "same_as_paper" if not used and any(entry.get("reason") == "same_as_paper" for entry in documents)
                           else "too_little_text")
        return block

    before, now = count_signals(earlier), count_signals(paper)
    status = {signal: judge_signal(signal, now[signal], before[signal], len(paper), len(earlier)) for signal in now}
    known_words = set().union(*(listed_words(chunk) for chunk in earlier))
    block["earlier"]["sentenceLength"], block["paper"]["sentenceLength"] = sentence_stats(earlier, lang), sentence_stats(paper, lang)
    block["signals"] = [
        {
            "signal": signal,
            "status": status[signal],
            "earlierPassages": before[signal],
            "earlierShare": round(before[signal] / len(earlier), 4),
            "earlierPer10kChars": round(before[signal] / chars * 10000, 2),
            "paperPassages": count,
            "paperShare": round(count / len(paper), 4),
            "paperPer10kChars": round(count / paper_chars * 10000, 2),
            **({"kinds": sum(1 for other in now if group_of(other) == signal)} if signal in GROUPS else {}),
        }
        for signal, count in sorted(now.items(), key=lambda item: (-item[1], item[0]))
    ]
    for chunk in paper:
        lists: dict[str, list[str]] = {"habit": [], "departs": [], "unclear": []}
        for signal in passage_signals(chunk):
            verdict, group = status[signal], group_of(signal)
            if verdict == "unclear" and group:
                # a single phrase is mostly too rare to decide; then its whole group decides
                if status[group] == "departs" and before[signal] < HABIT_MIN_PASSAGES or status[group] == "habit" and before[signal]:
                    verdict = status[group]
            if verdict == "habit" and signal == WORD_LIST_SIGNAL and not listed_words(chunk) <= known_words:
                verdict = "unclear"  # "leverage" in an old paper does not explain "delve" in the new one
            lists[verdict].append(signal)
        chunk["ownWriting"] = lists
    return block


def judge_again(chunks: Iterable[dict[str, Any]], recheck: dict[str, Any], previous: dict[str, Any]) -> None:
    """Re-check: a passage with unchanged text whose comparison is new or different is judged again.

    Otherwise adding the old writing to a paper that was already checked would change nothing. The earlier value stays
    in the chunk as ``previousValue``.
    """
    def decided(chunk: dict[str, Any]) -> tuple[list[str], list[str]]:
        own = chunk.get("ownWriting") or {}
        return sorted(own.get("habit") or []), sorted(own.get("departs") or [])

    chunks = list(chunks)
    before = {str(chunk.get("textHash")): decided(chunk) for chunk in previous.get("chunks", [])}
    values = {item["chunkId"]: item["aigcValue"] for item in recheck["carriedResults"]}
    again = set()
    for chunk in chunks:
        if chunk["chunkId"] in values and decided(chunk) != before.get(str(chunk.get("textHash")), ([], [])):
            chunk.update(carried=False, previousValue=values[chunk["chunkId"]])
            again.add(chunk["chunkId"])
    recheck["carriedResults"] = [item for item in recheck["carriedResults"] if item["chunkId"] not in again]
    again.update(recheck["changedChunkIds"])
    recheck["changedChunkIds"] = [chunk["chunkId"] for chunk in chunks if chunk["chunkId"] in again]


# ---------------------------------------------------------------------------
# Texts: judging packs, command output, report
# ---------------------------------------------------------------------------


def sheet_header(scan: dict[str, Any]) -> list[str]:
    """Lines for the top of a judging pack, or nothing."""
    block = scan.get("ownWriting") or {}
    if block.get("status") != "compared":
        return []
    return [
        f"已和作者以往文章对比（{block['earlier']['chars']} 字，{block['earlier']['passages']} 段；只有计数，没有原文）。“以往就常用”的信号不算 AI 痕迹；"
        "“比以往明显多”的只是提醒细看，不是证据；没列出的说明不了什么。 / Compared with the author's earlier writing: a habit is not evidence of AI; a departure is a reason to look, not proof.",
        "",
    ]


def sheet_lines(chunk: dict[str, Any], scan: dict[str, Any]) -> list[str]:
    own = chunk.get("ownWriting") or {}
    block = scan.get("ownWriting") or {}
    rows = {row["signal"]: row for row in block.get("signals") or []}
    lines = []
    if own.get("habit"):
        lines.append(f"- 作者以往就常用：{'、'.join(own['habit'])}")
    if own.get("departs"):
        shown = []
        for signal in own["departs"]:
            row = rows.get(signal) or {}
            if row.get("status") != "departs":  # decided by its group
                row = rows.get(group_of(signal)) or row
            name = f"，{row['signal']}合计" if row and row["signal"] != signal else ""
            shown.append(f"{signal}（以往 {row['earlierPassages']}/{block['earlier']['passages']} 段，本文 {row['paperPassages']}/{block['paper']['passages']} 段{name}）" if row else signal)
        lines.append(f"- 比作者以往明显多：{'、'.join(shown)}")
    if own.get("unclear"):
        lines.append(f"- 出现太少，和以往比不出来：{'、'.join(own['unclear'])}")
    return lines


def reason_text(code: str) -> str:
    return {
        "unreadable": L("读不出来", "could not be read"),
        "other_language": L("和论文不是同一种语言", "in another language than the paper"),
        "no_text": L("没有可用的正文", "no usable text"),
        "same_as_paper": L("和本文内容相同或大部分相同，不能当作以往文章", "the same or largely the same text as this paper, so not earlier writing"),
        "duplicate": L("和另一份以往文章内容重复", "the same text as another earlier document"),
        "skipped": L("按文件夹规则跳过", "skipped in the folder"),
        "empty_folder": L("文件夹里没有能读的文档", "no readable document in the folder"),
    }.get(code, code)


def left_out_line(block: dict[str, Any]) -> str:
    """The old documents that were not used, with the reason, or not as a whole; "" when all were."""
    items = [f"{entry['name']}{L('（', ' (')}{reason_text(str(entry.get('reason')))}{L('）', ')')}"
             for entry in block.get("documents") or [] if not entry.get("used") and entry.get("reason") != "skipped"]
    items += [f"{entry['name']}{L(' 里和本文相同的 ', ': ')}{entry['passagesAlsoInPaper']}{L(' 段', ' passage' + ('' if entry['passagesAlsoInPaper'] == 1 else 's') + ' also found in this paper')}"
              for entry in block.get("documents") or [] if entry.get("used") and entry.get("passagesAlsoInPaper")]
    if not items:
        return ""
    return L("没有使用：", "Not used: ") + L("；", "; ").join(items) + L("。", ".")


def not_compared_text(block: dict[str, Any]) -> str:
    lang, used = block.get("language"), int((block.get("earlier") or {}).get("chars") or 0)
    name_zh, name_en = ("英文", "English") if lang == "en" else ("中文", "Chinese")
    reason = block.get("reason")
    if reason == "no_paper_text":
        return L("没有和以往文章对比：论文里没有可检测的正文。", "Not compared with earlier writing: the paper has no text to check.")
    if reason == "other_language":
        return L(f"没有和以往文章对比：论文是{name_zh}的，给的以往文章里没有{name_zh}正文。不同语言的写作习惯不能互相比较。",
                 f"Not compared with earlier writing: the paper is in {name_en} and the earlier documents are not. Habits in one language say nothing about another.")
    if reason == "same_as_paper":
        return L("没有和以往文章对比：给的文件和本文内容相同或大部分相同。请换成作者以前写的其他文章。",
                 "Not compared with earlier writing: the file given is the same or largely the same text as this paper. Use other documents the author wrote earlier.")
    return L(f"没有和以往文章对比：可用的{name_zh}旧文只有 {used} 字，至少要 {block.get('minChars')} 字。再少的话，大多数信号判断不了是不是习惯。",
             f"Not compared with earlier writing: only {used} characters of usable {name_en} text, at least {block.get('minChars')} are needed. With less, most signals cannot be called a habit or not.")


def warnings_of(block: dict[str, Any]) -> list[str]:
    """What the user must know about the comparison (printed by ``scan``, both languages)."""
    found = []
    for lang in LANGUAGES:
        with using(lang):
            found.append([text for text in (not_compared_text(block) if block.get("status") != "compared" else "", left_out_line(block)) if text])
    return [f"{chinese} / {english}" for chinese, english in zip(*found)]


def brief(block: dict[str, Any]) -> dict[str, Any]:
    """The short form for the command output."""
    out = {key: block[key] for key in ("status", "reason", "language", "minChars", "documents", "earlier", "paper") if key in block}
    for name in ("habit", "departs"):
        if block.get("signals"):
            out[name] = [row["signal"] for row in block["signals"] if row["status"] == name]
    if warnings_of(block):
        out["warnings"] = warnings_of(block)
    return out


REPORT_ROWS = 12


def report_section(block: dict[str, Any]) -> dict[str, Any]:
    """Title, texts and table rows of the report section, in the report language; HTML and PDF only lay them out.

    A row is (signal, earlier, now, label, tier key).
    """
    title = L("与作者以往文章对比", "Compared with the author's earlier writing")
    left_out = left_out_line(block)
    if block.get("status") != "compared":
        return {"title": title, "lead": not_compared_text(block), "rows": [], "lines": [left_out] if left_out else [], "note": ""}
    used = [entry for entry in block["documents"] if entry.get("used")]
    names = join(f"{entry['name']}{L('（', ' (')}{entry['chars']}{L(' 字）', ')')}" for entry in used[:8])
    if len(used) > 8:
        names += L(f" 等 {len(used)} 份", f" and {len(used) - 8} more")
    earlier, paper = block["earlier"], block["paper"]
    lead = L(f"对比材料：{names}，共 {earlier['chars']} 字、{earlier['passages']} 段。",
             f"Earlier documents, with characters used: {names}; {earlier['chars']} characters in {earlier['passages']} passages.")
    decided = [row for row in block["signals"] if row["status"] != "unclear" and row.get("kinds", 2) > 1]
    decided.sort(key=lambda row: (row["status"] != "departs", -row["paperShare"]))
    rows = []
    for row in decided[:REPORT_ROWS]:
        name = {"模板表达": L("模板表达（各种合计）", "Template phrases, all kinds"), "泛化套话": L("泛化套话（各种合计）", "Stock claims, all kinds")}.get(row["signal"]) or T(row["signal"])
        before, now = (f"{percent(row[key + 'Share']) if row[key + 'Passages'] else '0%'}{L('（', ' (')}{row[key + 'Passages']}/{side['passages']}{L(' 段）', ')')}"
                       for key, side in (("earlier", earlier), ("paper", paper)))
        departs = row["status"] == "departs"
        rows.append((name, before, now, L("明显变多", "Clearly more") if departs else L("以往就常用", "Already common"), "medium" if departs else "low"))
    lines = []
    if not rows:
        lines.append(L("没有哪种信号多到能和以往比较。", "No signal is frequent enough to compare."))
    unclear = [row for row in block["signals"] if row["status"] == "unclear" and row["signal"] not in GROUPS]
    if unclear:
        lines.append(L(f"另有 {len(unclear)} 种信号出现太少或差别不大，不下结论。", f"{len(unclear)} more signal{' is' if len(unclear) == 1 else 's are'} too rare or too little different to say anything."))
    old, new = earlier["sentenceLength"], paper["sentenceLength"]
    unit = L("词", "words") if block.get("language") == "en" else L("字", "characters")
    lines.append(L(f"平均句长：以往 {old['mean']} {unit}，本文 {new['mean']} {unit}；中位数 {old['median']:g} 和 {new['median']:g}；长短变化幅度 {old['variation']} 和 {new['variation']}（越小越整齐）。",
                   f"Mean sentence length: {old['mean']} {unit} earlier, {new['mean']} now; median {old['median']:g} and {new['median']:g}; variation {old['variation']} and {new['variation']} (lower = more even)."))
    if left_out:
        lines.append(left_out)
    note = L("百分比是出现该信号的段落占全部段落的比例。以往就常用的写法不算 AI 痕迹；明显变多只说明和以往不同，题材、文体、合作者或润色都会造成，不能证明是 AI 写的。"
             "以往文章是否由本人写成、有没有用过 AI，工具无法核实。",
             "Percentages are the share of passages with the signal. What the author always did is not a sign of AI. More of something only means different from before: another topic, "
             "genre, co-author or editing can do that, so it proves nothing. The tool cannot check who wrote the earlier documents, or whether AI was used for them.")
    return {"title": title, "lead": lead, "rows": rows, "lines": lines, "note": note}
