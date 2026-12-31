#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compare the judgments of two AIs on the same paper (``report … --second <files or folder>``).

The headline rate, the thresholds and every formula stay those of the first judge. This module adds the summary block
``secondOpinion``, one report section, a note on each flagged passage and a line in the Word comments. Reading the
second judge's answers is in chat_judge.py.
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path
from typing import Any, Iterable

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ai_check import (  # noqa: E402
    REPORT_MIN_VALUE, REPORT_MUTED, Result, calculate_summary, chapter_label, count_chars, coverage, document_key, get_report_rows, html_rate_bar,
    html_section, html_table, is_detectable, judgment_warnings, passage_where, percent, risk_of, write_json,
)
from chat_judge import SECOND_RESULTS_NAME, read_replies  # noqa: E402
from report_lang import L, T, excerpt, join  # noqa: E402

LISTED_FROM = 0.10  # listed: passages only one judge flags, and those both flag with values at least this far apart
REPORT_ROWS = 20
KINDS = ("both", "neither", "onlyFirst", "onlySecond")
KIND_COLORS = {"both": "#24406B", "onlyFirst": "#6D8DB8", "onlySecond": "#B4C6DE", "neither": "#E9ECEF"}
FAMILIES = (
    ("Claude", r"claude|anthropic"), ("GPT", r"gpt|openai"), ("Gemini", r"gemini"), ("DeepSeek", r"deepseek|深度求索"), ("Qwen", r"qwen|通义|千问"),
    ("豆包 / Doubao", r"doubao|豆包"), ("Kimi", r"kimi|moonshot"), ("GLM", r"\bglm|智谱"), ("文心 / ERNIE", r"ernie|文心"), ("混元 / Hunyuan", r"hunyuan|混元|元宝"),
    ("MiniMax", r"minimax"), ("星火 / Spark", r"spark|星火"), ("Grok", r"grok"),
)


def judge_id(name: str) -> str:
    """"Claude Opus 5.6", "anthropic/claude-opus-5-6" and "claude-opus-5-6-20261105" are the same model."""
    text = re.sub(r"[(（\[【].*?[)）\]】]", "", str(name).lower()).split("/")[-1].strip()
    text = re.sub(r"[-_ ]?20\d{2}[-_]?\d{2}[-_]?\d{2}$", "", text)
    return re.sub(r"[\W_]+", "", text)


def family_of(judges: Iterable[str]) -> set[str]:
    return {family for name in judges for family, pattern in FAMILIES if re.search(pattern, name, re.I)}


def flagged(result: Any) -> bool:
    return result.aigcValue >= REPORT_MIN_VALUE


def side(result: Any) -> dict[str, Any]:
    return {"aigcValue": result.aigcValue, "verdict": result.verdict, "reason": result.reason}


