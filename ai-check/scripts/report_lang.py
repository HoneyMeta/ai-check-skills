#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Report language: Chinese (default) or English.

``L(zh, en)`` picks one of two phrases, ``T(label)`` translates a fixed label (signal names, risk tiers, skipped
kinds …). Labels in the scan and results JSON stay Chinese; they are translated only when a report is written.
"""

from __future__ import annotations

import contextlib
import re
from typing import Any, Iterable, Iterator

LANGUAGES = ("zh", "en")
_language = "zh"

CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]")

EN: dict[str, str] = {
    # risk tiers and section types
    "高风险": "High risk", "中风险": "Medium risk", "低风险": "Low risk", "未标出": "Not flagged", "未判断": "Not judged",
    "摘要": "Abstract", "结论": "Conclusion", "正文": "Body",
    # signal groups
    "模板表达": "Template phrase", "泛化套话": "Stock claim", "句首重复": "Repeated sentence opener", "具体证据": "Concrete evidence",
    # signals
    "句式节奏过于均匀": "Very even sentence rhythm", "连接词密集": "Dense connectors", "破折号偏多": "Many dashes",
    "贡献罗列结构": "Contribution-list structure", "目标表述泛化": "Vague goal", "效果表述缺少数据": "Claimed effect without data",
    "句首评价副词": "Evaluative adverbs as openers", "缺少具体信息": "No specific details", "领域方法细节": "Method details from the field",
    "定量结果支撑": "Quantitative results", "限制条件说明": "Limits stated",
    # template phrases (Chinese prose)
    "首先其次最后模板": "first / second / finally template", "一是二是三是罗列": "one-two-three listing", "此外同时另外堆叠": "stacked additive connectors",
    "一方面另一方面对称句": "on the one hand / on the other hand", "不仅而且对称句": "not only / but also", "综上所述": "in summary",
    "总而言之类收束": "all-in-all closer", "由此可见": "it can be seen that", "值得注意的是": "it is worth noting", "不可否认": "undeniably",
    "毋庸置疑": "undoubtedly", "显而易见": "obviously", "众所周知": "as is well known", "不言而喻": "it goes without saying",
    "随着发展开头": "\"with the development of\" opener", "背景浪潮套语": "\"in the era of\" opener", "不是而是反转句": "not X but Y",
    "扮演角色套语": "plays a role", "提供新思路收束": "\"offers new ideas\" closer", "从到再到递进": "from X to Y to Z",
    # template phrases (both languages)
    "设问自答": "question answered at once", "冒号揭示句": "colon reveal", "意义拔高尾句": "tail that inflates significance", "否定递进句": "\"not merely X; it Y\"",
    # stock claims
    "重要意义套话": "\"great significance\"", "广阔前景套话": "\"broad prospects\"", "理论实践价值套话": "\"theoretical and practical value\"",
    "高效可靠可信泛化目标": "\"efficient and reliable system\"", "深入全面研究": "\"in-depth study\"", "一系列问题挑战": "\"a series of challenges\"",
    "赋能助力流行语": "\"empower\" buzzwords", "关键作用套话": "\"plays a key role\"", "支撑基础套话": "\"solid foundation\"", "日益凸显套话": "\"increasingly important\"",
    "参考价值套话": "\"some reference value\"", "政务流行语": "administrative buzzwords", "深层逻辑流行语": "\"underlying logic\" buzzwords",
    "LLM 高频词": "words LLMs overuse",
    # concrete evidence
    "引用编号": "citations", "实验指标": "metrics with numbers", "统计量": "statistics", "模型或方法名": "model or method names",
    "实验结果表述": "experimental results", "限定或取舍": "stated scope or choices",
    # context notes
    "论文结构说明": "outline of the paper", "步骤描述": "steps of a procedure", "符号说明": "symbol definitions", "引文占比高": "mostly quoted text", "本章小结": "chapter summary",
    # leftovers of a chat
    "对话回复语": "Chat reply", "AI 工具引用标记": "Citation marker of an AI tool", "未填写的占位符": "Unfilled placeholder", "Markdown 符号": "Markdown markup",
    # skipped text
    "目录": "table of contents", "封面与题名信息": "cover and title", "其他非正文内容": "other text outside the body", "基金、作者、分类号等信息": "funding, author and classification lines", "关键词": "keywords",
    "参考文献": "references", "附录": "appendix", "原创性声明与授权书": "declarations", "在学期间成果与简历": "publications and CV", "致谢": "acknowledgements",
    "符号与缩略语表": "symbols and abbreviations", "图表目录": "lists of figures and tables", "图表标题": "captions", "表格内容": "table text",
    "过短的行（标题、列表项等）": "very short lines", "按 --only-section / --exclude-section 排除": "left out with --only-section / --exclude-section",
}


def language() -> str:
    return _language


@contextlib.contextmanager
def using(lang: str) -> Iterator[None]:
    """Write everything inside the block in this language."""
    global _language
    if lang not in LANGUAGES:
        raise ValueError(f"report language must be one of {', '.join(LANGUAGES)}")
    previous, _language = _language, lang
    try:
        yield
    finally:
        _language = previous


def L(zh: str, en: str) -> str:
    return en if _language == "en" else zh


def T(label: Any) -> str:
    """A fixed label in the report language; anything that is not a known label comes back unchanged."""
    text = str(label or "")
    if _language != "en":
        return text
    if text in EN:
        return EN[text]
    head, colon, tail = text.partition(":")
    if colon and head in EN:
        parts = tail.split("/")
        known = tail not in EN and any(part in EN for part in parts)  # "In conclusion/summary" is one label, not two
        return f"{EN[head]}: {', '.join(EN.get(part, part) for part in parts) if known else EN.get(tail, tail)}"
    return text


def join(items: Iterable[str]) -> str:
    return L("、", ", ").join(items)


def one_language(message: Any) -> str:
    """"中文 / English" messages of the scanner: only the English half in an English report."""
    text = str(message or "")
    if _language != "en":
        return text
    found = re.match(r"^.*[\u3000-\u9fff\uff00-\uffef].*?/\s([^\u3000-\u9fff\uff00-\uffef]+)$", text, re.S)
    return found.group(1).strip() if found else text


def excerpt(text: str, chinese: int = 40, latin: int = 90) -> str:
    """The start of a passage; other scripts than Chinese are cut between words."""
    flat = re.sub(r"\s+", " ", text or "").strip()
    if not is_latin(flat[:latin]) or len(flat) <= latin:
        return flat[:chinese] if not is_latin(flat[:latin]) else flat
    return flat[:latin].rsplit(" ", 1)[0] if " " in flat[latin // 2:latin] else flat[:latin]


def is_latin(text: Any) -> bool:
    """No Chinese characters or punctuation: such text must be wrapped at spaces."""
    return not CJK_RE.search(str(text or ""))


def pick(requested: str | None, reasons: Iterable[str], scan: dict[str, Any], detect: Any) -> str:
    """auto: the language the assistant wrote its reasons in, so that a report never mixes two; without reasons, the paper's."""
    if requested in LANGUAGES:
        return str(requested)
    if requested not in (None, "", "auto"):
        raise ValueError("--lang must be auto, zh or en")
    words = " ".join(reason for reason in reasons if reason.strip())
    if words:
        return detect(words)
    sizes = {"zh": 0, "en": 0}
    for chunk in scan.get("chunks", []):
        sizes["en" if chunk.get("lang") == "en" else "zh"] += int(chunk.get("charCount") or len(str(chunk.get("text") or "")))
    return "en" if sizes["en"] > sizes["zh"] else "zh"