def compare(scan: dict[str, Any], first: list[Result], first_judges: list[str], second: dict[str, Any]) -> dict[str, Any]:
    """The summary block. ``second`` is what chat_judge.read_replies returned. Only passages that both judged are compared."""
    if not second["results"]:
        raise ValueError("no usable judgment found for --second" + (": " + "; ".join(problem_texts(second["problems"])) if second["problems"] else "")
                         + ". Ask the second AI to answer with the JSON at the end of the pack and save the whole reply.")
    by_first, by_second = {result.chunkId: result for result in first}, {result.chunkId: result for result in second["results"]}
    chunks = [chunk for chunk in scan.get("chunks", []) if chunk.get("chunkId") in by_first and chunk.get("chunkId") in by_second]
    if not chunks:
        raise ValueError("the first and the second judgment have no passage in common, so there is nothing to compare")
    ids = [chunk["chunkId"] for chunk in chunks]
    if len(ids) > 1 and all(by_first[item].aigcValue == by_second[item].aigcValue and by_first[item].reason == by_second[item].reason != "" for item in ids):
        raise ValueError("the second judgment has the same values and reasons as the first: it is a copy, not a second opinion")

    judges = {"first": " / ".join(first_judges), "second": " / ".join(second["judges"])}
    same = {judge_id(name) for name in first_judges} & {judge_id(name) for name in second["judges"]} - {""}
    families = family_of(first_judges) & family_of(second["judges"])
    size = {chunk["chunkId"]: int(chunk.get("charCount") or count_chars(str(chunk.get("text") or ""))) for chunk in chunks}
    chars = sum(size.values())
    common = coverage(scan, [by_first[item] for item in ids])
    # the same formulas as the headline, over the passages both judged
    summaries = {}
    for name, results in (("first", by_first), ("second", by_second)):
        judged = [results[item] for item in ids]
        summaries[name] = calculate_summary(scan, get_report_rows(scan, judged), judged, common)
    kinds: dict[str, list[str]] = {kind: [] for kind in KINDS}
    differing = []
    for chunk in chunks:
        one, two = by_first[chunk["chunkId"]], by_second[chunk["chunkId"]]
        counted = is_detectable(chunk.get("sectionType"))
        kind = {(True, True): "both", (True, False): "onlyFirst", (False, True): "onlySecond"}.get((counted and flagged(one), counted and flagged(two)), "neither")
        kinds[kind].append(chunk["chunkId"])
        difference = round(two.aigcValue - one.aigcValue, 3)
        if kind in ("onlyFirst", "onlySecond") or kind == "both" and abs(difference) >= LISTED_FROM:
            differing.append({"chunkId": chunk["chunkId"], "chapter": chapter_label(chunk), "where": passage_where(chunk), "excerpt": excerpt(str(chunk.get("text") or ""), 60, 120),
                              "chars": size[chunk["chunkId"]], "flaggedBy": kind, "difference": difference, "first": side(one), "second": side(two)})
    order = {item: index for index, item in enumerate(ids)}
    differing.sort(key=lambda item: (-abs(item["difference"]), order[item["chunkId"]]))
    rates = {name: summary["chapterRates"] for name, summary in summaries.items()}
    block = {
        "judges": judges,
        "sameJudge": bool(same),
        "sameFamily": sorted(families)[0] if families and not same else "",
        "threshold": REPORT_MIN_VALUE,
        "coverage": coverage(scan, second["results"]),
        "common": {"chunks": len(ids), "chars": chars, "ratio": common["ratio"], "complete": common["complete"]},
        "rates": {name: {key: summary[key] for key in ("aiRate", "suspiciousAiRate")} for name, summary in summaries.items()},
        "shares": {kind: round(sum(size[item] for item in kinds[kind]) / max(1, chars), 4) for kind in KINDS},
        "passages": {kind: len(kinds[kind]) for kind in KINDS},
        "chunkIds": {kind: kinds[kind] for kind in KINDS if kind != "neither"},
        "meanAbsoluteDifference": round(sum(abs(by_second[item].aigcValue - by_first[item].aigcValue) for item in ids) / len(ids), 3),
        "nearThreshold": sum(1 for item in differing if item["flaggedBy"] in ("onlyFirst", "onlySecond") and abs(item["difference"]) < LISTED_FROM),
        "chapters": [{"chapter": label, "chars": entry["chars"], "first": entry["aiRate"], "second": rates["second"][label]["aiRate"]} for label, entry in rates["first"].items()],
        "disagreements": differing,
        "files": second["files"],
    }
    if second["duplicates"]:
        block["duplicateChunkIds"] = second["duplicates"]
    if second["problems"]:
        block["problems"] = second["problems"]
    block["note"] = meaning(block)
    found = warnings_of(block, scan, second)
    if found:
        block["warnings"] = found
    return block


def add_second_opinion(scan: dict[str, Any], results: list[Result], judges: list[str], rows: list[dict[str, Any]], summary: dict[str, Any],
                       paths: Iterable[Path], first_files: Iterable[Path], judge: str, out_dir: Path) -> dict[str, Any]:
    """Read and compare; put ``secondOpinion`` in the summary, a note on every flagged row, and a clean copy of the answers in ``out_dir``.

    Returns {chunkId: the second Result} for the Word comments."""
    second = read_replies(paths, scan, first_files, judge)
    block = compare(scan, results, judges, second)
    by_id = {result.chunkId: result for result in second["results"]}
    for row in rows:
        row["second"] = by_id.get(row["result"].chunkId)
    clean = out_dir / SECOND_RESULTS_NAME
    write_json(clean, {"judge": block["judges"]["second"], "paper": document_key(scan), "results": [
        {"chunkId": result.chunkId, "aigcValue": result.aigcValue, "verdict": result.verdict, "reason": result.reason, "signals": result.signals} for result in second["results"]]})
    block["resultsPath"] = str(clean.resolve())
    summary["secondOpinion"] = block
    return by_id


# ---------------------------------------------------------------------------
# Texts
# ---------------------------------------------------------------------------


def named(which: str, block: dict[str, Any]) -> str:
    """"第一次（claude-opus-5-5）" or, without a judge name, "第一次"."""
    label = L("第一次", "First judgment") if which == "first" else L("第二次", "Second judgment")
    judge = block["judges"][which]
    return label + (L(f"（{judge}）", f" ({judge})") if judge else "")


def title_of(block: dict[str, Any]) -> str:
    return L("同一个模型判断两次的对比", "The same model, judged twice") if block["sameJudge"] else L("第二意见：两次判断对比", "Second opinion: two judgments compared")


def kind_label(kind: str) -> str:
    return {
        "both": L("两次都标出", "Flagged both times"),
        "neither": L("两次都没标出", "Not flagged either time"),
        "onlyFirst": L("只有第一次标出", "Flagged the first time only"),
        "onlySecond": L("只有第二次标出", "Flagged the second time only"),
    }[kind]


def meaning(block: dict[str, Any]) -> str:
    """What agreement says and what it does not."""
    advice = L("两次都标出的段落先改；只有一次标出的，请作者自己读一遍再决定。", "Revise the passages flagged both times first; read those flagged only once yourself before you decide.")
    if block["sameJudge"]:
        return L("两次用的是同一个模型，这里看到的是它自己判断得稳不稳定，不是第二意见。想要第二意见，请换一个模型再判断一次。",
                 "Both judgments come from the same model, so this shows how stable that model is, not a second opinion. For a second opinion, let a different model judge the paper. ") + advice
    text = L("两次一致不能证明文字是 AI 写的，也不能证明是人写的：两个模型可能有相同的偏差。",
             "Agreement does not prove that a text was written by AI or by a person: two models can share the same bias. ")
    if block["sameFamily"]:
        text += L(f"这里两个模型同属 {block['sameFamily']} 系列，更可能看法相近；换一家的模型，参考价值更大。",
                  f"These two models belong to the same family ({block['sameFamily']}) and are more likely to think alike; a model from another vendor tells you more. ")
    return text + advice


def lead(block: dict[str, Any]) -> str:
    rates, shares, common = block["rates"], block["shares"], block["common"]
    judge = block["judges"]["second"]
    gap = abs(round(rates["second"]["aiRate"] * 1000) - round(rates["first"]["aiRate"] * 1000)) / 10
    agree = percent(shares["both"] + shares["neither"])
    who = L(f"第二次由 {judge} 判断" if judge else "第二次判断没有写模型名称", f"The second judgment is by {judge}" if judge else "The second judgment does not name its model")
    if common["complete"]:
        scope = L(f"，覆盖全部 {common['chunks']} 段。", f" and covers all {common['chunks']} passages.")
    else:
        scope = L(f"。两次都判断过的正文占 {percent(common['ratio'])}（{common['chunks']}/{block['coverage']['chunks']} 段），下面只比较这一部分，两个 AI 率也只按这一部分计算；报告开头的 AI 率不受影响。",
                  f". Both judged {percent(common['ratio'])} of the text ({common['chunks']} of {block['coverage']['chunks']} passages); only that part is compared here, and both rates below cover that part only. "
                  "The AI rate at the top of the report does not change.")
    return who + scope + L(f"两次的 AI 率相差 {gap:.1f} 个百分点；对 {agree} 的正文看法相同（都标出或都没标出）；每段的 AIGC 值平均相差 {block['meanAbsoluteDifference']:.2f}。",
                           f" The two AI rates differ by {gap:.1f} percentage points. The judgments agree on {agree} of the text (flagged both times or neither time), and the AIGC values differ by {block['meanAbsoluteDifference']:.2f} per passage on average.")


def closing_lines(block: dict[str, Any]) -> list[str]:
    """Below the list of passages: what is not in it, and what the comparison means."""
    lines = []
    rest = block["disagreements"][REPORT_ROWS:]
    if rest:
        hidden = [item for item in rest if item["flaggedBy"] == "onlySecond"]
        text = L(f"另有 {len(rest)} 段没有列出，见 summary JSON 的 secondOpinion。", f"{len(rest)} more are not listed; see secondOpinion in the summary JSON.")
        if hidden:
            text += L("其中只有第二次标出的：", " Of these, flagged the second time only: ") + join(f"{item['chunkId']} · {T(item['chapter'])}" for item in hidden) + L("。", ".")
        lines.append(text)
    if block["nearThreshold"]:
        count = block["nearThreshold"]
        lines.append(L(f"只有一次标出的段落里，有 {count} 段两次相差不到 {LISTED_FROM:.2f}，只是落在 0.30 的两边。",
                       f"Of the passages flagged only once, {count} differ{'s' if count == 1 else ''} by less than {LISTED_FROM:.2f} and just fall{'s' if count == 1 else ''} on either side of 0.30."))
    if not block["judges"]["first"] or not block["judges"]["second"]:
        lines.append(L("有一次判断没有写模型名称，没法确认两次是不是同一个模型。", "One of the judgments does not name its model, so it is not known whether the two models are different."))
    return [*lines, block["note"]]


def no_difference() -> str:
    return L(f"没有一段只被标出一次；标出的段落里，也没有哪段两次的 AIGC 值相差 {LISTED_FROM:.2f} 以上。",
             f"No passage was flagged only once, and among the flagged ones no AIGC value differs by {LISTED_FROM:.2f} or more.")


def disagreement_title(block: dict[str, Any]) -> str:
    count = len(block["disagreements"])
    return L(f"差别较大的段落（{count} 段）", f"Passages that differ most ({count})")


def row_note(row: dict[str, Any]) -> tuple[str, str, str]:
    """(kind, note, second value) for one flagged passage of the passages table."""
    result = row.get("second")
    if result is None:
        return "none", L("第二次没有判断", "Not judged the second time"), ""
    kind = "both" if flagged(result) else "onlyFirst"
    return kind, kind_label(kind), L(f"第二次：{result.aigcValue:.3f}", f"second: {result.aigcValue:.3f}")


def comment_line(result: Any, judge: str) -> str:
    """The line in a Word comment."""
    who = L("第二次判断", "Second judgment") + (L(f"（{judge}）", f" ({judge})") if judge else "")
    if result is None:
        return L("第二次没有判断这一段", "This passage was not judged the second time")
    return who + L("：参考值 ", ": reference value ") + percent(result.aigcValue) + (L("，也标出了", ", flagged too") if flagged(result) else L("，没有标出", ", not flagged"))


def problem_texts(problems: list[dict[str, Any]]) -> list[str]:
    out = []
    for kind, zh, en in (
        ("bad_value", "数值看不懂，没有采用", "value not usable"),
        ("unreadable_entry", "这一段的 JSON 读不出来", "entry not readable"),
        ("unknown_chunk", "论文里没有这个编号", "no such passage in this scan"),
    ):
        items = [item for item in problems if item["kind"] == kind]
        if items:
            shown = join(f"{item['chunkId']}" + (f" = {item['detail']}" if item.get("detail") else "") + f" ({item['file']})" for item in items[:10]) + (" …" if len(items) > 10 else "")
            out.append(L(f"{zh}：{shown}", f"{en}: {shown}"))
    silent = [item["file"] for item in problems if item["kind"] == "no_judgments"]
    if silent:
        out.append(L(f"没有找到判断结果：{join(silent)}", f"no judgments found in {join(silent)}"))
    scaled = [item["file"] for item in problems if item["kind"] == "percent_scale"]
    if scaled:
        out.append(L(f"{join(scaled)} 用的是 0–100 分，已换算成 0–1", f"{join(scaled)} uses a 0–100 scale; converted to 0–1"))
    return out


def warnings_of(block: dict[str, Any], scan: dict[str, Any], second: dict[str, Any]) -> list[str]:
    """What the user must know about the second answers (printed by ``report``)."""
    out = problem_texts(second["problems"])
    missing = block["coverage"]["missingChunkIds"]
    if missing:
        shown = join(missing[:30]) + (f" … (+{len(missing) - 30})" if len(missing) > 30 else "")
        out.insert(0, L(f"第二次判断缺 {len(missing)} 段：{shown}。需要的话，在原来的对话里让对方补上，把回复存进同一个文件夹，再运行一次 report。",
                        f"{len(missing)} passages have no second judgment: {shown}. If you need them, ask for them in the same chat, save the reply in the same folder and run report again."))
    out += [L("第二次判断：", "Second judgment: ") + item["message"] for item in judgment_warnings(scan, second["results"]) if item["kind"] == "flat_values"]
    return out


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

HTML_STYLE = """
    .two-rates { display: grid; grid-template-columns: 1fr 1fr; border: 1px solid var(--line); border-radius: 6px; margin: 12px 0 14px; }
    .two-rates div { padding: 10px 18px 12px; } .two-rates div + div { border-left: 1px solid var(--line); }
    .two-rates .who { font-size: 12.5px; color: var(--muted); overflow-wrap: anywhere; }
    .two-rates b { display: block; font-size: 28px; line-height: 1.3; font-weight: 700; font-variant-numeric: tabular-nums; }
    .two-rates .more { font-size: 12px; color: var(--muted); }
    .shares { display: flex; height: 12px; border-radius: 3px; overflow: hidden; } .shares i { display: block; height: 100%; }
    .share-list { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px 12px; margin: 8px 0 16px; font-size: 12.5px; }
    .share-list span { color: var(--muted); display: block; } .share-list i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
    .share-list b { font-weight: 600; font-variant-numeric: tabular-nums; }
    h3 { font-size: 14px; font-weight: 650; margin: 18px 0 8px; }
    table.versus td { font-size: 13px; line-height: 1.65; } table.versus .tag { margin-bottom: 4px; }
    .tag.clear { color: var(--muted); background: #F1F3F5; }
    td.score .second { display: block; margin-top: 8px; font-size: 12px; line-height: 1.5; color: var(--muted); } td.score .second b { display: block; font-weight: 600; color: var(--ink); }
    @media (max-width: 760px) { .share-list { grid-template-columns: 1fr 1fr; } }
    @media print { .shares i, .share-list i { -webkit-print-color-adjust: exact; print-color-adjust: exact; } }
"""


def share_text(block: dict[str, Any], kind: str) -> str:
    count = block["passages"][kind]
    return percent(block["shares"][kind]) + L(f"（{count} 段）", f" ({count} passage{'' if count == 1 else 's'})")


def html_block(block: dict[str, Any], linked: set[str]) -> str:
    """The section of the HTML report. ``linked``: passages that have a row in the passages table."""
    esc = html.escape
    rates = "".join(
        f'<div><span class="who">{esc(named(which, block))}</span><b>{percent(block["rates"][which]["aiRate"])}</b>'
        f'<span class="more">{L("疑似AI率", "Suspicious share")} {percent(block["rates"][which]["suspiciousAiRate"])}</span></div>'
        for which in ("first", "second"))
    order = ("both", "onlyFirst", "onlySecond", "neither")
    bar = "".join(f'<i style="width:{block["shares"][kind] * 100:.2f}%;background:{KIND_COLORS[kind]}"></i>' for kind in order if block["shares"][kind])
    legend = "".join(f'<div><span><i style="background:{KIND_COLORS[kind]}"></i>{esc(kind_label(kind))}</span><b>{esc(share_text(block, kind))}</b></div>' for kind in order)
    body = [
        f'  <p class="lead">{esc(lead(block))}</p>',
        f'  <div class="two-rates">{rates}</div>',
        f'  <div class="shares">{bar}</div>',
        f'  <div class="share-list">{legend}</div>',
    ]
    if len(block["chapters"]) > 1:
        body.append(html_table(
            [(L("章节AI率", "AI rate of the section"), ""), (L("字数", "Characters"), "11%; text-align: right"), (L("第一次", "First"), "26%"), (L("第二次", "Second"), "26%")],
            [f'<tr><td>{esc(T(item["chapter"]))}</td><td class="num">{item["chars"]}</td><td>{html_rate_bar(item["first"])}</td><td>{html_rate_bar(item["second"])}</td></tr>' for item in block["chapters"]]))
    body.append(f"  <h3>{esc(disagreement_title(block))}</h3>")
    if block["disagreements"]:
        def cell(judged: dict[str, Any]) -> str:
            key, label, _ink, _tint = risk_of(judged["aigcValue"])
            tag = f'<span class="tag {key}">{judged["aigcValue"]:.2f} {esc(label)}</span>'
            return f'<td>{tag}<div>{esc(judged["reason"] or L("没有写理由", "No reason given"))}</div></td>'

        body.append(html_table(
            [(L("段落", "Passage"), "32%"), (L("第一次", "First"), "34%"), (L("第二次", "Second"), "34%")],
            [f'<tr><td><div class="where">' + (f'<a href="#{esc(item["chunkId"])}">{esc(item["chunkId"])}</a>' if item["chunkId"] in linked else esc(item["chunkId"]))
             + f' · {esc(item["where"])}</div>{esc(item["excerpt"])}…<div class="minor">{esc(kind_label(item["flaggedBy"]))}</div></td>{cell(item["first"])}{cell(item["second"])}</tr>'
             for item in block["disagreements"][:REPORT_ROWS]], cls="grid versus"))
    else:
        body.append(f'  <p class="lead">{esc(no_difference())}</p>')
    body += [f'  <p class="note">{esc(line)}</p>' for line in closing_lines(block)]
    return html_section(title_of(block), "\n".join(body), anchor="second-opinion")


def html_row_note(row: dict[str, Any]) -> str:
    _kind, note, value = row_note(row)
    return f'<span class="second"><b>{html.escape(note)}</b>{html.escape(value)}</span>'


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------


def pdf_block(block: dict[str, Any], kit: Any) -> list[Any]:
    """The same section for the PDF. ``kit`` has the drawing helpers of ai_check.render_pdf."""
    from reportlab.lib import colors  # type: ignore
    from reportlab.lib.units import mm  # type: ignore
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle  # type: ignore

    para, small, cell, esc = kit.para, kit.small, kit.cell, html.escape
    line, color = colors.HexColor(kit.line), colors.HexColor
    rates = Table([[[
        para(named(which, block), small), Spacer(1, 1 * mm),
        Paragraph(f'<font name="{kit.number_font}" size="17">{percent(block["rates"][which]["aiRate"])}</font>', kit.big), Spacer(1, 1 * mm),
        para(f'{L("疑似AI率", "Suspicious share")} {percent(block["rates"][which]["suspiciousAiRate"])}', small),
    ] for which in ("first", "second")]], colWidths=[kit.width / 2] * 2, hAlign="LEFT")
    rates.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, line), ("LINEAFTER", (0, 0), (0, 0), 0.6, line), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    order = ("both", "onlyFirst", "onlySecond", "neither")
    shown = [kind for kind in order if block["shares"][kind] > 0]
    total = sum(max(0.004, block["shares"][kind]) for kind in shown)
    bar = Table([[""] * len(shown)], colWidths=[kit.width * max(0.004, block["shares"][kind]) / total for kind in shown], rowHeights=[8], hAlign="LEFT")
    bar.setStyle(TableStyle([("BACKGROUND", (index, 0), (index, 0), color(KIND_COLORS[kind])) for index, kind in enumerate(shown)]
                            + [("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    legend = Table([[[Paragraph(f'<font name="{kit.font_name}" color="{KIND_COLORS[kind]}">■</font> {esc(kind_label(kind))}', kit.wrap(small, kind_label(kind))),
                      para(share_text(block, kind), cell)] for kind in order]], colWidths=[kit.width / 4] * 4, hAlign="LEFT")
    legend.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3)]))
    story = kit.h2(title_of(block), need=70 * mm)
    story += [para(lead(block), cell), Spacer(1, 2.5 * mm), rates, Spacer(1, 3 * mm), bar, legend, Spacer(1, 2 * mm)]
    if len(block["chapters"]) > 1:
        story += [kit.grid(
            [L("章节AI率", "AI rate of the section"), L("字数", "Characters"), L("第一次", "First"), L("第二次", "Second")],
            [[para(T(item["chapter"]), cell), para(item["chars"], kit.number), kit.rate_bar(item["first"]), kit.rate_bar(item["second"])] for item in block["chapters"]],
            [0.37, 0.11, 0.26, 0.26], numeric=(1,)), Spacer(1, 3.5 * mm)]
    story += [kit.keep(26 * mm), para(disagreement_title(block), kit.sub_title), Spacer(1, 1.5 * mm)]
    if block["disagreements"]:
        def judged_cell(judged: dict[str, Any]) -> list[Any]:
            key, label, ink, _tint = risk_of(judged["aigcValue"])
            ink = REPORT_MUTED if key == "clear" else ink  # the grey of the strip is too pale for text
            return [Paragraph(f'<font color="{ink}">{judged["aigcValue"]:.2f} {esc(label)}</font>', kit.wrap(cell, label)), para(judged["reason"] or L("没有写理由", "No reason given"), kit.reason)]

        story.append(kit.grid(
            [L("段落", "Passage"), L("第一次", "First"), L("第二次", "Second")],
            [[[para(f'{item["chunkId"]} · {item["where"]}', small), para(f'{item["excerpt"]}…', kit.reason),
               Paragraph(f'<font color="{REPORT_MUTED}">{esc(kind_label(item["flaggedBy"]))}</font>', kit.wrap(small, kind_label(item["flaggedBy"])))],
              judged_cell(item["first"]), judged_cell(item["second"])] for item in block["disagreements"][:REPORT_ROWS]],
            [0.32, 0.34, 0.34]))
    else:
        story.append(para(no_difference(), cell))
    story.append(Spacer(1, 1.5 * mm))
    return story + [para(text, small) for text in closing_lines(block)]
