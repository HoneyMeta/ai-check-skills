#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI-check deterministic DOCX scanner and report generator.

This script deliberately does not call any AI model and does not calculate final
AI-writing probabilities. It extracts DOCX text, builds chunks, scans
explainable trace features, and renders reports from assistant-provided results.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable, Literal

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from legacy_doc import convert_to_docx, is_legacy, original_stem  # noqa: E402
from report_lang import L, T, excerpt, is_latin, join, language, one_language, pick, using  # noqa: E402
from source_formats import HEADING_MARK, TEXT_SUFFIXES, heading_mark, parse_heading, read_text_source  # noqa: E402


SectionType = Literal[
    "abstract",
    "keywords",
    "chapter_title",
    "body",
    "conclusion",
    "references",
    "other",
]
Importance = Literal["high", "medium", "low"]
Sensitivity = Literal["high", "medium", "low"]
Verdict = Literal["ai", "human", "suspicious"]


MAX_CHARS_PER_CHUNK = 900
REPORT_MIN_VALUE = 0.30
REPORT_FRAGMENT_MAX_CHARS = 360
REPORT_FRAGMENT_MIN_CHARS = 24
OFFICIAL_SITE = "https://honeymeta.com/easyidea/"
DETECTION_SCOPE = (
    "ChatGPT/GPT、Claude、Gemini、DeepSeek、通义千问 Qwen、豆包、Kimi、智谱 GLM、文心一言、"
    "腾讯元宝/混元、MiniMax、讯飞星火、Grok 等大模型生成或润色的文本（包括但不限于）"
)
DETECTION_SCOPE_EN = (
    "text generated or polished by large language models such as ChatGPT/GPT, Claude, Gemini, DeepSeek, Qwen, Doubao, Kimi, GLM, "
    "ERNIE Bot, Tencent Yuanbao/Hunyuan, MiniMax, iFlytek Spark and Grok"
)


TEMPLATE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("首先其次最后模板", re.compile(r"首先[\s\S]{0,120}其次[\s\S]{0,120}(?:最后|最终)")),
    ("一是二是三是罗列", re.compile(r"一是[\s\S]{0,120}二是[\s\S]{0,120}三是")),
    ("此外同时另外堆叠", re.compile(r"此外[\s\S]{0,120}同时[\s\S]{0,120}另外")),
    ("一方面另一方面对称句", re.compile(r"一方面[\s\S]{0,120}另一方面")),
    ("不仅而且对称句", re.compile(r"不仅[\s\S]{0,120}(?:而且|更|还|也)")),
    ("综上所述", re.compile(r"综上所述")),
    ("总而言之类收束", re.compile(r"总而言之|总的来说|综合来看|简而言之")),
    ("由此可见", re.compile(r"由此可见")),
    ("值得注意的是", re.compile(r"值得(?:注意|一提|关注)的是|需要指出的是|不难发现")),
    ("不可否认", re.compile(r"不可否认")),
    ("毋庸置疑", re.compile(r"毋庸置疑")),
    ("显而易见", re.compile(r"显而易见")),
    ("众所周知", re.compile(r"众所周知")),
    ("不言而喻", re.compile(r"不言而喻")),
    ("随着发展开头", re.compile(r"随着.{0,24}?的?(?:快速|飞速|迅猛|迅速|不断|持续|蓬勃)发展")),
    ("背景浪潮套语", re.compile(r"在.{0,20}?(?:大背景|背景|浪潮|时代)下")),
    # 2025-2026 LLM habits: reframing contrast, role phrasing, "provides new ideas" closers, staged ranges
    ("不是而是反转句", re.compile(r"(?:并非|不是|不只是|不仅仅是)[^。！？；\n]{1,30}?而是")),
    ("扮演角色套语", re.compile(r"扮演(?:着)?[^。！？；]{0,8}?角色")),
    ("提供新思路收束", re.compile(r"为[^。！？；]{0,30}?提供(?:了)?(?:新的|有益的|重要的|有效的|一种)?(?:思路|视角|参考|借鉴|启示|路径)")),
    ("从到再到递进", re.compile(r"从[^。！？；]{1,12}?到[^。！？；]{1,12}?再到")),
    # 0.6: rhetorical question answered at once, colon reveals, "彰显了…的重要性" sentence tails
    ("设问自答", re.compile(r"[？?][”\"」]?\s*(?:答案(?:就)?是|答案很简单|原因(?:就)?在于|原因很简单|这是因为|关键(?:就)?在于|这意味着)")),
    ("冒号揭示句", re.compile(r"(?:关键|核心|本质|答案|秘诀)(?:就|其实)?(?:在于|是)\s*[:：]|问题(?:就|其实)?在于\s*[:：]")),
    (
        "意义拔高尾句",
        re.compile(r"[，,][^。！？；]{0,30}?(?:体现|彰显|凸显|折射|印证)(?:了|出)[^。！？；]{0,30}?(?:重要性|必要性|价值|意义|潜力|优越性)(?=[。！？；]|$)"),
    ),
    # English academic prose
    ("In conclusion/summary", re.compile(r"\b(?:in conclusion|in summary|to sum up|all in all)\b", re.I)),
    ("It is worth noting", re.compile(r"\bit is (?:worth noting|important to note|noteworthy) that\b", re.I)),
    ("not only…but also", re.compile(r"\bnot only\b[\s\S]{0,120}\bbut also\b", re.I)),
    ("Firstly/Secondly/Finally", re.compile(r"\bfirst(?:ly)?,[\s\S]{0,240}\bsecond(?:ly)?,[\s\S]{0,240}\b(?:finally|lastly|third(?:ly)?),", re.I)),
    ("In today's… opener", re.compile(r"\bin (?:today's|the modern|an era of|the rapidly evolving|the ever-evolving)\b", re.I)),
    ("not just X, it's Y", re.compile(r"\b(?:it'?s|this is|is) not (?:just|merely|only|simply) (?:about )?[^.;]{1,80}?[,;—–-]\s*(?:but|it'?s|it is)\b", re.I)),
    ("In the realm/landscape of", re.compile(r"\bin the (?:realm|landscape|ever-changing world|dynamic world) of\b", re.I)),
    ("serves as a testament", re.compile(r"\bserves? as an? (?:testament|cornerstone|catalyst|stark reminder|powerful reminder)\b", re.I)),
    ("highlights the importance", re.compile(r"\b(?:highlight|underscore|emphasi[sz]e)s? the (?:importance|need|significance|critical role)\b", re.I)),
    ("设问自答", re.compile(r"\?[”\"]?\s+(?:The answer is|The answer lies|The reason is|The short answer|Simply put)\b")),
    (
        "冒号揭示句",
        re.compile(r"\bthe (?:key|core|central|real|main|big) (?:insight|takeaway|point|lesson|idea|question) (?:here )?is(?: simple| clear| this)?\s*:", re.I),
    ),
    (
        "意义拔高尾句",
        re.compile(r",\s(?:highlighting|underscoring|emphasi[sz]ing|showcasing|reinforcing) (?:the|its|their|how|our)\b", re.I),
    ),
    (
        "否定递进句",
        re.compile(r"\b(?:does|do|did|is|are|was|were) not (?:merely|simply|just) [^.;:]{1,60}?(?:;|—|–|,\s*but(?! also))\s*(?:it|they|this|rather)?\b", re.I),
    ),
]

CONNECTORS = (
    "因此",
    "然而",
    "同时",
    "此外",
    "另外",
    "由此可见",
    "综上",
    "进一步",
    "相较之下",
    "具体而言",
    "首先",
    "其次",
    "最后",
    "一方面",
    "另一方面",
)

EN_CONNECTOR_RE = re.compile(
    r"\b(?:moreover|furthermore|additionally|in addition|however|therefore|consequently|thus|hence|"
    r"nevertheless|notably|importantly|overall|specifically)\b",
    re.I,
)

GENERIC_CLAIM_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("重要意义套话", re.compile(r"(?:具有|具备).{0,12}(?:重要|重大).{0,12}(?:意义|价值)")),
    ("广阔前景套话", re.compile(r"(?:广阔|良好).{0,8}(?:应用)?前景|前景(?:十分|非常)?广阔")),
    ("理论实践价值套话", re.compile(r"理论价值.{0,12}现实意义|现实意义.{0,12}理论价值")),
    ("高效可靠可信泛化目标", re.compile(r"(?:高效|可靠|可信|智能化|实用化).{0,18}(?:系统|框架|方案)")),
    ("深入全面研究", re.compile(r"(?:深入|全面).{0,8}研究")),
    ("一系列问题挑战", re.compile(r"一系列.{0,8}(?:问题|挑战)")),
    ("赋能助力流行语", re.compile(r"赋能|助力|深度融合|全方位|多维度|新范式|新路径|新思路")),
    ("关键作用套话", re.compile(r"发挥(?:着)?.{0,6}(?:重要|关键|不可替代|积极)(?:的)?作用|至关重要|举足轻重")),
    ("支撑基础套话", re.compile(r"(?:提供|奠定)(?:了)?.{0,6}(?:有力|坚实|重要)(?:的)?(?:支撑|基础|保障)")),
    ("日益凸显套话", re.compile(r"日益(?:增长|突出|凸显|重要|广泛|迫切)|愈发(?:重要|突出)")),
    ("参考价值套话", re.compile(r"具有一定的?(?:参考|借鉴|指导|应用)(?:价值|意义)")),
    ("政务流行语", re.compile(r"抓手|提质增效|降本增效|全链条|多措并举|落地见效")),
    ("深层逻辑流行语", re.compile(r"底层逻辑|深层逻辑|核心要义|归根结底|究其本质|本质上[，,]")),
    # English LLM-flavoured vocabulary; each hit is weak evidence only
    (
        "LLM 高频词",
        re.compile(
            r"\b(?:delve[sd]?|delving|tapestry|testament to|pivotal|underscor(?:e|es|ed|ing)|showcas(?:e|es|ed|ing)|"
            r"intricate|multifaceted|realm|seamless(?:ly)?|cutting-edge|ever-evolving|paving the way|"
            r"shed(?:s|ding)? light on|navigat(?:e|es|ing) the complexities|game[- ]changer|"
            r"foster(?:s|ed|ing)?|leverag(?:e|es|ed|ing)|holistic|nuanced|meticulous(?:ly)?|commendable|interplay|"
            r"a myriad of|plethora|bolster(?:s|ed|ing)?|elucidat(?:e|es|ed|ing)|unveil(?:s|ed|ing)?|harness(?:es|ed|ing)?)\b",
            re.I,
        ),
    ),
    ("crucial role", re.compile(r"\bplay(?:s|ing)? an? (?:crucial|pivotal|vital|key|significant|important) role\b", re.I)),
    ("significant implications", re.compile(r"\b(?:significant|profound|far-reaching) (?:implications|potential)\b|\bbroad (?:application )?prospects\b", re.I)),
]

METHOD_NAME_RE = re.compile(
    r"\b(?:CNN|RNN|LSTM|GRU|Transformer|BERT|GPT-?\d*|ResNet-?\d*|U-?Net|YOLO\w*|ViT|Grad-CAM|XGBoost|SVM|CQT|MFCC|"
    r"BSCQT|DCAM|DCAMNet|AB-CQT|DFAM|DFAMNet)\b"
    # generic CamelCase / acronym model names with >=3 chars, e.g. BiLSTM, EfficientNet-B0, LoRA
    r"|\b(?=[A-Za-z0-9-]{3,}\b)[A-Z][A-Za-z]*[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)?\b"
)

EVIDENCE_MARKER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "引用编号",
        re.compile(
            r"\[\d+(?:\s*[-–,，、]\s*\d+)*\]|\([A-Z][A-Za-z-]+(?: et al\.)?,? \d{4}[a-z]?\)"
            r"|\\(?:cite[a-zA-Z]*|parencite|textcite|autocite)\*?(?:\[[^\]]*\])*\{[^}]+\}|\[@[\w:.-]+"
        ),
    ),
    (
        "实验指标",
        re.compile(
            r"\d+(?:\.\d+)?\s*(?:%|％|G\s*FLOPs?|FLOPs?|MB|GB|ms|s|Hz|kHz|MHz|dB|mAP|AUC|F1|BLEU|ROUGE|mIoU|PSNR|SSIM)(?![A-Za-z])",
            re.I,
        ),
    ),
    ("统计量", re.compile(r"\bp\s*[<=>≤]\s*0?\.\d+|±|95\s*%\s*CI|\bn\s*=\s*\d+|标准差|置信区间")),
    ("模型或方法名", METHOD_NAME_RE),
    (
        "实验结果表述",
        re.compile(r"实验结果(?:表明|显示|验证)|准确率|召回率|计算复杂度|消融|对比实验|数据集|\b(?:ablation|baseline|dataset|benchmark)s?\b", re.I),
    ),
    (
        "限定或取舍",
        re.compile(
            r"在.{0,18}(?:条件|场景|约束|限制)下|针对.{0,24}(?:问题|场景|任务)|本文(?:聚焦|采用|选取|限定)"
            r"|\b(?:under the (?:condition|assumption)|limited to|we (?:restrict|focus on|chose|choose|adopt))\b",
            re.I,
        ),
    ),
]


@dataclass
class TraceFeatures:
    riskSignals: list[str]
    mitigatingSignals: list[str]
    templatePhrases: list[str]
    connectorCount: int
    connectorDensity: float
    sentenceCount: int
    sentenceLengthVariance: float | None
    sentenceLengthCV: float | None
    uniformSentenceRhythm: bool
    genericClaimCount: int
    evidenceMarkers: list[str]
    repeatedOpeners: list[str]
    unquantifiedClaimCount: int
    # Context that explains formulaic wording (thesis roadmap, procedure steps, symbol list,
    # quoted text, chapter summary). Neither risk nor mitigation: the assistant weighs it.
    contextNotes: list[str] = field(default_factory=list)
    # The words behind a signal, one short excerpt per signal: {"模板表达:背景浪潮套语": "在数字经济快速发展的背景下"}.
    signalExamples: dict[str, str] = field(default_factory=dict)


@dataclass
class Chunk:
    chunkId: str
    sectionType: SectionType
    sectionTitle: str | None
    text: str
    charCount: int
    importance: Importance
    traceFeatures: TraceFeatures
    chapterTitle: str | None = None
    sectionPath: list[str] = field(default_factory=list)
    lang: str = "zh"
    sectionRole: str = "other"
    textHash: str = ""


@dataclass
class Result:
    chunkId: str
    sensitivity: Sensitivity
    aigcValue: float
    verdict: Verdict
    reason: str
    signals: list[str]


def unique_limited(values: Iterable[str], limit: int = 8) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        item = str(value).strip()
        if not item or item in seen:
            continue
        seen.add(item)
        out.append(item)
        if len(out) >= limit:
            break
    return out


def count_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", text or ""))


def normalize_paragraphs(text: str) -> list[str]:
    return [
        re.sub(r"\s+", " ", line).strip()
        for line in re.split(r"\n+", (text or "").replace("\r\n", "\n").replace("\r", "\n"))
        if re.sub(r"\s+", " ", line).strip()
    ]


SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?；;])\s*|(?<=[.])\s+(?=[A-Z0-9\"“(\[])")


def join_sentences(left: str, right: str) -> str:
    """Re-join split sentences: CJK needs no separator, Latin text needs the space back."""
    if not left:
        return right
    if re.search(r"[A-Za-z0-9.,;:!?)\]\"”]$", left) and re.match(r"[A-Za-z0-9\"“(\[]", right):
        return f"{left} {right}"
    return f"{left}{right}"


# A period after these is an abbreviation, not a sentence end ("Fig. 3", "Smith et al. (2020)", "i.e. 50").
ABBREVIATION_END_RE = re.compile(r"(?:\b(?:Figs?|Eqs?|Tabs?|Refs?|Secs?|Nos?|Vols?|vs|etc|cf|approx|resp|et al)|\be\.g|\bi\.e)\.$", re.I)


def split_sentences(text: str) -> list[str]:
    # Only sentence-level statistics use this; split_paragraph and textHash keep the plain split.
    merged: list[str] = []
    for part in SENTENCE_SPLIT_RE.split(text or ""):
        part = part.strip()
        if not part:
            continue
        if merged and ABBREVIATION_END_RE.search(merged[-1]):
            merged[-1] = join_sentences(merged[-1], part)
        else:
            merged.append(part)
    return [re.sub(r"\s+", " ", item).strip() for item in merged if count_chars(item) > 5]


UNQUANTIFIED_CLAIM_RE = re.compile(
    r"(?:显著|有效|大幅|明显|极大|充分)(?:地)?(?:提升|提高|改善|增强|降低|减少|优化|促进)"
    r"|\b(?:significantly|substantially|greatly|dramatically|markedly|considerably) (?:improv|enhanc|reduc|boost|outperform|increas|decreas)",
    re.I,
)


def sentence_opener(sentence: str) -> str:
    """First word (Latin) or first two characters (CJK) of a sentence, for repetition checks."""
    stripped = re.sub(r"^[\s\"“”'‘’(（\[【]+", "", sentence)
    latin = re.match(r"[A-Za-z]+", stripped)
    if latin:
        return latin.group(0).lower()
    cjk = re.match(r"[\u4e00-\u9fff]{2}", stripped)
    return cjk.group(0) if cjk else ""


def repeated_openers(sentences: list[str]) -> list[str]:
    """Openers used by >= 3 sentences and >= 40% of the passage ("本文…本文…本文…")."""
    if len(sentences) < 4:
        return []
    counts: dict[str, int] = {}
    for sentence in sentences:
        opener = sentence_opener(sentence)
        if opener and opener not in ("the", "a", "an", "in", "it", "we"):
            counts[opener] = counts.get(opener, 0) + 1
    return [opener for opener, count in counts.items() if count >= 3 and count / len(sentences) >= 0.4]


EXAMPLE_LIMIT = 36


def signal_excerpt(text: str) -> str:
    """At most 36 characters of the matched words (English: 72, cut between words): the start and end of a longer match."""
    one = re.sub(r"\s+", " ", text or "").strip()
    if is_latin(one) and " " in one:
        if len(one) <= 2 * EXAMPLE_LIMIT:
            return one
        head, tail = one[:35], one[-35:]
        return f"{head.rsplit(' ', 1)[0]}…{tail.split(' ', 1)[-1]}"
    return one if len(one) <= EXAMPLE_LIMIT else f"{one[:16]}…{one[-16:]}"


def unquantified_claims(sentences: list[str]) -> int:
    """Sentences that claim a strong effect ("显著提升", "significantly improves") without any number."""
    return sum(1 for sentence in sentences if UNQUANTIFIED_CLAIM_RE.search(sentence) and not re.search(r"\d", sentence))


def pattern_count(text: str, pattern: re.Pattern[str]) -> int:
    return len(pattern.findall(text or ""))


ROADMAP_RE = re.compile(r"第[一二三四五六七八九十\d]{1,3}章|\b(?:Chapter|Section)\s+\d+", re.I)
SEQUENCE_WORD_RE = re.compile(
    r"首先|其次|然后|接着|随后|再次|最后|第[一二三四五六七八九十\d]步|步骤\s*\d|\b(?:first(?:ly)?|second(?:ly)?|then|next|finally|step\s+\d)\b",
    re.I,
)
UNIT_RE = re.compile(r"\d\s*(?:ms|s|Hz|kHz|dB|%|％|mm|cm|m|kg|g|mg|mL|ml|℃|°C|K|V|A|W|px|epochs?|层|次|个|轮|帧|维|倍)(?![A-Za-z])")
SYMBOL_DEFINITION_RE = re.compile(
    r"(?:^|[，,；;：:\s（(])(?:\$[^$]{1,30}\$|[A-Za-zͰ-Ͽ][A-Za-z0-9_Ͱ-Ͽ′'^{}\\]{0,8})\s*(?:为|表示|代表|是指|denotes|represents)"
)
QUOTED_SPAN_RE = re.compile(r"“[^”]{2,}”|「[^」]{2,}」|\"[^\"]{2,}\"")
CHAPTER_SUMMARY_RE = re.compile(r"本章小结|章节小结|^小\s*结$|^(?:chapter\s+)?summary$", re.I)


def context_notes(normalized: str, sentences: list[str], section_title: str | None = None) -> list[str]:
    """Explanations for formulaic but legitimate wording; they never lower or raise a value by themselves."""
    notes: list[str] = []
    if len(ROADMAP_RE.findall(normalized)) >= 3:
        notes.append("论文结构说明")
    steps = [sentence for sentence in sentences if SEQUENCE_WORD_RE.search(sentence)]
    concrete = [sentence for sentence in steps if re.search(r"\d", sentence) or METHOD_NAME_RE.search(sentence) or UNIT_RE.search(sentence)]
    if len(steps) >= 2 and len(concrete) >= 2 or len(steps) == 1 and len(SEQUENCE_WORD_RE.findall(steps[0])) >= 3 and len(re.findall(r"\d", steps[0])) >= 2:
        notes.append("步骤描述")
    if len(SYMBOL_DEFINITION_RE.findall(normalized)) >= 3:
        notes.append("符号说明")
    total = count_chars(normalized)
    if total and sum(count_chars(match) for match in QUOTED_SPAN_RE.findall(normalized)) / total >= 0.4:
        notes.append("引文占比高")
    if section_title and CHAPTER_SUMMARY_RE.search(re.sub(r"^[\d.\s]+", "", section_title.strip())):
        notes.append("本章小结")
    return notes


EVALUATIVE_OPENER_RE = re.compile(
    r"^[\"“(]?(?:Crucially|Importantly|Notably|Ultimately|Fundamentally|Interestingly|Remarkably|Critically|Essentially)\s*,"
)
RISK_SIGNAL_LIMIT = 12
CONCRETE_DETAIL_RE = re.compile(r"\d|\$|[①②③④⑤⑥⑦⑧⑨⑩]")
UNSPECIFIC_ROLES = ("methods", "results", "discussion")
UNSPECIFIC_MIN_CHARS = 200


def lacks_specifics(normalized: str, section_role: str | None, notes: list[str]) -> bool:
    """A long methods/results/discussion passage with no number, citation, method name, formula or quote."""
    if section_role not in UNSPECIFIC_ROLES or count_chars(normalized) < UNSPECIFIC_MIN_CHARS:
        return False
    if {"符号说明", "步骤描述", "引文占比高"} & set(notes):
        return False
    return not (
        CONCRETE_DETAIL_RE.search(normalized)
        or EVIDENCE_MARKER_PATTERNS[0][1].search(normalized)
        or METHOD_NAME_RE.search(normalized)
        or QUOTED_SPAN_RE.search(normalized)
    )


def scan_trace_features(text: str, section_title: str | None = None, section_role: str | None = None) -> TraceFeatures:
    normalized = re.sub(r"\s+", " ", text or "").strip()
    sentences = split_sentences(normalized)
    sentence_lengths = [count_chars(sentence) for sentence in sentences]
    variance: float | None = None
    cv: float | None = None
    if sentence_lengths:
        avg = sum(sentence_lengths) / len(sentence_lengths)
        variance = sum((length - avg) ** 2 for length in sentence_lengths) / len(sentence_lengths)
        cv = math.sqrt(variance) / avg if avg else None
    # Coefficient of variation instead of raw variance so the same rule works for Chinese
    # (short sentences) and English (long sentences counted in letters).
    notes = context_notes(normalized, sentences, section_title)
    # A chapter roadmap or a symbol list is uniform by nature; its rhythm says nothing.
    uniform = len(sentences) >= 4 and cv is not None and cv < 0.3 and not {"论文结构说明", "符号说明"} & set(notes)

    template_phrases = unique_limited((label for label, pattern in TEMPLATE_PATTERNS if pattern.search(normalized)), 12)
    evaluative_openers = sum(1 for sentence in sentences if EVALUATIVE_OPENER_RE.search(sentence))
    connector_count = sum(normalized.count(connector) for connector in CONNECTORS) + pattern_count(normalized, EN_CONNECTOR_RE)
    connector_density = round(connector_count / len(sentences), 3) if sentences else 0.0
    # Chinese "——" pairs and English em dashes used as clause glue.
    dash_count = normalized.count("——") + len(re.findall(r"(?<!—)—(?!—)", normalized))

    generic_labels: list[str] = []
    generic_count = 0
    generic_example = ""
    for label, pattern in GENERIC_CLAIM_PATTERNS:
        count = pattern_count(normalized, pattern)
        if count:
            generic_count += count
            generic_labels.append(label)
            if not generic_example:
                found = pattern.search(normalized)
                generic_example = found.group(0) if found else ""

    evidence_markers = unique_limited(
        label for label, pattern in EVIDENCE_MARKER_PATTERNS if pattern.search(normalized)
    )
    method_names = {match.group(0) for match in METHOD_NAME_RE.finditer(normalized)}
    openers = repeated_openers(sentences)
    unquantified = unquantified_claims(sentences)

    contribution = re.search(
        r"主要研究工作如下|具体研究内容如下|本文(?:提出|构建|设计).{0,80}(?:方法|框架).{0,80}(?:实验结果|结果表明)"
        r"|\b(?:our|the main) contributions (?:are|of this (?:paper|work))\b",
        normalized,
        re.I,
    )
    vague_goal = re.search(r"(?:旨在|力求|致力于).{0,40}(?:高效|可靠|可信|智能化|实用化)", normalized)
    generic_signal = f"泛化套话:{'/'.join(unique_limited(generic_labels, 3))}" if generic_count else ""

    risk_signals = [
        *(f"模板表达:{label}" for label in template_phrases),
        "句式节奏过于均匀" if uniform else "",
        "连接词密集" if connector_density >= 0.45 and connector_count >= 3 else "",
        "破折号偏多" if dash_count >= 2 else "",
        generic_signal,
        "贡献罗列结构" if contribution else "",
        "目标表述泛化" if vague_goal else "",
        f"句首重复:{'/'.join(openers)}" if openers else "",
        "效果表述缺少数据" if unquantified else "",
        "句首评价副词" if evaluative_openers >= 2 else "",
        "缺少具体信息" if lacks_specifics(normalized, section_role, notes) else "",
    ]

    mitigating = [
        *(f"具体证据:{label}" for label in evidence_markers),
        "领域方法细节" if len(method_names) >= 2 else "",
        "定量结果支撑"
        if re.search(r"\d+(?:\.\d+)?\s*[%％]", normalized)
        and re.search(r"准确率|提升|降低|复杂度|FLOPs?|\b(?:improv|reduc|outperform|accuracy)", normalized, re.I)
        else "",
        "限制条件说明"
        if re.search(r"(?:但|然而|不过).{0,40}(?:限制|不足|难以|约束|挑战)", normalized)
        or re.search(r"\b(?:however|but|although)\b.{0,80}\b(?:limit(?:ation|ed|s)?|cannot|fails?|constraints?|drawbacks?)\b", normalized, re.I)
        else "",
    ]

    final_signals = unique_limited(risk_signals, RISK_SIGNAL_LIMIT)
    examples: dict[str, str] = {}
    for label, pattern in TEMPLATE_PATTERNS:
        if f"模板表达:{label}" in final_signals and f"模板表达:{label}" not in examples:
            found = pattern.search(normalized)
            if found and found.group(0).strip():
                examples[f"模板表达:{label}"] = signal_excerpt(found.group(0))
    if generic_signal in final_signals and generic_example.strip():
        examples[generic_signal] = signal_excerpt(generic_example)
    if contribution and "贡献罗列结构" in final_signals:
        examples["贡献罗列结构"] = signal_excerpt(contribution.group(0))
    if vague_goal and "目标表述泛化" in final_signals:
        examples["目标表述泛化"] = signal_excerpt(vague_goal.group(0))
    if unquantified and "效果表述缺少数据" in final_signals:
        claim = next((sentence for sentence in sentences if UNQUANTIFIED_CLAIM_RE.search(sentence) and not re.search(r"\d", sentence)), "")
        if claim:
            examples["效果表述缺少数据"] = signal_excerpt(claim)

    return TraceFeatures(
        riskSignals=final_signals,
        mitigatingSignals=unique_limited(mitigating),
        templatePhrases=template_phrases,
        connectorCount=connector_count,
        connectorDensity=connector_density,
        sentenceCount=len(sentences),
        sentenceLengthVariance=round(variance, 3) if variance is not None else None,
        sentenceLengthCV=round(cv, 3) if cv is not None else None,
        uniformSentenceRhythm=uniform,
        genericClaimCount=generic_count,
        evidenceMarkers=evidence_markers,
        repeatedOpeners=openers,
        unquantifiedClaimCount=unquantified,
        contextNotes=notes,
        signalExamples=examples,
    )


SENTENCE_END_RE = re.compile(r"[。！？!?；;]")
NUMBERED_HEADING_RE = re.compile(r"^(?:第[一二三四五六七八九十百千万\d]+[章节部分篇]|[0-9]+(?:\.[0-9]+){0,4}(?:\s+|[、.．]\s*)?[一-鿿A-Za-z])")
# "2019年以来……"、"3种方法……"、"20%的样本……" are sentences that merely start with a number.
NUMBER_STARTS_SENTENCE_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?\s*(?:年|月|日|%|％|个|种|项|名|人|次|倍|篇|组|类|位|家|台|款|条|株|只|例|天|小时|分钟|秒)")
# Words that start with one of those measure characters: "1.2 人工智能发展现状", "2.3 类别不平衡", "3.1 组件设计".
UNIT_WORD_RE = re.compile(
    r"^[0-9]+(?:\.[0-9]+)*\s+(?:人工|人类|人機|人机|人才|人口|人员|人文|人體|人体|人物|人群|人脸|人為|人为|人際|人际|类别|类型|类比|类脑|组件|组织|组成|组合|组网|"
    r"项目|个性|个体|个人|个案|位置|位姿|位移|条件|条款|次优|次级|次生|例题|例证|家庭|家族|家用|天气|天线|天然|台灣|台湾|台站|台风|种群|种子|种类|"
    r"名称|名词|篇章|款式|株型|日志|日常|日程|月度|年度|年龄|年代|倍频|倍增|秒级)"
)
# "1.2 人工智能…", "3.1 组件设计": a dotted section number, a space, then a word that happens to start with a measure character.
DOTTED_COUNT_NOUN_RE = re.compile(r"^[0-9]{1,2}(?:\.[0-9]{1,2})+\s+[个种项名人次篇组类位家台款条株只例]")
SPACED_CHAPTER_RE = re.compile(r"^第\s*([一二三四五六七八九十百\d]{1,4})\s*([章篇节])\s*")
TABLE_ROW_NUMBER_RE = re.compile(r"(?<![A-Za-z\d.])\d+(?:\.\d+)?%?(?![A-Za-z\d])")
MEASURE_ONLY_RE = re.compile(r"^(?:dB|Hz|kHz|MHz|GHz|ms|s|min|h|m|cm|mm|nm|μm|um|km|kg|g|mg|mL|ml|L|V|mV|A|mA|W|kW|K|Pa|kPa|MPa|N|rpm|fps|bit|bits|px|pt|epochs?)\b", re.I)
CAPTION_RE = re.compile(r"^(?:图|表|Fig\.?|Figure|Table)\s*\d+(?:[.\-－–]\d+)*(?:\s+|[:：.．]\s*|$)", re.I)


def tighten_heading(text: str) -> str:
    """"第 1 章 绪论" → "第1章 绪论" (Word templates often put spaces around the chapter number)."""
    normalized = re.sub(r"\s+", " ", text or "").strip()
    return SPACED_CHAPTER_RE.sub(lambda m: f"第{m.group(1)}{m.group(2)} ", normalized).strip()


def looks_like_numbered_heading(text: str) -> bool:
    """A numbered heading such as "1 绪论" or "第二章 方法": short, no sentence punctuation."""
    normalized = tighten_heading(text)
    if not NUMBERED_HEADING_RE.match(normalized):
        return False
    if NUMBER_STARTS_SENTENCE_RE.match(normalized) and not (DOTTED_COUNT_NOUN_RE.match(normalized) or UNIT_WORD_RE.match(normalized)):
        return False
    if count_chars(normalized) > 60 or SENTENCE_END_RE.search(normalized):
        return False
    plain = re.match(r"^([0-9]+(?:\.[0-9]+){0,4})[、.．]?\s*(.*)$", normalized)
    if plain and not normalized.startswith("第"):
        parts = plain.group(1).split(".")
        title = plain.group(2)
        if int(parts[0]) == 0 or int(parts[0]) > 30 or any(len(part) > 2 for part in parts):
            return False  # 0.5 mm, 2019 …, 3.125 …
        if title[:1].islower() or MEASURE_ONLY_RE.match(title):
            return False  # "10 dB", "2 dB at 5 kHz", "3 layers"
        if len(TABLE_ROW_NUMBER_RE.findall(title)) >= 2:
            return False  # a table row: "4 STFT LFCN+CAM 90.82 0.9073 1.09"
    return True


def looks_like_caption(text: str) -> bool:
    """Figure/table captions like "表3.2 实验参数". Body sentences such as "表2给出了……" are kept."""
    normalized = re.sub(r"\s+", " ", text or "").strip()
    if not CAPTION_RE.match(normalized):
        return False
    return count_chars(normalized) <= 60 and not SENTENCE_END_RE.search(normalized[:-1])


# Personal or administrative back matter that is not judged as academic prose.
NON_PROSE_SECTION_RE = re.compile(
    r"(?:致\s*谢|谢辞|后记|作者简介|个人简历|攻读.{0,12}(?:成果|论文|学位期间.*)|Acknowledg(?:e)?ments?)[:：]?",
    re.I,
)


# ---------------------------------------------------------------------------
# Document structure: heading levels, front-matter labels, back matter
# ---------------------------------------------------------------------------

CN_DIGITS = "一二三四五六七八九十"
CN_LEVEL1_RE = re.compile(r"^([一二三四五六七八九十]{1,3})\s*[、.．]\s*(\S.*)$")
CN_LEVEL2_RE = re.compile(r"^[（(]([一二三四五六七八九十]{1,3})[）)]\s*(\S.*)$")
CN_CHAPTER_RE = re.compile(r"^第[一二三四五六七八九十百\d]{1,4}[章篇]")
CN_SECTION_RE = re.compile(r"^第[一二三四五六七八九十百\d]{1,4}节")
EN_CHAPTER_RE = re.compile(r"^Chapter\s+(?:\d{1,2}|[IVXL]{1,5})\b[\s:.\-–—]*\S", re.I)
ROMAN_HEADING_RE = re.compile(r"^([IVX]{1,4})\.\s+([A-Z][A-Za-z0-9 ,:&'()/\-]{2,80})$")
DOTTED_NUMBER_RE = re.compile(r"^(\d+(?:\.\d+)+)")

# Labels of journal front matter and thesis metadata; such lines are never judged as prose.
METADATA_LINE_RE = re.compile(
    r"^[\s*【\[［]*(?:中图分类号|中图法分类号|文献标(?:志|识)码|文章编号|DOI|基金项目|基金|资助项目|作者简介|"
    r"通(?:讯|信)作者|收稿日期|修回日期|录用日期|网络出版(?:时间|日期)?|(?:本文)?引用格式|"
    r"Received|Accepted|Revised|Published online|Funding|Foundation items?|Corresponding authors?|Biograph(?:y|ies)|"
    r"Citation|CLC number|Document code|Article ID)[\s*】\]］]*\s*[:：]",
    re.I,
)
KEYWORDS_LINE_RE = re.compile(r"^[\s*【\[［]*(?:关\s*键\s*(?:词|字)|Key\s*words?|Index\s+Terms)[\s*】\]］]*\s*[:：—–-]?", re.I)
INLINE_ABSTRACT_RE = re.compile(r"^[\s*]*(?:[【\[［]\s*(?:摘\s*要|内容摘要|中文摘要|Abstract)\s*[】\]］]|Abstract\s*[—–])\s*[:：]?\s*", re.I)

# Back matter that is not the author's academic prose; skipped until the next level-1 heading.
BACK_MATTER_KINDS: list[tuple[str, re.Pattern[str]]] = [
    ("appendix", re.compile(r"^(?:附\s*录|Appendix|Appendices)(?:\s*[A-Z一二三四五六七八九十\d]+)?", re.I)),
    ("declaration", re.compile(r"^(?:学位论文|毕业论文)?(?:原创性|独创性)(?:声明|说明)|^(?:学位论文)?(?:版权)?使用授权|^关于(?:学位)?论文使用授权|^(?:学位论文)?版权声明")),
    ("achievements", re.compile(r"^(?:攻读|在学|在读).{0,16}(?:成果|论文|项目)|^(?:作者)?在学期间.{0,12}成果|^个人简历|^作者简介$|^(?:作者)?简历")),
    ("acknowledgements", re.compile(r"^(?:致\s*谢|谢\s*辞|后\s*记)$|^Acknowledg(?:e)?ments?$", re.I)),
    ("symbols", re.compile(r"^(?:主要)?符号(?:说明|表|对照表)$|^缩略(?:语|词)(?:表|说明|对照表)?$|^(?:List of (?:Symbols|Abbreviations)|Nomenclature)$", re.I)),
    ("lists", re.compile(r"^(?:插)?图(?:目录|索引|清单)$|^表(?:格)?(?:目录|索引|清单)$|^附[图表]清单$|^List of (?:Figures|Tables)$", re.I)),
]

SECTION_ROLE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("introduction", re.compile(r"绪论|緒論|引言|前言|导论|導論|研究背景|Introduction|Background and motivation", re.I)),
    ("related_work", re.compile(r"相关工作|相關工作|相关研究|相關研究|文献综述|文獻綜述|文獻探討|研究现状|研究現狀|国内外.{0,4}现状|理论基础|理論基礎|Related work|Literature review|Background", re.I)),
    ("methods", re.compile(r"方法|模型|算法|設計|设计|实现|實現|框架|原理|材料与|材料與|Method|Approach|Model|Framework|Algorithm|Design|Implementation", re.I)),
    ("results", re.compile(r"实验|實驗|结果|結果|分析|评估|評估|测试|測試|验证|驗證|仿真|Experiment|Result|Evaluation|Analysis", re.I)),
    ("discussion", re.compile(r"讨论|討論|Discussion", re.I)),
    ("conclusion", re.compile(r"结论|結論|总结|總結|结束语|結束語|展望|小结|小結|Conclusion|Summary", re.I)),
]


def cn_number(value: str) -> int:
    """一 → 1, 十二 → 12, 二十三 → 23 (enough for heading numbers)."""
    if not value:
        return 0
    if "十" not in value:
        return CN_DIGITS.index(value[0]) + 1 if value[0] in CN_DIGITS else 0
    tens, _, ones = value.partition("十")
    return (CN_DIGITS.index(tens) + 1 if tens else 1) * 10 + (CN_DIGITS.index(ones) + 1 if ones else 0)


def roman_number(value: str) -> int:
    numerals = {"I": 1, "V": 5, "X": 10, "L": 50}
    total = 0
    for index, char in enumerate(value):
        current = numerals.get(char, 0)
        total += -current if index + 1 < len(value) and numerals.get(value[index + 1], 0) > current else current
    return total


def heading_shaped(text: str, limit: int = 30) -> bool:
    """Short, no sentence punctuation and no comma: a heading, not a list item or a sentence."""
    return count_chars(text) <= limit and not re.search(r"[。！？!?；;，,]", text)


@dataclass
class DocumentStructure:
    chapterStyle: bool = False        # 第X章 / Chapter N / 1.1-style numbering present
    cnLevel1: frozenset[int] = frozenset()  # numbers of heading-shaped 一、 lines
    cnLevel2: frozenset[int] = frozenset()  # numbers of heading-shaped （一） lines
    roman: frozenset[int] = frozenset()     # numbers of "I. INTRODUCTION"-style lines
    markChapterLevel: int = 1          # source outline level that holds the chapters


def analyze_structure(paragraphs: list[str]) -> DocumentStructure:
    level1: set[int] = set()
    level2: set[int] = set()
    roman: set[int] = set()
    chapter_style = False
    dotted = 0
    mark_levels: list[tuple[int, str]] = []
    for raw in paragraphs:
        marked = parse_heading(raw)
        text = marked[1] if marked else raw.strip()
        if marked and marked[0]:
            mark_levels.append((marked[0], text))
        if CN_CHAPTER_RE.match(tighten_heading(text)) and looks_like_numbered_heading(text):
            chapter_style = True
        if looks_like_numbered_heading(text) and DOTTED_NUMBER_RE.match(text):
            dotted += 1
        found = CN_LEVEL1_RE.match(text)
        if found and heading_shaped(text):
            level1.add(cn_number(found.group(1)))
        found = CN_LEVEL2_RE.match(text)
        if found and heading_shaped(text):
            level2.add(cn_number(found.group(1)))
        found = ROMAN_HEADING_RE.match(text)
        if found:
            roman.add(roman_number(found.group(1)))
    # Outline level of the chapters: the shallowest level used at least twice
    # (a lone "# Title" above "## 摘要 / ## 1 Introduction" is the document title, not a chapter).
    levels = [level for level, _text in mark_levels]
    counts = {level: levels.count(level) for level in set(levels)}
    repeated = [level for level, count in counts.items() if count >= 2]
    chapter_level = min(repeated) if repeated else (min(counts) if counts else 1)
    return DocumentStructure(
        chapterStyle=chapter_style or dotted >= 2,
        cnLevel1=frozenset(level1),
        cnLevel2=frozenset(level2),
        roman=frozenset(roman),
        markChapterLevel=chapter_level,
    )


def _in_sequence(number: int, numbers: frozenset[int]) -> bool:
    return number - 1 in numbers or number + 1 in numbers


def numbered_heading_level(text: str, structure: DocumentStructure) -> int | None:
    """Outline level implied by a heading's own numbering, or None when it is not a numbered heading."""
    normalized = tighten_heading(text)
    if count_chars(normalized) > 80 or SENTENCE_END_RE.search(normalized[:-1]):
        return None
    if CN_CHAPTER_RE.match(normalized) and looks_like_numbered_heading(normalized):
        return 1
    if CN_SECTION_RE.match(normalized) and looks_like_numbered_heading(normalized):
        return 2
    if EN_CHAPTER_RE.match(normalized):
        return 1
    found = ROMAN_HEADING_RE.match(normalized)
    if found and _in_sequence(roman_number(found.group(1)), structure.roman):
        return 1
    found = CN_LEVEL1_RE.match(normalized)
    if found and heading_shaped(normalized) and _in_sequence(cn_number(found.group(1)), structure.cnLevel1):
        return 3 if structure.chapterStyle else 1
    found = CN_LEVEL2_RE.match(normalized)
    lone_first = found is not None and cn_number(found.group(1)) == 1 and bool(structure.cnLevel1)  # （一） under 一、
    if found and heading_shaped(normalized) and (lone_first or _in_sequence(cn_number(found.group(1)), structure.cnLevel2)):
        return 4 if structure.chapterStyle else 2
    if looks_like_numbered_heading(normalized):
        dotted = DOTTED_NUMBER_RE.match(normalized)
        if dotted:
            return dotted.group(1).count(".") + 1
        # "1. 数据来源" under 一、/（一） headings is a third-level heading in Chinese journals
        return 3 if structure.cnLevel1 and not structure.chapterStyle else 1
    return None


def heading_number(text: str) -> tuple[int, ...] | None:
    """(3,) for "第3章 …" / "3 Methods", (3, 2) for "3.2 …"; None when the heading has no Arabic or Chinese chapter number."""
    normalized = tighten_heading(text)
    found = re.match(r"^第([一二三四五六七八九十百\d]{1,4})[章篇]", normalized)
    if found:
        value = found.group(1)
        return (int(value) if value.isdigit() else cn_number(value),)
    found = re.match(r"^([0-9]{1,2}(?:\.[0-9]{1,2}){0,4})(?:[、.．]|\s)", normalized)
    if found and looks_like_numbered_heading(normalized):
        return tuple(int(part) for part in found.group(1).split("."))
    return None


def back_matter_kind(text: str) -> str | None:
    compact = re.sub(r"\s+", "", text or "")
    spaced = re.sub(r"\s+", " ", text or "").strip()
    for kind, pattern in BACK_MATTER_KINDS:
        if pattern.search(compact) or pattern.search(spaced):
            return kind
    bare = strip_heading_number(text)
    if bare != spaced:  # "5 Acknowledgements", "六、致谢"
        for kind, pattern in BACK_MATTER_KINDS:
            if kind in ("acknowledgements", "declaration", "achievements") and (pattern.search(bare) or pattern.search(bare.replace(" ", ""))):
                return kind
    return None


def infer_section_role(section_type: str, chapter_title: str | None, section_title: str | None) -> str:
    if section_type in ("abstract", "conclusion"):
        return section_type
    for title in (section_title, chapter_title):
        cleaned = re.sub(r"^(?:第[一二三四五六七八九十百\d]+[章节]|Chapter\s+\w+|[\d.]+|[一二三四五六七八九十]+[、.．]|[（(][一二三四五六七八九十]+[）)])\s*", "", str(title or ""), flags=re.I)
        if not cleaned:
            continue
        for role, pattern in SECTION_ROLE_RULES:
            if pattern.search(cleaned):
                return role
    return "other"


def detect_lang(text: str) -> str:
    cjk = len(re.findall(r"[一-鿿]", text or ""))
    latin = len(re.findall(r"[A-Za-z]", text or ""))
    return "zh" if cjk and cjk * 5 >= latin else "en" if latin else "zh"


def text_hash(text: str) -> str:
    return hashlib.sha1(comparable_text(text).encode("utf-8")).hexdigest()[:12]


def document_key(scan: dict[str, Any]) -> str:
    """Eight characters that stand for exactly this text in this division: chunk-0001 exists in every paper."""
    hashes = [str(chunk.get("textHash") or text_hash(str(chunk.get("text") or ""))) for chunk in scan.get("chunks", [])]
    return hashlib.sha1("|".join(hashes).encode("utf-8")).hexdigest()[:8]


HEADING_NUMBER_PREFIX_RE = re.compile(
    r"^(?:第\s*[一二三四五六七八九十百\d]{1,4}\s*[章篇节]|\d{1,2}[.．、]?|[IVX]{1,4}[.．]|[一二三四五六七八九十]{1,3}[、.．])\s*(?=[A-Za-z\u4e00-\u9fff])"
)
REFERENCES_TITLE_RE = re.compile(r"^(参考文献|References?|Bibliography|ReferenceList|ReferencesandNotes|WorksCited|LiteratureCited)$", re.I)


def strip_heading_number(text: str) -> str:
    """"8 References" → "References", "七、参考文献" → "参考文献" (short heading lines only)."""
    normalized = re.sub(r"\s+", " ", text or "").strip()
    if len(normalized) > 40:
        return normalized
    return HEADING_NUMBER_PREFIX_RE.sub("", normalized, count=1)


# What a chapter title after the reference list does not contain, and an entry or a caption there does.
REFERENCE_ITEM_RE = re.compile(r"[:：,，;；]|(?:19|20)\d{2}|-$")


def is_references_heading(paragraph: str) -> bool:
    marked = parse_heading(paragraph)
    return bool(REFERENCES_TITLE_RE.match(re.sub(r"\s+", "", strip_heading_number(marked[1] if marked else paragraph))))


def infer_section_type(text: str) -> SectionType:
    compact = re.sub(r"\s+", "", text or "")
    bare = re.sub(r"\s+", "", strip_heading_number(text))
    if bare != compact and (REFERENCES_TITLE_RE.match(bare) or NON_PROSE_SECTION_RE.fullmatch(bare)):
        compact = bare  # "8 References", "5 Acknowledgements": numbered, still not body text
    if re.fullmatch(r"目录|目次|TableofContents", compact, re.I):
        return "other"
    if re.match(r"^(摘要|中文摘要|Abstract)([:：].*)?$", compact, re.I):
        return "abstract"
    if re.match(r"^(关键词|关键字|Keywords?)[:：]?", compact, re.I):
        return "keywords"
    if re.match(r"^(结论|总结|结束语|展望|Conclusion)([:：].*)?$", compact, re.I):
        return "conclusion"
    if REFERENCES_TITLE_RE.match(compact):
        return "references"
    if NON_PROSE_SECTION_RE.fullmatch(compact):
        return "other"
    if looks_like_numbered_heading(text):
        return "chapter_title"
    return "body"


def is_standalone_heading(text: str, section_type: SectionType) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    if section_type in ("references", "other"):
        compact = re.sub(r"\s+", "", strip_heading_number(text))
    if section_type == "abstract":
        return bool(re.fullmatch(r"摘要|中文摘要|Abstract", compact, re.I))
    if section_type == "keywords":
        return bool(re.fullmatch(r"关键词|关键字|Keywords?[:：]?", compact, re.I))
    if section_type == "conclusion":
        return bool(re.fullmatch(r"结论|总结|结束语|展望|Conclusion", compact, re.I))
    if section_type == "references":
        return bool(REFERENCES_TITLE_RE.match(compact))
    if section_type == "other":
        return bool(NON_PROSE_SECTION_RE.fullmatch(compact))
    return False


def importance_for(section_type: SectionType) -> Importance:
    if section_type in ("abstract", "conclusion"):
        return "high"
    if section_type in ("references", "keywords", "chapter_title"):
        return "low"
    return "medium"


def is_detectable(section_type: SectionType) -> bool:
    return section_type in ("abstract", "body", "conclusion")


TOC_LEADER_RE = re.compile(r"(?:\.{6,}|…{3,}|·{6,})(?:\d{1,4}|[ivxlcdm]{1,6})?$", re.I)


def is_toc_entry(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    if not compact:
        return False
    if re.fullmatch(r"目录|目次|TableofContents", compact, re.I):
        return True
    if TOC_LEADER_RE.search(compact):
        return True  # dot leaders, with or without the page number: "1.1 研究背景..........3"
    if re.match(r"^(目录|目次)", compact) and re.search(r"(?:摘要|Abstract|第[一二三四五六七八九十百千万\d]+章|[0-9]+(?:\.[0-9]+){1,4})", compact, re.I):
        return True
    return bool(
        re.match(
            r"^(摘要|Abstract|ABSTRACT|第[一二三四五六七八九十百千万\d]+章|[0-9]+(?:\.[0-9]+){1,4}).{0,80}(?:[ivxlcdm]+|\d+)$",
            compact,
            re.I,
        )
    )


def is_cover_or_metadata(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    if not compact or len(compact) <= 2:
        return True
    if re.search(r"原创性声明|授权声明|使用授权|版权|学位论文|毕业论文|学校代码|分类号|密级|学号|作者签名|导师签名|指导教师|学院|专业|研究方向|答辩委员会|论文题目|英文题目", compact):
        return True
    if len(compact) <= 260 and not re.search(r"[。！？!?；;]", text or ""):
        return True
    return bool(re.fullmatch(r"摘要|中文摘要|Abstract|关键词|关键字|Keywords?|目录|目次|参考文献|References", compact, re.I))


def strip_section_label(text: str, section_type: SectionType) -> str:
    normalized = (text or "").strip()
    if section_type == "abstract":
        return re.sub(r"^(?:摘\s*要|中文摘要|Abstract)\s*[:：]?\s*", "", normalized, flags=re.I).strip() or normalized
    if section_type == "conclusion":
        return re.sub(r"^(?:结论|总结|结束语|展望|Conclusion)\s*[:：]?\s*", "", normalized, flags=re.I).strip() or normalized
    return normalized


TABLE_TOKEN_RE = re.compile(r"[-+−]?\d+(?:[.,]\d+)*%?")


def looks_like_table_rows(text: str) -> bool:
    """Table rows left in PDF or plain text: space-separated cells, mostly bare numbers, no sentence punctuation.

    Counted by whitespace tokens, so a Chinese sentence full of numbers ("2019年1月至2023年12月收治的1200例…") is not a table."""
    tokens = (text or "").split()
    if len(tokens) < 5 or count_chars(text) < 24:
        return False
    numeric = sum(1 for token in tokens if TABLE_TOKEN_RE.fullmatch(token))
    return numeric / len(tokens) >= 0.4 and len(re.findall(r"[。！？；，;]|[.!?,](?:\s|$)", text)) <= 1


def is_non_content_text(text: str, section_type: SectionType | None = None) -> bool:
    normalized = re.sub(r"\s+", " ", text or "").strip()
    compact = re.sub(r"\s+", "", normalized)
    if not compact:
        return True
    if section_type and not is_detectable(section_type):
        return True
    if is_toc_entry(normalized):
        return True
    if re.match(r"^(?:关键词|关键字|Keywords?)[:：]?", compact, re.I):
        return True
    if re.fullmatch(r"参考文献|References", compact, re.I):
        return True
    if looks_like_numbered_heading(normalized):
        return True
    if count_chars(normalized) <= 60 and re.match(r"^(?:\([一二三四五六七八九十\d]+\)|（[一二三四五六七八九十\d]+）|[一二三四五六七八九十\d]+[、.．])", normalized) and not re.search(r"[。！？!?；;，,：:]", normalized):
        return True
    if looks_like_caption(normalized):
        return True
    return False


def split_paragraph(paragraph: str, max_chars: int = MAX_CHARS_PER_CHUNK) -> list[str]:
    normalized = paragraph.strip()
    if count_chars(normalized) <= max_chars:
        return [normalized]
    pieces: list[str] = []
    current = ""
    for sentence in SENTENCE_SPLIT_RE.split(normalized):
        sentence = sentence.strip()
        if not sentence:
            continue
        if current and count_chars(current + sentence) > max_chars:
            pieces.append(current.strip())
            current = sentence
        else:
            current = join_sentences(current, sentence)
    if current.strip():
        pieces.append(current.strip())
    return pieces or [normalized[:max_chars]]


def compact_chunks(chunks: list[Chunk], max_chars: int = MAX_CHARS_PER_CHUNK) -> list[Chunk]:
    compacted: list[Chunk] = []
    pending: dict[str, Any] | None = None

    def flush() -> None:
        nonlocal pending
        if not pending:
            return
        text = str(pending["text"])
        role = infer_section_role(pending["sectionType"], pending.get("chapterTitle"), pending.get("sectionTitle"))
        compacted.append(
            Chunk(
                chunkId=f"chunk-{len(compacted) + 1:04d}",
                sectionType=pending["sectionType"],
                sectionTitle=pending.get("sectionTitle"),
                text=text,
                charCount=count_chars(text),
                importance=pending["importance"],
                traceFeatures=scan_trace_features(text, pending.get("sectionTitle"), role),
                chapterTitle=pending.get("chapterTitle"),
                sectionPath=list(pending.get("sectionPath") or []),
                lang=pending.get("lang") or "zh",
                sectionRole=role,
                textHash=text_hash(text),
            )
        )
        pending = None

    for chunk in chunks:
        if not is_detectable(chunk.sectionType):
            flush()
            continue
        if (
            pending
            and pending["sectionType"] == chunk.sectionType
            and pending["importance"] == chunk.importance
            and (pending.get("sectionTitle") or "") == (chunk.sectionTitle or "")
            and (pending.get("chapterTitle") or "") == (chunk.chapterTitle or "")
            and pending.get("lang") == chunk.lang
            and count_chars(str(pending["text"])) + chunk.charCount <= max_chars
        ):
            pending["text"] = f"{pending['text']}\n{chunk.text}"
            continue
        flush()
        pending = {
            "sectionType": chunk.sectionType,
            "sectionTitle": chunk.sectionTitle,
            "chapterTitle": chunk.chapterTitle,
            "sectionPath": chunk.sectionPath,
            "lang": chunk.lang,
            "text": chunk.text,
            "importance": chunk.importance,
        }
    flush()
    return compacted


class SkipLog:
    """What the scan left out and why, so the user can see that nothing was silently dropped."""

    def __init__(self, target: dict[str, dict[str, Any]] | None) -> None:
        self.entries = target if target is not None else {}

    def add(self, kind: str, text: str) -> None:
        chars = count_chars(text)
        if not chars:
            return
        entry = self.entries.setdefault(kind, {"kind": kind, "paragraphs": 0, "chars": 0, "sample": ""})
        entry["paragraphs"] += 1
        entry["chars"] += chars
        if not entry["sample"]:
            entry["sample"] = re.sub(r"\s+", " ", text).strip()[:60]


SKIP_KIND_FOR_TYPE = {"references": "references", "keywords": "keywords", "other": "backmatter"}


def section_filter_label(path: list[str], title: str | None) -> str:
    return " › ".join(path) if path else str(title or "")


def build_chunks(
    text: str,
    max_chars: int = MAX_CHARS_PER_CHUNK,
    *,
    include_appendix: bool = False,
    only_sections: list[str] | None = None,
    exclude_sections: list[str] | None = None,
    skipped: dict[str, dict[str, Any]] | None = None,
) -> list[Chunk]:
    paragraphs = normalize_paragraphs(text)
    structure = analyze_structure(paragraphs)
    log = SkipLog(skipped)
    only = [re.compile(pattern, re.I) for pattern in only_sections or []]
    exclude = [re.compile(pattern, re.I) for pattern in exclude_sections or []]
    chunks: list[Chunk] = []
    current_title = ""
    path: list[str] = []
    chapter: str | None = None
    chapter_is_conclusion = False
    back_kind: str | None = None
    current_type: SectionType = "body"
    expect_keyword_payload = False
    before_main = True
    in_toc = False
    chapter_no: int | None = None  # number of the current chapter when its heading carries one

    def set_heading(title: str, level: int) -> None:
        nonlocal path, chapter, current_title
        level = max(1, level)
        path = [*path[: level - 1], title[:120]]
        if level == 1:
            chapter = title[:120]
        current_title = title[:120]

    last_references = max((i for i, text in enumerate(paragraphs) if is_references_heading(text)), default=-1)
    for index, paragraph in enumerate(paragraphs):
        # Headings marked by the reader (Word heading styles, Markdown "#", LaTeX \section)
        marked = parse_heading(paragraph)
        mark_level: int | None = None
        forced_heading = marked is not None
        if marked:
            mark_level, paragraph = marked
            if not paragraph:
                continue
        compact = re.sub(r"\s+", "", paragraph)

        if re.fullmatch(r"目录|目次|TableofContents|Contents", compact, re.I):
            in_toc = True
            expect_keyword_payload = False
            current_type = "other"
            continue

        # Journal front matter and thesis metadata lines (基金项目：…, 【关键词】…, Received: …)
        if METADATA_LINE_RE.match(paragraph) and not forced_heading:
            log.add("metadata", paragraph)
            continue
        if KEYWORDS_LINE_RE.match(paragraph) and not re.fullmatch(r"关键词|关键字|Keywords?|KeyWords?", compact, re.I):
            log.add("keywords", paragraph)
            expect_keyword_payload = False
            if current_type == "abstract":
                # The keyword line closes the abstract: what follows without a heading is body text, not abstract.
                current_type = "body"
                path, chapter, current_title = [], None, ""
            continue

        # Back matter: appendix, declarations, achievements, acknowledgements, symbol and figure lists
        kind = back_matter_kind(paragraph) if (forced_heading or heading_shaped(paragraph, 40)) else None
        if kind and not (in_toc and is_toc_entry(paragraph)):
            in_toc = False
            before_main = False
            expect_keyword_payload = False
            if kind == "appendix" and include_appendix:
                back_kind = None
                set_heading(paragraph, 1)
                current_type = "body"
                chapter_is_conclusion = False
            else:
                back_kind = kind
                set_heading(paragraph, 1)
                current_type = "other"
            continue

        level = numbered_heading_level(paragraph, structure)
        inferred = infer_section_type(paragraph)
        number = heading_number(paragraph) if not forced_heading else None
        if number and level is not None and not (in_toc and is_toc_entry(paragraph)):
            # Unmarked "N Title" / "N.M Title" lines must continue the numbering; otherwise they are data or list items.
            first = number[0]
            if chapter_no is None:
                in_order = first <= 3 or len(number) > 1
            elif len(number) == 1:
                in_order = chapter_no <= first <= chapter_no + 3
            else:
                in_order = chapter_no <= first <= chapter_no + 3
            plain_number = not re.match(r"^(?:第|Chapter\b)", tighten_heading(paragraph), re.I)
            if in_order and plain_number and current_type == "references" and index > last_references:
                # Inside the last reference list a numbered line is an entry or a list item unless it looks exactly like
                # the next chapter. A thesis with a list per chapter has more lists ahead and is not restricted.
                in_order = chapter_no is not None and first == chapter_no + 1 and not REFERENCE_ITEM_RE.search(paragraph)
            front = chapter is None or bool(re.fullmatch(r"摘要|中文摘要|英文摘要|Abstract", re.sub(r"\s+", "", chapter), re.I))
            if not in_order:
                level = None
                if inferred == "chapter_title":
                    inferred = "body"
            elif len(number) > 1 and first != chapter_no and (front or chapter_no is not None):
                # "2.1 …" arrives but the chapter-2 heading was never seen (lost in a PDF, typed as a picture, …)
                placeholder = f"第 {first} 章（未识别到章标题）" if detect_lang(paragraph) == "zh" else f"Section {first} (heading not detected)"
                set_heading(placeholder, 1)
                chapter_is_conclusion = False
                back_kind = None
                chapter_no = first
            else:
                chapter_no = first
        if inferred in ("body", "chapter_title") and level is not None:
            inferred = "chapter_title"
        elif inferred == "chapter_title" and level is None:
            level = 1
        if forced_heading and inferred == "body" and count_chars(paragraph) <= 80 and not SENTENCE_END_RE.search(paragraph[:-1]):
            inferred = "chapter_title"

        if inferred == "chapter_title":
            if in_toc and is_toc_entry(paragraph):
                continue
            if level is None:
                if mark_level:
                    level = mark_level - structure.markChapterLevel + 1
                else:
                    level = 2 if chapter else 1
            if back_kind and level > 1:
                set_heading(paragraph, level)  # a sub-heading inside the appendix stays in the appendix
                continue
            in_toc = False
            before_main = False
            back_kind = None
            set_heading(paragraph, level)
            if level <= 1 and not number:
                chapter_no = None  # an unnumbered or marked chapter: the next numbered heading starts a new count
            if level <= 1:
                chapter_is_conclusion = bool(re.search(r"结论|总结|展望|Conclusion", paragraph, re.I))
            current_type = "conclusion" if chapter_is_conclusion or re.search(r"结论|总结|展望|Conclusion", paragraph, re.I) else "body"
            expect_keyword_payload = False
            continue

        # 【摘要】本文…, Abstract—This paper …: label and text in one paragraph
        inline_abstract = INLINE_ABSTRACT_RE.match(paragraph)
        if inline_abstract and count_chars(paragraph[inline_abstract.end():]) >= 20:
            paragraph = paragraph[inline_abstract.end():].strip()
            lang = detect_lang(paragraph)
            set_heading("摘要" if lang == "zh" else "Abstract", 1)
            back_kind = None
            current_type = "abstract"
            chapter_is_conclusion = False
            in_toc = False
            before_main = False
            inferred = "abstract"

        section_type = "keywords" if inferred == "body" and expect_keyword_payload else inferred if inferred != "body" else current_type
        standalone = is_standalone_heading(paragraph, inferred)
        if standalone and inferred in ("abstract", "keywords", "conclusion", "references", "other"):
            expect_keyword_payload = inferred == "keywords"
            if inferred != "keywords":
                set_heading(paragraph, 1)
                chapter_is_conclusion = inferred == "conclusion"
                back_kind = "backmatter" if inferred == "other" else None
            current_type = "body" if inferred == "keywords" else inferred
            if inferred in ("abstract", "conclusion", "references", "other"):
                in_toc = False
            if inferred in ("abstract", "conclusion"):
                before_main = False
            continue
        if inferred != "keywords" or not standalone:
            expect_keyword_payload = False

        if in_toc and (is_toc_entry(paragraph) or count_chars(paragraph) < 80):
            log.add("toc", paragraph)
            continue
        if in_toc and current_type == "other":
            in_toc = False  # long prose with no heading in between: the table of contents is over
            current_type = "body"
        if not is_detectable(section_type):
            log.add(back_kind if section_type == "other" and back_kind else SKIP_KIND_FOR_TYPE.get(section_type, "other"), paragraph)
            continue
        if before_main and is_cover_or_metadata(paragraph):
            log.add("cover", paragraph)
            continue

        stripped = strip_section_label(paragraph, section_type)
        if looks_like_table_rows(stripped):
            log.add("table", stripped)
            continue
        if is_non_content_text(stripped, section_type):
            log.add("caption" if looks_like_caption(stripped) else "keywords" if KEYWORDS_LINE_RE.match(stripped) else "short", stripped)
            continue
        before_main = False

        label = section_filter_label(path, current_title)
        if (only and not any(pattern.search(label) for pattern in only)) or any(pattern.search(label) for pattern in exclude):
            log.add("filtered", stripped)
            continue

        for piece in split_paragraph(stripped, max_chars=max_chars):
            char_count = count_chars(piece)
            if char_count < REPORT_FRAGMENT_MIN_CHARS:
                log.add("short", piece)
                continue
            chunks.append(
                Chunk(
                    chunkId=f"chunk-{len(chunks) + 1:04d}",
                    sectionType=section_type,
                    sectionTitle=current_title or None,
                    text=piece,
                    charCount=char_count,
                    importance=importance_for(section_type),
                    traceFeatures=TraceFeatures([], [], [], 0, 0.0, 0, None, None, False, 0, [], [], 0),
                    chapterTitle=chapter,
                    sectionPath=list(path),
                    lang=detect_lang(piece),
                )
            )

    return compact_chunks(chunks, max_chars=max_chars)


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def w_tag(name: str) -> str:
    return f"{{{W_NS}}}{name}"


def owning_paragraph(element: Any) -> Any:
    parent = element.getparent()
    while parent is not None and parent.tag != w_tag("p"):
        parent = parent.getparent()
    return parent


def paragraph_units(paragraph_element: Any) -> list[tuple[str, Any, int]]:
    """Visible characters of one paragraph as (char, element, offset).

    Shared by the scanner and the rewriter so both see exactly the same text. Unlike
    python-docx's ``Paragraph.text`` this also covers runs inside tracked insertions,
    smart tags, simple fields and inline content controls, and it never mixes in text
    from a text box anchored inside the paragraph.
    """
    units: list[tuple[str, Any, int]] = []
    for element in paragraph_element.iter(w_tag("t"), w_tag("tab"), w_tag("br"), w_tag("cr"), w_tag("noBreakHyphen")):
        if owning_paragraph(element) is not paragraph_element:
            continue
        if element.tag == w_tag("t"):
            for offset, char in enumerate(element.text or ""):
                units.append((char, element, offset))
        elif element.getparent() is not None and element.getparent().tag == w_tag("r"):
            # w:tab can also be a tab-stop definition under w:pPr/w:tabs; only run content counts.
            char = {"tab": "\t", "br": "\n", "cr": "\n", "noBreakHyphen": "-"}[element.tag.rsplit("}", 1)[1]]
            units.append((char, element, -1))
    return units


def paragraph_element_text(paragraph_element: Any) -> str:
    return "".join(char for char, _element, _offset in paragraph_units(paragraph_element))


def iter_body_paragraph_elements(document: Any, include_tables: bool = True) -> Iterable[Any]:
    """Every body paragraph in document order: top level, content controls, tables, text boxes.

    Fallback copies of text boxes (mc:Fallback) are skipped so their text is not seen twice.
    """
    for paragraph_element in document.element.body.iter(w_tag("p")):
        ancestor = paragraph_element.getparent()
        skip = False
        while ancestor is not None:
            if ancestor.tag == MC_FALLBACK or (not include_tables and ancestor.tag == w_tag("tbl")):
                skip = True
                break
            ancestor = ancestor.getparent()
        if not skip:
            yield paragraph_element


def heading_style_ids(document: Any) -> dict[str, int]:
    """Style ids of Word heading styles ("Heading 1", "标题 1", localized ids such as "1") with their level."""
    ids: dict[str, int] = {}
    try:
        for style in document.styles:
            name = str(getattr(style, "name", "") or "")
            found = re.match(r"^(?:heading|标题)\s*([1-9])$", name, re.I)
            if found:
                ids[str(style.style_id)] = int(found.group(1))
    except Exception:  # pragma: no cover - defensive against odd style parts
        pass
    return ids


def heading_paragraph_level(paragraph_element: Any, heading_styles: dict[str, int]) -> int | None:
    """Outline level (1-9) of a Word heading paragraph, or None for body text."""
    ppr = paragraph_element.find(w_tag("pPr"))
    if ppr is None:
        return None
    outline = ppr.find(w_tag("outlineLvl"))
    if outline is not None and str(outline.get(w_tag("val"))) in {str(level) for level in range(9)}:
        return int(str(outline.get(w_tag("val")))) + 1
    style = ppr.find(w_tag("pStyle"))
    if style is not None and style.get(w_tag("val")) in heading_styles:
        return heading_styles[str(style.get(w_tag("val")))]
    return None


def is_heading_paragraph(paragraph_element: Any, heading_styles: dict[str, int]) -> bool:
    return heading_paragraph_level(paragraph_element, heading_styles) is not None


def read_docx_text(path: Path, include_tables: bool = False) -> tuple[str, dict[str, str]]:
    try:
        from docx import Document  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on optional package
        raise RuntimeError("python-docx is required for reading DOCX files: python -m pip install python-docx") from exc

    document = Document(str(path))
    heading_styles = heading_style_ids(document)
    # Keep document order. Tables are structured data rather than prose, so they are skipped
    # by default instead of being appended after the references as before.
    lines: list[str] = []
    for paragraph_element in iter_body_paragraph_elements(document, include_tables=include_tables):
        text = paragraph_element_text(paragraph_element).strip()
        if not text:
            continue
        level = heading_paragraph_level(paragraph_element, heading_styles)
        lines.append(heading_mark(level) + text if level else text)
    props = document.core_properties
    metadata = {
        "title": (props.title or "").strip(),
        "author": (props.author or "").strip(),
        "subject": (props.subject or "").strip(),
    }
    return "\n".join(lines), metadata


def is_probable_document_title(text: str) -> bool:
    normalized = re.sub(r"\s+", " ", text or "").strip()
    compact = re.sub(r"\s+", "", normalized)
    if not (4 <= count_chars(normalized) <= 80):
        return False
    if infer_section_type(normalized) != "body":
        return False
    if is_toc_entry(normalized) or is_non_content_text(normalized):
        return False
    if re.search(r"[。！？!?；;]", normalized):
        return False
    if re.search(
        r"原创性声明|授权声明|使用授权|版权|学位论文|毕业论文|学校代码|分类号|密级|学号|"
        r"作者签名|导师签名|指导教师|学院|专业|研究方向|答辩委员会|论文题目|英文题目",
        compact,
    ):
        return False
    return True


# Not a title: Word's PDF printer name, a file name, or a date from the cover page.
NOT_A_TITLE_RE = re.compile(
    r"^Microsoft Word\s*-|\.(?:docx?|tex|pdf|wps)$|^\d{4}\s*年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?$|^\d{4}[-/.]\d{1,2}(?:[-/.]\d{1,2})?$|"
    r"^(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}$",
    re.I,
)


def summarize_title(
    path: Path, text: str, explicit_title: str | None = None, metadata_title: str | None = None, running_title: str | None = None
) -> str:
    if explicit_title and explicit_title.strip():
        return explicit_title.strip()[:120]
    # A Markdown thesis that starts with "# 摘 要" has no title heading: that is a section, not the title.
    meta = (metadata_title or "").strip()
    if meta and not NOT_A_TITLE_RE.search(meta) and infer_section_type(meta) == "body" and not back_matter_kind(meta):
        return meta[:120]
    if path.suffix.lower() == ".pdf":
        # A PDF cover page is laid out in pieces (dates, codes, half titles): use the running header, else the file name.
        running = (running_title or "").strip()
        if running and is_probable_document_title(running):
            return running[:120]
        return path.stem or "untitled"
    for line in normalize_paragraphs(text):
        if parse_heading(line):
            break  # first styled heading: the body has started
        inferred = infer_section_type(line)
        if inferred in ("abstract", "chapter_title", "conclusion", "references"):
            break
        if is_probable_document_title(line) and not NOT_A_TITLE_RE.search(line.strip()):
            return line[:120]
    return path.stem or "untitled"


SUPPORTED_SUFFIXES = {".docx", ".pdf", *TEXT_SUFFIXES}


def read_source_text(path: Path, include_tables: bool = False) -> tuple[str, dict[str, str]]:
    """Read .docx, .md/.markdown, .tex or .txt into one-paragraph-per-line text."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx_text(path, include_tables=include_tables)
    if suffix in TEXT_SUFFIXES:
        return read_text_source(path)
    if suffix == ".pdf":
        from pdf_source import read_pdf_text

        return read_pdf_text(path)
    raise ValueError(f"unsupported file type {suffix or '(none)'}; use .docx, .doc, .wps, .rtf, .odt, .md, .tex, .txt or .pdf")


SKIPPED_LABELS = {
    "toc": "目录",
    "cover": "封面与题名信息",
    "metadata": "基金、作者、分类号等信息",
    "keywords": "关键词",
    "references": "参考文献",
    "appendix": "附录",
    "declaration": "原创性声明与授权书",
    "achievements": "在学期间成果与简历",
    "acknowledgements": "致谢",
    "symbols": "符号与缩略语表",
    "lists": "图表目录",
    "backmatter": "其他非正文内容",
    "caption": "图表标题",
    "table": "表格内容",
    "short": "过短的行（标题、列表项等）",
    "filtered": "按 --only-section / --exclude-section 排除",
    "other": "其他非正文内容",
}


def carry_over(chunks: list[dict[str, Any]], previous: dict[str, Any], previous_results: Any | None) -> dict[str, Any]:
    """Re-check: unchanged chunks (same text hash) keep their earlier judgment; only edited text needs judging."""
    old_chunks = previous.get("chunks", [])
    old_by_hash: dict[str, dict[str, Any]] = {}
    for old in old_chunks:
        old_by_hash.setdefault(str(old.get("textHash") or text_hash(str(old.get("text") or ""))), old)
    old_results = {result.chunkId: result for result in normalize_results(previous_results)} if previous_results is not None else {}
    sentence_owner: dict[str, str] = {}
    for old in old_chunks:
        for sentence in split_sentences(str(old.get("text") or "")):
            sentence_owner.setdefault(comparable_text(sentence), str(old.get("chunkId") or ""))

    carried: list[dict[str, Any]] = []
    changed: list[str] = []
    for chunk in chunks:
        old = old_by_hash.get(chunk["textHash"])
        result = old_results.get(str(old.get("chunkId"))) if old else None
        if result is not None:
            chunk["carried"] = True
            carried.append({**asdict(result), "chunkId": chunk["chunkId"], "carried": True})
            continue
        chunk["carried"] = False
        changed.append(chunk["chunkId"])
        # mostly the same sentences as before: the earlier value is a hint for the assistant, not a result
        sentences = [comparable_text(sentence) for sentence in split_sentences(str(chunk.get("text") or ""))]
        owners = [sentence_owner[s] for s in sentences if s in sentence_owner]
        if sentences and len(owners) / len(sentences) >= 0.8:
            best = max(set(owners), key=owners.count)
            if best in old_results:
                chunk["previousValue"] = old_results[best].aigcValue
    return {"carriedResults": carried, "changedChunkIds": changed}


RESIDUE_KINDS: dict[str, str] = {
    "chat_reply": "对话回复语",
    "tool_marker": "AI 工具引用标记",
    "placeholder": "未填写的占位符",
    "markdown_marker": "Markdown 符号",
}
RESIDUE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "chat_reply",
        re.compile(
            r"以下是(?:为您|为你|我)?(?:修改|润色|改写|扩写|翻译|优化|整理)(?:后|过)的|希望(?:这|以上)[^。！？\n]{0,12}对(?:您|你)有(?:所)?帮助"
            r"|作为(?:一个|一名)?(?:AI|人工智能)(?:语言模型|助手)[，,]\s*我"
            r"|\bHere(?:'s| is) (?:a|the|your) (?:revised|rewritten|polished|improved|updated|edited) (?:version|paragraph|text|draft)\b"
            r"|\bAs an AI (?:language model|assistant)\b|\bI hope this helps\b|\bCertainly! Here(?:'s| is)\b",
            re.I,
        ),
    ),
    (
        "tool_marker",
        re.compile(r":?contentReference\[oaicite:\d+\](?:\{index=\d+\})?|oaicite|contentReference\[|\bturn\d+(?:search|view|news|file|fetch|image)\d+\b|【\d+(?::\d+)?†[^】]*】|utm_source=chatgpt\.com", re.I),
    ),
    (
        "placeholder",
        re.compile(
            r"[\[【［](?:此处|在此|这里)(?:需要?|应)?(?:插入|补充|填写|添加|引用)[^\]】］\n]{0,30}[\]】］]"
            r"|[（(](?:此处|在此|这里)(?:需要?|应)?(?:插入|补充|填写|添加|引用)[^)）\n]{0,30}[)）]|[\[【（(]待补充[\]】）)]"
            r"|\[(?:insert|add) [^\]\n]{1,40}\]|\[citation needed\]",
            re.I,
        ),
    ),
]
MARKDOWN_BOLD_RE = re.compile(r"\*\*[^*\n]{1,40}\*\*")
MARKDOWN_HEADING_RE = re.compile(r"^#{1,4}\s+\S")
RESIDUE_MAX = 60


def _inside_quote(text: str, start: int, end: int) -> bool:
    return any(match.start() <= start and end <= match.end() for match in QUOTED_SPAN_RE.finditer(text))


def _residue_excerpt(text: str, start: int, end: int, width: int = 36) -> str:
    left = max(0, start - width)
    right = min(len(text), end + width)
    return ("…" if left else "") + text[left:right] + ("…" if right < len(text) else "")


def find_generation_residue(paragraphs: list[str], source_format: str = "") -> list[dict[str, Any]]:
    """Text left behind by a chat assistant: reply phrases, tool citation markers, placeholders, Markdown.

    These must be removed before submission whatever the AI rate is; they never change the rate.
    Matches inside quotation marks are skipped (a paper about LLMs may quote such a reply).
    Markdown markers count only in Word and PDF sources, where they cannot be formatting.
    """
    found: list[dict[str, Any]] = []
    markdown = source_format in ("docx", "pdf")
    for index, raw in enumerate(paragraphs):
        marked = parse_heading(raw)
        text = marked[1] if marked else raw
        if not text:
            continue
        hits: list[tuple[str, int, int]] = []
        for kind, pattern in RESIDUE_PATTERNS:
            for match in pattern.finditer(text):
                if not _inside_quote(text, match.start(), match.end()):
                    hits.append((kind, match.start(), match.end()))
        if markdown:
            bold = [match for match in MARKDOWN_BOLD_RE.finditer(text) if not _inside_quote(text, match.start(), match.end())]
            if len(bold) >= 2:
                hits.append(("markdown_marker", bold[0].start(), bold[0].end()))
            elif MARKDOWN_HEADING_RE.match(text):
                hits.append(("markdown_marker", 0, min(len(text), text.find(" ") + 1 or len(text))))
        seen_kinds: set[str] = set()
        for kind, start, end in sorted(hits, key=lambda hit: hit[1]):
            if kind in seen_kinds:
                continue  # one entry per kind and paragraph is enough to find it
            seen_kinds.add(kind)
            found.append(
                {
                    "kind": kind,
                    "label": RESIDUE_KINDS[kind],
                    "match": text[start:end],
                    "text": _residue_excerpt(text, start, end),
                    "paragraphIndex": index,
                }
            )
            if len(found) >= RESIDUE_MAX:
                return found
    return found


def structure_warnings(
    chunks: list[dict[str, Any]], extraction: dict[str, Any] | None = None, unclosed: list[str] | None = None, converted: dict[str, Any] | None = None
) -> list[dict[str, str]]:
    """Signs that headings were not recognised, so chapter figures in the report may be wrong."""
    warnings: list[dict[str, str]] = []
    if not chunks:
        warnings.append({"code": "no_body_text", "message": "没有读到可检测的正文（文件为空、正文在图片或文本框里，或全部被当作封面/目录/参考文献跳过）。请看 skipped 列表。/ No body text was found; see the skipped list."})
    total = sum(int(chunk.get("charCount") or 0) for chunk in chunks) or 1
    titles = [str(chunk.get("chapterTitle") or "") for chunk in chunks]
    front = re.compile(r"^(?:摘\s*要|中文摘要|英文摘要|Abstract)$", re.I)
    chapters = [title for title in titles if title and not front.match(title.strip())]
    if len(chunks) >= 20 and not chapters:
        warnings.append({"code": "no_headings", "message": "没有识别到章节标题，章节分布不可用。Word 原稿请给标题套用“标题 1/标题 2”样式，PDF 请尽量改用 DOCX/LaTeX 原文件。/ No chapter headings were recognised."})
    if any("未识别到章标题" in title or "heading not detected" in title for title in titles):
        warnings.append({"code": "chapters_inferred", "message": "有的章标题没有识别到，已按小节编号补出“第 N 章（未识别到章标题）”。/ Some chapter headings were inferred from section numbers."})
    abstract_chars = sum(int(chunk.get("charCount") or 0) for chunk in chunks if chunk.get("sectionType") == "abstract")
    if abstract_chars > max(3000, 0.15 * total):
        warnings.append({"code": "abstract_too_long", "message": f"摘要部分有 {abstract_chars} 字，可能把正文也算进了摘要（摘要后的标题没有识别到）。/ The abstract looks too long: headings after it were probably missed."})
    if len(chunks) >= 40 and titles:
        top, count = max(((title, titles.count(title)) for title in set(titles)), key=lambda item: item[1])
        if count >= 0.8 * len(chunks):
            warnings.append({"code": "single_chapter", "message": f"{count}/{len(chunks)} 段都归在“{top or '（无标题）'}”下，章节可能没有识别全。/ Most chunks fall under one heading: chapters were probably missed."})
    if unclosed:
        warnings.append({"code": "latex_unclosed_environment", "message": f"LaTeX 环境 {'、'.join(unclosed)} 没有找到对应的 \\end，其后的文字可能没有读全，请核对字数。/ No \\end found for: {', '.join(unclosed)}; text after it may be missing."})
    removed = int((extraction or {}).get("lineNumbersRemoved") or 0)
    if removed:
        warnings.append({"code": "line_numbers_removed", "message": f"PDF 每行带行号，已去掉 {removed} 个行号。/ Removed {removed} margin line numbers from the PDF."})
    if (converted or {}).get("lossy"):
        warnings.append({"code": "converted_without_styles", "message": "原稿是用 macOS 自带的 textutil 转成 .docx 的，标题样式和表格没有保留：章节分布可能不准，表格里的字也算进了正文。请用 Word、WPS 或 Pages 另存为 .docx 后重测。/ Converted with textutil, which drops heading styles and tables; save the paper as .docx in Word, WPS or Pages for reliable chapter figures."})
    return warnings


def scan_docx(
    path: Path,
    title: str | None = None,
    author: str | None = None,
    max_chars: int = MAX_CHARS_PER_CHUNK,
    include_tables: bool = False,
    *,
    include_appendix: bool = False,
    only_sections: list[str] | None = None,
    exclude_sections: list[str] | None = None,
    previous: dict[str, Any] | None = None,
    previous_results: Any | None = None,
    convert_dir: Path | None = None,
    own_writing: list[Path] | None = None,
) -> dict[str, Any]:
    """Scan a DOCX, Markdown, LaTeX, TXT or PDF file (the name is kept for backwards compatibility).

    .doc, .wps, .rtf and .odt are converted to `<name>.converted.docx` in ``convert_dir`` (default: next to the
    source) and that copy is scanned: it becomes ``sourcePath``, and ``convertedFrom`` names the original.
    ``own_writing``: files or folders the same author wrote earlier; adds ``ownWriting`` (see own_writing.py).
    """
    original = path
    converted: dict[str, Any] | None = None
    if is_legacy(path):
        result = convert_to_docx(path, convert_dir or path.resolve().parent)
        path = Path(result["path"])
        converted = {"path": result["original"], "converter": result["converter"], "lossy": result["lossy"]}
    text, metadata = read_source_text(path, include_tables=include_tables)
    skipped: dict[str, dict[str, Any]] = {}
    chunks = build_chunks(
        text,
        max_chars=max_chars,
        include_appendix=include_appendix,
        only_sections=only_sections,
        exclude_sections=exclude_sections,
        skipped=skipped,
    )
    chunk_dicts = [chunk_to_dict(chunk) for chunk in chunks]
    extra: dict[str, Any] = {}
    if metadata.get("includedFiles"):
        extra["includedFiles"] = list(metadata["includedFiles"])
    if metadata.get("missingIncludes"):
        extra["missingIncludes"] = list(metadata["missingIncludes"])
    if metadata.get("extraction"):
        extra["extraction"] = metadata["extraction"]
    if converted:
        extra["convertedFrom"] = converted
    recheck: dict[str, Any] | None = None
    if previous is not None:
        recheck = carry_over(chunk_dicts, previous, previous_results)
    data = {
        **extra,
        "schemaVersion": 2,
        "tool": "AI-check",
        "sourcePath": str(path.resolve()),
        "sourceFormat": path.suffix.lower().lstrip("."),
        "documentTitle": summarize_title(
            original, text, explicit_title=title, metadata_title=metadata.get("title"), running_title=(metadata.get("extraction") or {}).get("runningTitle")
        ),
        "author": author or metadata.get("author") or "unknown",
        "createdAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "totalChars": sum(chunk.charCount for chunk in chunks),
        "chunking": {"maxCharsPerChunk": max_chars, "minReportChars": REPORT_FRAGMENT_MIN_CHARS},
        "chunks": chunk_dicts,
        "skipped": [
            {**entry, "label": SKIPPED_LABELS.get(entry["kind"], entry["kind"])}
            for entry in sorted(skipped.values(), key=lambda item: -item["chars"])
        ],
        "internalRepetition": find_internal_repetition(chunk_dicts),
        "generationResidue": find_generation_residue(normalize_paragraphs(text), path.suffix.lower().lstrip(".")),
        "structureWarnings": structure_warnings(chunk_dicts, metadata.get("extraction"), metadata.get("unclosedEnvironments"), converted),
    }
    if own_writing:
        from own_writing import add_comparison, judge_again

        add_comparison(data, own_writing, include_tables=include_tables)
        if recheck is not None:
            judge_again(chunk_dicts, recheck, previous or {})
    if recheck is not None:
        data["recheck"] = {
            "carriedChunks": len(recheck["carriedResults"]),
            "changedChunkIds": recheck["changedChunkIds"],
            "carriedResults": recheck["carriedResults"],
        }
    return data


REPETITION_MIN_CHARS = 24
REPETITION_SHINGLE = 6
REPETITION_THRESHOLD = 0.8
REPETITION_MAX_PAIRS = 40


def _repetition_key(sentence: str) -> str:
    return re.sub(r"[\W_]+", "", sentence.lower())


def find_internal_repetition(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Near-identical sentences that appear twice in the same document.

    Typical causes: the abstract copied into the conclusion, chapter summaries repeating the
    introduction, or the same LLM-drafted claim pasted into several sections. This is an
    in-document check only; it is not a plagiarism/similarity check against other sources.
    Similarity is shingle containment between sentences of comparable length (ratio >= 0.5).
    """
    sentences: list[tuple[dict[str, Any], str, set[str]]] = []
    for chunk in chunks:
        for sentence in split_sentences(str(chunk.get("text") or "")):
            key = _repetition_key(sentence)
            if len(key) < REPETITION_MIN_CHARS:
                continue
            shingles = {key[i : i + REPETITION_SHINGLE] for i in range(len(key) - REPETITION_SHINGLE + 1)}
            sentences.append((chunk, sentence, shingles))

    index: dict[str, list[int]] = {}
    for position, (_chunk, _sentence, shingles) in enumerate(sentences):
        for shingle in shingles:
            index.setdefault(shingle, []).append(position)

    shared: dict[tuple[int, int], int] = {}
    for positions in index.values():
        if len(positions) < 2 or len(positions) > 40:  # very common shingles carry no signal
            continue
        for i, left in enumerate(positions):
            for right in positions[i + 1 :]:
                shared[(left, right)] = shared.get((left, right), 0) + 1

    pairs: list[dict[str, Any]] = []
    used: set[int] = set()
    for (left, right), count in sorted(shared.items(), key=lambda item: -item[1]):
        a_chunk, a_text, a_sh = sentences[left]
        b_chunk, b_text, b_sh = sentences[right]
        similarity = len(a_sh & b_sh) / max(1, min(len(a_sh), len(b_sh)))
        length_ratio = min(len(a_sh), len(b_sh)) / max(1, max(len(a_sh), len(b_sh)))
        if similarity < REPETITION_THRESHOLD or length_ratio < 0.5 or right in used:
            continue
        used.add(right)
        pairs.append(
            {
                "similarity": round(similarity, 3),
                "chars": min(count_chars(a_text), count_chars(b_text)),
                "first": {"chunkId": a_chunk.get("chunkId"), "sectionTitle": a_chunk.get("sectionTitle"), "text": a_text},
                "second": {"chunkId": b_chunk.get("chunkId"), "sectionTitle": b_chunk.get("sectionTitle"), "text": b_text},
            }
        )
    pairs.sort(key=lambda pair: (str(pair["first"]["chunkId"]), str(pair["second"]["chunkId"])))
    return pairs[:REPETITION_MAX_PAIRS]


SECTION_LABELS = {"abstract": "摘要", "conclusion": "结论", "body": "正文"}


def section_label(chunk: dict[str, Any]) -> str:
    title = str(chunk.get("sectionTitle") or "").strip()
    return title or SECTION_LABELS.get(str(chunk.get("sectionType") or ""), "正文")


def chapter_label(chunk: dict[str, Any]) -> str:
    return str(chunk.get("chapterTitle") or "").strip() or section_label(chunk)


def _section_totals(scan: dict[str, Any], rows: list[dict[str, Any]], judged: set[str] | None = None) -> dict[str, dict[str, Any]]:
    """Per chapter (and per subsection inside it): characters, flagged characters, weighted value."""
    chapters: dict[str, dict[str, Any]] = {}

    def blank(label: str, order: int) -> dict[str, Any]:
        return {"section": label, "order": order, "chars": 0, "suspiciousChars": 0, "weighted": 0.0, "fragments": 0}

    for order, chunk in enumerate(scan.get("chunks", [])):
        if judged is not None and str(chunk.get("chunkId") or "") not in judged:
            continue
        chars = int(chunk.get("charCount") or count_chars(str(chunk.get("text") or "")))
        entry = chapters.setdefault(chapter_label(chunk), {**blank(chapter_label(chunk), order), "subs": {}})
        entry["chars"] += chars
        sub = entry["subs"].setdefault(section_label(chunk), blank(section_label(chunk), order))
        sub["chars"] += chars
    for row in rows:
        entry = chapters.get(chapter_label(row["chunk"]))
        if entry is None:
            continue
        chars = count_chars(row["text"])
        for target in (entry, entry["subs"].get(section_label(row["chunk"]))):
            if target is None:
                continue
            target["suspiciousChars"] += chars
            target["weighted"] += chars * row["result"].aigcValue
            target["fragments"] += 1
    return chapters


def _rate_entry(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "section": entry["section"],
        "chars": entry["chars"],
        "suspiciousChars": entry["suspiciousChars"],
        "aiRate": round(entry["weighted"] / max(1, entry["chars"]), 4),
        "fragments": entry["fragments"],
    }


def section_breakdown(scan: dict[str, Any], rows: list[dict[str, Any]], limit: int = 12, judged: set[str] | None = None) -> list[dict[str, Any]]:
    """Per-chapter character totals and weighted AI rate, ordered by contribution to the overall rate.

    Each row lists up to three subsections that contribute most (``subsections``).
    """
    chapters = _section_totals(scan, rows, judged)
    ranked = sorted((entry for entry in chapters.values() if entry["fragments"]), key=lambda entry: (-entry["weighted"], entry["order"]))
    out = []
    for entry in ranked[:limit]:
        item = _rate_entry(entry)
        subs = [sub for label, sub in entry["subs"].items() if sub["fragments"] and label != entry["section"]]
        item["subsections"] = [_rate_entry(sub) for sub in sorted(subs, key=lambda sub: (-sub["weighted"], sub["order"]))[:3]]
        out.append(item)
    return out


def chapter_rates(scan: dict[str, Any], rows: list[dict[str, Any]], judged: set[str] | None = None) -> dict[str, dict[str, Any]]:
    """Every chapter's rate, in document order (kept in the summary for a later re-check)."""
    chapters = _section_totals(scan, rows, judged)
    return {label: {"chars": entry["chars"], "aiRate": _rate_entry(entry)["aiRate"]} for label, entry in sorted(chapters.items(), key=lambda kv: kv[1]["order"])}


def delta_summary(previous: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
    """Compare two runs of this self-check on two versions of the same paper (not a platform result)."""
    flagged = lambda values: {item["textHash"] for item in values if float(item.get("aigcValue") or 0) >= REPORT_MIN_VALUE}  # noqa: E731
    before_values = previous.get("chunkValues") or []
    after_values = summary.get("chunkValues") or []
    before_hashes = {item["textHash"] for item in before_values}
    before_flagged, after_flagged = flagged(before_values), flagged(after_values)
    before_chapters = previous.get("chapterRates") or {}
    after_chapters = summary.get("chapterRates") or {}
    labels = list(after_chapters) + [label for label in before_chapters if label not in after_chapters]
    note = L("两次自查之间的对比，只说明本工具判断的变化；不是任何检测平台的结果。",
             "This compares two runs of this self-check and only shows how its own judgments changed; it is not the result of any detection platform.")
    judge_before, judge_after = str(previous.get("judge") or ""), str(summary.get("judge") or "")
    judge_changed = bool(judge_before and judge_after and judge_before != judge_after)
    if judge_changed:
        note += L(f"两次判断的模型不同（{judge_before} → {judge_after}），数值变化可能部分来自判断者不同。",
                  f" The two runs were judged by different models ({judge_before} → {judge_after}), which may explain part of the change.")
    return {
        "previousAiRate": previous.get("aiRate"),
        "previousJudge": judge_before,
        "judgeChanged": judge_changed,
        "aiRate": summary.get("aiRate"),
        "previousCreatedAt": previous.get("createdAt"),
        "chapters": [
            {"chapter": label, "before": (before_chapters.get(label) or {}).get("aiRate"), "after": (after_chapters.get(label) or {}).get("aiRate")}
            for label in labels
        ],
        "resolved": len(before_flagged - after_flagged),
        "remaining": len(before_flagged & after_flagged),
        "new": len(after_flagged - before_flagged),
        "carriedChunks": sum(1 for item in after_values if item["textHash"] in before_hashes),
        "rejudgedChunks": sum(1 for item in after_values if item["textHash"] not in before_hashes),
        "note": note,
    }


def signal_stats(scan: dict[str, Any], limit: int = 10) -> list[dict[str, Any]]:
    """How many chunks show each deterministic risk signal, most frequent first."""
    counts: dict[str, list[str]] = {}
    samples: dict[str, str] = {}
    for chunk in scan.get("chunks", []):
        features = chunk.get("traceFeatures") or {}
        examples = features.get("signalExamples") or {}
        for signal in features.get("riskSignals") or []:
            counts.setdefault(str(signal), []).append(str(chunk.get("chunkId") or ""))
            if signal in examples and signal not in samples:
                samples[str(signal)] = str(examples[signal])
    ranked = sorted(counts.items(), key=lambda item: (-len(item[1]), item[0]))
    return [{"signal": signal, "chunks": len(ids), "examples": ids[:3], "sample": samples.get(signal, "")} for signal, ids in ranked[:limit]]


def fragment_hits(chunk: dict[str, Any], text: str, limit: int = 3) -> list[str]:
    """The signal excerpts of a chunk that lie inside one report fragment (both ends of a shortened excerpt)."""
    examples = ((chunk.get("traceFeatures") or {}).get("signalExamples") or {}).values()
    flat = re.sub(r"\s+", " ", text or "")
    hits: list[str] = []
    for excerpt in examples:
        parts = [part for part in str(excerpt).split("…") if part]
        if parts and all(part in flat for part in parts) and excerpt not in hits:
            hits.append(str(excerpt))
        if len(hits) >= limit:
            break
    return hits


def hits_html(row: dict[str, Any]) -> str:
    hits = row.get("hits") or []
    return f'\n    <div class="reason">{html.escape(hits_text(hits))}</div>' if hits else ""


def hits_text(hits: list[str]) -> str:
    if not hits:
        return ""
    return L("命中：" + "".join(f"「{hit}」" for hit in hits), "Matched: " + ", ".join(f"“{hit}”" for hit in hits))


def chunk_to_dict(chunk: Chunk) -> dict[str, Any]:
    data = asdict(chunk)
    data["traceFeatures"] = asdict(chunk.traceFeatures)
    return data


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def normalize_results(payload: Any) -> list[Result]:
    raw_results = payload.get("results", payload) if isinstance(payload, dict) else payload
    if not isinstance(raw_results, list):
        raise ValueError("results JSON must be a list or an object with a results list")

    results: list[Result] = []
    for item in raw_results:
        if not isinstance(item, dict):
            raise ValueError("each result must be an object")
        if item.get("aigcValue") is None or item.get("aigcValue") == "":
            continue  # an unfilled entry of a judging-pack skeleton: the chunk counts as not judged
        try:
            value = float(item.get("aigcValue"))
        except (TypeError, ValueError):
            raise ValueError(f"aigcValue missing or not a number for {item.get('chunkId')}") from None
        if 1 < value <= 100:
            value = value / 100  # assistants sometimes answer 0-100 instead of 0-1
        if not math.isfinite(value) or value < 0 or value > 1:
            raise ValueError(f"aigcValue must be 0..1 for {item.get('chunkId')}")
        sensitivity = str(item.get("sensitivity") or "medium").strip().lower()
        verdict = str(item.get("verdict") or "suspicious").strip().lower()
        if sensitivity not in ("low", "medium", "high"):
            raise ValueError(f"invalid sensitivity for {item.get('chunkId')}")
        if verdict not in ("human", "suspicious", "ai"):
            raise ValueError(f"invalid verdict for {item.get('chunkId')}")
        signals = item.get("signals") or []
        if isinstance(signals, str):
            signals = [part.strip() for part in re.split(r"[,，、\n]+", signals) if part.strip()]
        results.append(
            Result(
                chunkId=str(item.get("chunkId") or "").strip(),
                sensitivity=sensitivity,  # type: ignore[arg-type]
                aigcValue=round(value, 3),
                verdict=verdict,  # type: ignore[arg-type]
                reason=str(item.get("reason") or "").strip(),
                signals=[str(signal).strip() for signal in signals if str(signal).strip()],
            )
        )
    return results


def comparable_text(value: str) -> str:
    return re.sub(r"(?:\s|\u00a0|\u200b|\u200c|\u200d|\u2060|\u2063)+", "", value or "").strip()


def results_files(paths: Iterable[Path]) -> list[Path]:
    """Expand folders into their results files (results-NN.json from `sheet`, *.carried-results.json, \u2026)."""
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(item for item in path.glob("*.json") if "result" in item.name.lower()))
        else:
            files.append(path)
    if not files:
        raise ValueError("no results JSON found")
    return files


def merge_results(paths: Iterable[Path]) -> tuple[list[Result], list[str]]:
    """Results from several files; a later file wins for the same chunkId. Returns (results, duplicate ids)."""
    merged: dict[str, Result] = {}
    duplicates: list[str] = []
    for path in results_files(paths):
        for result in normalize_results(load_json(path)):
            if result.chunkId in merged:
                duplicates.append(result.chunkId)
            merged[result.chunkId] = result
    return list(merged.values()), sorted(set(duplicates))


class IncompleteResults(ValueError):
    """Some chunks have no judgment: the overall rate would be too low, so no report is written."""

    def __init__(self, cover: dict[str, Any]) -> None:
        self.coverage = cover
        missing = cover["missingChunkIds"]
        shown = ", ".join(missing[:20]) + (f" \u2026 (+{len(missing) - 20})" if len(missing) > 20 else "")
        super().__init__(
            f"{len(missing)} of {cover['chunks']} chunks have no result: {shown}. Judge them (every chunk needs an entry, "
            "low values included), or pass --allow-partial to report over the judged text only (the report then says so)."
        )


def coverage(scan: dict[str, Any], results: list[Result]) -> dict[str, Any]:
    judged = {result.chunkId for result in results}
    chunks = scan.get("chunks", [])
    chars = lambda chunk: int(chunk.get("charCount") or count_chars(str(chunk.get("text") or "")))  # noqa: E731
    missing = [str(chunk.get("chunkId") or "") for chunk in chunks if str(chunk.get("chunkId") or "") not in judged]
    total = sum(chars(chunk) for chunk in chunks)
    judged_chars = sum(chars(chunk) for chunk in chunks if str(chunk.get("chunkId") or "") in judged)
    return {
        "chunks": len(chunks),
        "judged": len(chunks) - len(missing),
        "judgedChars": judged_chars,
        "totalChars": total,
        "ratio": round(judged_chars / total, 4) if total else 1.0,
        "complete": not missing,
        "missingChunkIds": missing,
    }


def build_report_fragments(text: str) -> list[str]:
    paragraphs = normalize_paragraphs(text)
    fragments: list[str] = []
    for paragraph in paragraphs:
        if is_non_content_text(paragraph):
            continue
        current = ""
        for sentence in SENTENCE_SPLIT_RE.split(paragraph):
            normalized = sentence.strip()
            if not normalized:
                continue
            next_text = join_sentences(current, normalized)
            if current and count_chars(next_text) > REPORT_FRAGMENT_MAX_CHARS:
                fragments.append(current)
                current = normalized
            else:
                current = next_text
        if current:
            fragments.append(current)

    fallback = [paragraph for paragraph in paragraphs if not is_non_content_text(paragraph)]
    candidates = fragments or fallback
    out: list[str] = []
    for fragment in candidates:
        out.extend(split_long_fragment(fragment))
    return [fragment for fragment in out if count_chars(fragment) >= REPORT_FRAGMENT_MIN_CHARS]


def split_long_fragment(fragment: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", fragment or "").strip()
    if not normalized:
        return []
    if count_chars(normalized) <= REPORT_FRAGMENT_MAX_CHARS:
        return [normalized]

    pieces: list[str] = []
    rest = normalized
    while count_chars(rest) > REPORT_FRAGMENT_MAX_CHARS:
        hard_limit = min(len(rest), REPORT_FRAGMENT_MAX_CHARS)
        window = rest[:hard_limit]
        min_boundary = max(48, hard_limit // 2)
        split_at = -1
        for token in ("。", "！", "？", "；", ";", "，", ",", "、", " "):
            index = window.rfind(token)
            if index >= min_boundary:
                split_at = max(split_at, index + len(token))
        if split_at <= 0:
            split_at = hard_limit
        piece = rest[:split_at].strip()
        if piece:
            pieces.append(piece)
        rest = rest[split_at:].strip()
        if not rest:
            break
    if rest:
        pieces.append(rest)
    return pieces


def report_reason(result: Result) -> str:
    reason = result.reason.strip()
    signals = [signal.strip() for signal in result.signals if signal.strip()]
    if not signals:
        return reason
    return f"{reason} 信号：{'、'.join(signals)}" if reason else f"信号：{'、'.join(signals)}"


def percent(value: float) -> str:
    return f"{round(max(0.0, min(1.0, value)) * 1000) / 10:.1f}%"


def get_report_rows(scan: dict[str, Any], results: list[Result]) -> list[dict[str, Any]]:
    result_by_chunk = {result.chunkId: result for result in results}
    known = {str(chunk.get("chunkId") or "") for chunk in scan.get("chunks", [])}
    unknown = sorted(set(result_by_chunk) - known)
    if unknown:
        print(f"AI-check warning: results reference unknown chunkIds (ignored): {', '.join(unknown[:10])}", file=sys.stderr)
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for chunk in scan.get("chunks", []):
        result = result_by_chunk.get(str(chunk.get("chunkId") or ""))
        if not result or result.aigcValue < REPORT_MIN_VALUE:
            continue
        if chunk.get("sectionType") not in ("abstract", "body", "conclusion"):
            continue
        for text in build_report_fragments(str(chunk.get("text") or "")):
            normalized = comparable_text(text)
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            rows.append({"chunk": chunk, "result": result, "text": text, "hits": fragment_hits(chunk, text)})
    return rows


def calculate_summary(
    scan: dict[str, Any],
    rows: list[dict[str, Any]],
    results: list[Result] | None = None,
    cover: dict[str, Any] | None = None,
) -> dict[str, Any]:
    partial = cover is not None and not cover["complete"]
    judged = {result.chunkId for result in results} if partial and results is not None else None
    total_chars = int(scan.get("totalChars") or 0)
    if total_chars <= 0:
        total_chars = sum(int(chunk.get("charCount") or count_chars(str(chunk.get("text") or ""))) for chunk in scan.get("chunks", []))
    if partial:
        total_chars = int(cover["judgedChars"])  # a partial report is a rate over the judged text only
    total_chars = max(1, total_chars)
    suspicious_chars = sum(count_chars(row["text"]) for row in rows)
    weighted_score = sum(count_chars(row["text"]) * row["result"].aigcValue for row in rows)
    ai_rate = weighted_score / total_chars
    suspicious_ai_rate = suspicious_chars / total_chars
    by_id = {result.chunkId: result for result in results or []}
    summary = {
        "aiRate": round(max(0.0, min(1.0, ai_rate)), 4),
        "suspiciousAiRate": round(max(0.0, min(1.0, suspicious_ai_rate)), 4),
        "humanRate": round(max(0.0, min(1.0, 1 - ai_rate)), 4),
        "suspiciousChars": suspicious_chars,
        "totalChars": total_chars,
        "fragmentCount": len(rows),
        "sectionBreakdown": section_breakdown(scan, rows, judged=judged),
        "topSignals": signal_stats(scan),
        "internalRepetition": list(scan.get("internalRepetition") or []),
        "generationResidue": list(scan.get("generationResidue") or []),
        "skipped": list(scan.get("skipped") or []),
        "structureWarnings": list(scan.get("structureWarnings") or []),
        "chapterRates": chapter_rates(scan, rows, judged=judged),
        "chunkValues": [
            {
                "chunkId": chunk.get("chunkId"),
                "textHash": chunk.get("textHash") or text_hash(str(chunk.get("text") or "")),
                "aigcValue": by_id[str(chunk.get("chunkId"))].aigcValue,
                "chapter": chapter_label(chunk),
            }
            for chunk in scan.get("chunks", [])
            if str(chunk.get("chunkId")) in by_id
        ],
    }
    if cover is not None:
        summary["coverage"] = cover
    return summary


def parse_rate(value: Any, name: str = "target") -> float | None:
    """0.2, 0.20, 20 or "20%" -> 0.2; None stays None."""
    if value is None or value == "":
        return None
    try:
        rate = float(str(value).strip().rstrip("%％"))
    except ValueError:
        raise ValueError(f"--{name} must be a number such as 0.2 or 20") from None
    if 1 < rate <= 100:
        rate /= 100
    if not math.isfinite(rate) or rate < 0 or rate > 1:
        raise ValueError(f"--{name} must be between 0 and 1 (or 0-100 as a percentage)")
    return rate


def target_plan(rows: list[dict[str, Any]], summary: dict[str, Any], target: float | None, chapter_target: float | None = None) -> dict[str, Any]:
    """How far the reference rate is from the user's target, and which chunks to revise first.

    Greedy by contribution (flagged characters x value): each planned chunk is assumed to drop
    below the report threshold after revision. An estimate on this tool's own values only.
    """
    total = max(1, int(summary.get("totalChars") or 0))
    per_chunk: dict[str, dict[str, Any]] = {}
    for order, row in enumerate(rows):
        chunk, value = row["chunk"], row["result"].aigcValue
        chunk_id = str(chunk.get("chunkId") or "")
        entry = per_chunk.setdefault(
            chunk_id,
            {
                "chunkId": chunk_id,
                "chapter": chapter_label(chunk),
                "excerpt": excerpt(str(chunk.get("text") or "")),
                "chars": 0,
                "aigcValue": value,
                "weighted": 0.0,
                "order": order,
            },
        )
        chars = count_chars(row["text"])
        entry["chars"] += chars
        entry["weighted"] += chars * value
    ranked = sorted(per_chunk.values(), key=lambda entry: (-entry["weighted"], entry["order"]))
    rate = sum(entry["weighted"] for entry in ranked) / total
    current = rate
    plan: list[dict[str, Any]] = []
    planned: set[str] = set()

    def take(entry: dict[str, Any], reason: str) -> None:
        nonlocal current
        current -= entry["weighted"] / total
        planned.add(entry["chunkId"])
        plan.append(
            {
                "chunkId": entry["chunkId"],
                "chapter": entry["chapter"],
                "excerpt": entry["excerpt"],
                "chars": entry["chars"],
                "aigcValue": entry["aigcValue"],
                "contribution": round(entry["weighted"] / total, 4),
                "rateAfter": round(max(0.0, current), 4),
                "for": reason,
            }
        )

    if target is not None:
        for entry in ranked:
            if current <= target + 1e-9:
                break
            take(entry, "overall")

    over: list[dict[str, Any]] = []
    if chapter_target is not None:
        for label, item in (summary.get("chapterRates") or {}).items():
            chars = max(1, int(item.get("chars") or 0))
            chapter_rate = float(item.get("aiRate") or 0)
            if chapter_rate <= chapter_target + 1e-9:
                continue
            over.append({"chapter": label, "aiRate": chapter_rate, "chars": int(item.get("chars") or 0), "excessRate": round(chapter_rate - chapter_target, 4)})
            members = [entry for entry in ranked if entry["chapter"] == label]
            left = sum(entry["weighted"] for entry in members if entry["chunkId"] not in planned) / chars
            for entry in members:
                if left <= chapter_target + 1e-9:
                    break
                if entry["chunkId"] in planned:
                    continue
                left -= entry["weighted"] / chars
                take(entry, "chapter")

    overall_met = target is None or rate <= target + 1e-9
    return {
        "target": {
            "overall": target,
            "chapter": chapter_target,
            "aiRate": round(rate, 4),
            "met": overall_met and not over,
            "overallMet": overall_met,
            "excessRate": round(max(0.0, rate - target), 4) if target is not None else 0.0,
            "chaptersOverTarget": over,
            "rateAfterPlan": round(max(0.0, current), 4),
            "note": L("估算：假设清单中的段落改写后不再被标出（AIGC 值 < 0.30）。只针对本工具的参考值，不代表任何检测平台的结果。",
                      "An estimate: it assumes that the listed passages are no longer flagged after revision (AIGC value < 0.30). It is about this tool's reference value only, not the result of any detection platform."),
        },
        "revisionPlan": plan,
    }


HIGH_VALUE = 0.70


def judgment_warnings(scan: dict[str, Any], results: list[Result]) -> list[dict[str, Any]]:
    """Checks on the assistant's own judgments: reasons, evidence and spread. Fix them before showing the report."""
    chunks = {str(chunk.get("chunkId") or ""): chunk for chunk in scan.get("chunks", [])}
    few, strong, mismatch, habits = [], [], [], []
    for result in results:
        features = (chunks.get(result.chunkId) or {}).get("traceFeatures") or {}
        own = (chunks.get(result.chunkId) or {}).get("ownWriting") or {}
        if result.aigcValue >= HIGH_VALUE and own.get("habit") and not own.get("departs") and not own.get("unclear"):
            habits.append(result.chunkId)
        if result.aigcValue >= HIGH_VALUE and (len(result.signals) < 2 or not result.reason):
            few.append(result.chunkId)
        if result.aigcValue >= HIGH_VALUE and len(features.get("mitigatingSignals") or []) >= 3 and not features.get("riskSignals"):
            strong.append(result.chunkId)
        if (result.verdict == "human" and result.aigcValue >= 0.45) or (result.verdict == "ai" and result.aigcValue < 0.45):
            mismatch.append(result.chunkId)
    shown = lambda ids: join(ids[:10]) + (L(f" 等 {len(ids)} 段", f" and others ({len(ids)} in all)") if len(ids) > 10 else "")  # noqa: E731
    warnings: list[dict[str, Any]] = []
    if few:
        warnings.append({"kind": "high_value_few_signals", "chunkIds": few, "message": L(
            f"{shown(few)}：AIGC 值 ≥ 0.70，但理由为空或信号少于两个。补上具体理由和信号，或降低数值。",
            f"{shown(few)}: AIGC value ≥ 0.70 but no reason or fewer than two signals. Add a concrete reason and signals, or lower the value.")})
    if strong:
        warnings.append(
            {"kind": "high_value_strong_evidence", "chunkIds": strong, "message": L(
                f"{shown(strong)}：AIGC 值 ≥ 0.70，但脚本没找到风险信号，却有三种以上具体证据（引用、数据、方法名等）。请复核。",
                f"{shown(strong)}: AIGC value ≥ 0.70, but the script found no risk signal and at least three kinds of concrete evidence (citations, data, method names …). Check again.")}
        )
    if habits:
        warnings.append({"kind": "high_value_only_habits", "chunkIds": habits, "message": L(
            f"{shown(habits)}：AIGC 值 ≥ 0.70，但脚本找到的信号都是作者以往就常用的写法。请看有没有别的依据，没有就降低数值。",
            f"{shown(habits)}: AIGC value ≥ 0.70, but every signal the script found is a habit of the author. Look for other evidence, or lower the value.")})
    if len(results) >= 10:
        values = [result.aigcValue for result in results]
        common = max(set(values), key=values.count)
        if values.count(common) / len(values) >= 0.8:
            warnings.append(
                {"kind": "flat_values", "chunkIds": [], "message": L(
                    f"{values.count(common)}/{len(values)} 段都给了同一个值 {common}：像是没有逐段判断。请确认每段都读过；各段情况确实相近时可以忽略。",
                    f"{values.count(common)}/{len(values)} chunks have the same value {common}, as if they had not been judged one by one. Make sure every chunk was read; ignore this if they really are alike.")}
            )
    if mismatch:
        warnings.append({"kind": "verdict_value_mismatch", "chunkIds": mismatch, "message": L(
            f"{shown(mismatch)}：verdict 与 AIGC 值不一致（human 却 ≥ 0.45，或 ai 却 < 0.45）。",
            f"{shown(mismatch)}: verdict and AIGC value disagree (human but ≥ 0.45, or ai but < 0.45).")})
    return warnings


def results_judges(paths: Iterable[Path]) -> list[str]:
    """The optional top-level "judge" of each results file (the model that judged), in order, without repeats."""
    judges: list[str] = []
    for path in results_files(paths):
        payload = load_json(path)
        judge = str(payload.get("judge") or "").strip() if isinstance(payload, dict) else ""
        if judge and judge not in judges:
            judges.append(judge)
    return judges


def coverage_banner(summary: dict[str, Any]) -> str:
    cover = summary.get("coverage") or {}
    if not cover or cover.get("complete", True):
        return ""
    share, judged = percent(float(cover.get("ratio") or 0)), f"{cover.get('judged')}/{cover.get('chunks')}"
    return L(f"仅判断了 {share} 的正文（{judged} 段），本报告的比例只针对已判断的部分，未判断的段落不计入。",
             f"Only {share} of the text was judged ({judged} chunks). The rates in this report cover the judged part only.")


def skipped_line(summary: dict[str, Any]) -> str:
    items = [item for item in summary.get("skipped") or [] if item.get("kind") not in ("short",)]
    if not items:
        return ""
    if language() == "en":
        return "Not checked: " + "; ".join(f"{T(item.get('label') or item['kind'])}, {item['paragraphs']} paragraph{'' if item['paragraphs'] == 1 else 's'} ({item['chars']} characters)" for item in items[:8]) + "."
    return "未纳入检测的内容：" + "；".join(f"{item.get('label') or item['kind']} {item['paragraphs']} 段（{item['chars']} 字）" for item in items[:8])


def delta_rows(delta: dict[str, Any]) -> list[tuple[str, str, str]]:
    show = lambda value: "-" if value is None else percent(float(value))  # noqa: E731
    return [(T(item["chapter"]), show(item["before"]), show(item["after"])) for item in delta.get("chapters") or [] if item["before"] is not None or item["after"] is not None]


def delta_headline(delta: dict[str, Any]) -> str:
    before = delta.get("previousAiRate")
    if language() == "en":
        return (
            f"AI rate (reference) {percent(float(before)) if before is not None else '-'} → {percent(float(delta.get('aiRate') or 0))}. "
            f"Passages flagged last time: {delta['resolved']} resolved, {delta['remaining']} still flagged; newly flagged: {delta['new']}. "
            f"Chunks with a carried-over judgment: {delta['carriedChunks']}; judged again: {delta['rejudgedChunks']}."
        )
    return (
        f"AI 率（参考）{percent(float(before)) if before is not None else '-'} → {percent(float(delta.get('aiRate') or 0))}；"
        f"上次标出的片段已消除 {delta['resolved']} 处、仍在 {delta['remaining']} 处，新出现 {delta['new']} 处；"
        f"沿用判断 {delta['carriedChunks']} 段，重新判断 {delta['rejudgedChunks']} 段。"
    )


def breakdown_rows(sections: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any], bool]]:
    rows: list[tuple[str, dict[str, Any], bool]] = []
    for item in sections:
        rows.append((T(item["section"]), item, False))
        for sub in item.get("subsections") or []:
            rows.append((f"└ {T(sub['section'])}", sub, True))
    return rows


RESIDUE_TITLE = "生成痕迹残留（提交前请处理）"
RESIDUE_TITLE_EN = "Leftovers of an AI chat (fix before submission)"
RESIDUE_NOTE_EN = ("Reply phrases, citation markers of AI tools, unfilled placeholders or leftover Markdown. Remove or complete them before submission, "
                   "whatever the AI rate is; they are not counted in the rate.")
RESIDUE_NOTE = "对话回复语、AI 工具的引用标记、未填写的占位符或残留的 Markdown 符号。无论 AI 率高低，提交前都应删除或补全；它们不计入 AI 率。"
TARGET_TITLE = "达标差距与优先修改清单"
TARGET_TITLE_EN = "Gap to the target and what to revise first"


def target_headline(summary: dict[str, Any]) -> str:
    info = summary.get("target") or {}
    plan = summary.get("revisionPlan") or []
    parts: list[str] = []
    if language() == "en":
        now = percent(float(info.get("aiRate") or 0))
        if info.get("overall") is not None:
            goal = percent(float(info["overall"]))
            parts.append(f"Target AI rate (reference) ≤ {goal}: now {now}, " + (
                "met." if info.get("overallMet") else f"{round(float(info['excessRate']) * 1000) / 10:.1f} percentage points above it."))
        over = info.get("chaptersOverTarget") or []
        if info.get("chapter") is not None:
            goal = percent(float(info["chapter"]))
            parts.append(f"Target per section ≤ {goal}: " + (
                f"{len(over)} above it (" + ", ".join(f"{T(item['chapter'])} {percent(item['aiRate'])}" for item in over[:6]) + ")." if over else "met by every section."))
        if plan:
            parts.append(f"Revising {len(plan)} passage{'' if len(plan) == 1 else 's'} in this order would bring the paper to about {percent(float(info.get('rateAfterPlan') or 0))}.")
        return " ".join(parts)
    if info.get("overall") is not None:
        if info.get("overallMet"):
            parts.append(f"目标 AI 率（参考）≤ {percent(float(info['overall']))}：当前 {percent(float(info['aiRate']))}，已达标。")
        else:
            parts.append(
                f"目标 AI 率（参考）≤ {percent(float(info['overall']))}：当前 {percent(float(info['aiRate']))}，"
                f"高出 {round(float(info['excessRate']) * 1000) / 10:.1f} 个百分点。"
            )
    over = info.get("chaptersOverTarget") or []
    if info.get("chapter") is not None:
        if over:
            parts.append(f"章节目标 ≤ {percent(float(info['chapter']))}：{len(over)} 章超出（" + "、".join(f"{item['chapter']} {percent(item['aiRate'])}" for item in over[:6]) + "）。")
        else:
            parts.append(f"章节目标 ≤ {percent(float(info['chapter']))}：各章均未超出。")
    if plan:
        parts.append(f"按下表顺序改写 {len(plan)} 段，估算全文降到 {percent(float(info.get('rateAfterPlan') or 0))}。")
    return "".join(parts)


def plan_rows(summary: dict[str, Any]) -> list[tuple[str, str, str, str, str]]:
    return [
        (str(index), f"{item['chunkId']} · {T(item['chapter'])}", f"{item['excerpt']}…", f"{item['aigcValue']:.2f}", percent(float(item["rateAfter"])))
        for index, item in enumerate(summary.get("revisionPlan") or [], start=1)
    ]


# --------------------------------------------------------------------------- report model (shared by HTML and PDF)
# Fixed Chinese phrases below have their English form in L(…) or in report_lang.EN.
RISK_TIERS = (  # (lowest AIGC value, key, label, ink, tint, bar height share in the position strip)
    (0.75, "high", "高风险", "#C92A2A", "#FFF0F0", 1.0),
    (0.45, "medium", "中风险", "#D9730D", "#FFF4E6", 0.66),
    (REPORT_MIN_VALUE, "low", "低风险", "#2F9E44", "#EBF7EE", 0.36),
)
CLEAR_TIER = ("clear", "未标出", "#ADB5BD", "#F1F3F5", 0.10)
UNJUDGED_TIER = ("none", "未判断", "#ADB5BD", "#FFFFFF", 1.0)
REPORT_INK = "#1F2933"
REPORT_MUTED = "#6B7280"
REPORT_LINE = "#E3E7ED"
REPORT_SOFT = "#F6F7F9"
REPORT_ACCENT = "#24406B"
REPORT_OK = "#2F9E44"
REPORT_BAD = "#C92A2A"
STRIP_MERGE_ABOVE = 160  # with more chunks than this, neighbours of the same tier are drawn as one block
RATE_EXPLANATION = ("AI率 = 各疑似片段的字数 × AIGC值，求和后除以全文字数；疑似AI率 = AIGC 值 ≥0.30 的片段字数 ÷ 全文字数。"
                    "均为参考值，不等同于知网、维普、Turnitin 等平台的检测结果。")
RATE_EXPLANATION_EN = ("AI rate = characters × AIGC value, summed over the flagged passages, divided by all characters. Suspicious share = characters in "
                       "passages with an AIGC value ≥ 0.30, divided by all characters. Both are reference values, not results of Turnitin, CNKI, VIP or any other platform.")
CLOSING = "本报告由 AI-check 根据当前助手逐段判断结果生成，AIGC值与文章质量无关，仅供参考；不代表知网、维普、Turnitin 或其他闭源平台检测结果。"
CLOSING_EN = ("This report is based on the passage-by-passage judgment of the current AI assistant. The AIGC value says nothing about the quality of the paper and is "
              "for reference only; it does not represent the result of Turnitin, CNKI, VIP or any other closed platform.")
NO_PASSAGES = "没有 AIGC 值在 0.30 以上的片段。"
NO_PASSAGES_EN = "No passage has an AIGC value of 0.30 or more."
FRAGMENT_NOTE = "“片段”为检测自动划分，与原文自然段可能不同。"
FRAGMENT_NOTE_EN = "Passages are split automatically and may differ from the paragraphs of the paper."
STRIP_HINT = "从左到右是全文正文，宽度按字数，越高越可疑；不含参考文献、致谢等未检测内容"
STRIP_HINT_EN = "The text from left to right; width = characters, higher = more suspicious. References, acknowledgements and other unchecked parts are left out."


def report_name() -> str:
    return L("AI-check / EasyIdea 论文AI率检测报告", "AI-check / EasyIdea · AI Writing Rate Report")


def scope_line() -> str:
    return L(f"检测范围：{DETECTION_SCOPE}", f"What is looked for: {DETECTION_SCOPE_EN}.")


def passages_title(summary: dict[str, Any]) -> str:
    return L(f"原文内容 / 疑似AI写作率（{summary['fragmentCount']} 个片段）", f"Flagged passages ({summary['fragmentCount']})")


def count_note(count: int, zh_unit: str = "处") -> str:
    """The "（3 处）" after a section title."""
    return L(f"（{count} {zh_unit}）", f" ({count})")


def risk_of(value: float) -> tuple[str, str, str, str]:
    """(key, label, ink, tint) of a flagged value (AIGC value >= 0.30)."""
    for floor, key, label, ink, tint, _share in RISK_TIERS:
        if value >= floor:
            return key, T(label), ink, tint
    key, label, ink, tint, _share = CLEAR_TIER
    return key, T(label), ink, tint


def strip_tier(value: float | None) -> tuple[str, str, str, str, float]:
    found = UNJUDGED_TIER if value is None else next((tier[1:] for tier in RISK_TIERS if value >= tier[0]), CLEAR_TIER)
    return (found[0], T(found[1]), *found[2:])


def label_units(text: str) -> float:
    """Rough width of a label in font-size units: CJK and full-width characters 1, others about 0.56."""
    return sum(1.0 if unicodedata.east_asian_width(ch) in "WF" else 0.56 for ch in text)


def position_strip(scan: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
    """The detected text from left to right: one block per chunk (width by characters), chapter starts.

    Uses every detectable chunk of the scan, not only the flagged rows, so positions stay true."""
    values = {str(item.get("chunkId")): item.get("aigcValue") for item in summary.get("chunkValues") or []}
    chunks = [chunk for chunk in scan.get("chunks", []) if is_detectable(chunk.get("sectionType"))]
    sizes = [max(1, int(chunk.get("charCount") or count_chars(str(chunk.get("text") or "")))) for chunk in chunks]
    total = float(sum(sizes)) or 1.0
    blocks: list[dict[str, Any]] = []
    marks: list[dict[str, Any]] = []
    offset = 0.0
    last_chapter = None
    for chunk, size in zip(chunks, sizes):
        chunk_id = str(chunk.get("chunkId") or "")
        raw = values.get(chunk_id)
        value = None if raw is None else max(0.0, min(1.0, float(raw)))
        key = strip_tier(value)[0]
        chapter = T(chapter_label(chunk))
        if chapter != last_chapter:
            marks.append({"start": offset / total, "label": chapter, "index": len(marks) + 1})
            last_chapter = chapter
        block = {"start": offset / total, "width": size / total, "risk": key, "value": value, "chunkIds": [chunk_id], "chapter": chapter}
        if (len(chunks) > STRIP_MERGE_ABOVE and blocks and blocks[-1]["risk"] == key
                and blocks[-1]["chapter"] == chapter):
            blocks[-1]["width"] += block["width"]
            blocks[-1]["chunkIds"].append(chunk_id)
            if value is not None:
                blocks[-1]["value"] = max(blocks[-1]["value"] or 0.0, value)
        else:
            blocks.append(block)
        offset += size
    return {"blocks": blocks, "marks": marks, "chunks": len(chunks)}


def mark_labels(marks: list[dict[str, Any]], width: float, font_size: float, measure=None) -> list[str]:
    """Chapter label to print after each mark: the full name, else a shortened name, else its number."""
    measure = measure or (lambda text: label_units(text) * font_size)
    labels = []
    for index, mark in enumerate(marks):
        room = ((marks[index + 1]["start"] if index + 1 < len(marks) else 1.0) - mark["start"]) * width - font_size * 0.7
        label = str(mark["label"])
        if measure(label) > room:
            short = label
            while len(short) > 2 and measure(short + "…") > room:
                short = short[:-1]
            label = short + "…" if len(short) >= 4 and measure(short + "…") <= room else str(mark["index"])
            if measure(label) > room:
                label = ""
        labels.append(label)
    return labels


def report_headline(summary: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    """One sentence built from the numbers (never written by the model); counts the same fragments as the table."""
    count = int(summary.get("fragmentCount") or 0)
    if count == 0:
        return L("没有 AIGC 值在 0.30 以上的片段，未标出疑似 AI 写作的内容。", "No passage has an AIGC value of 0.30 or more; nothing was flagged as likely AI writing.")
    tiers = {"high": 0, "medium": 0, "low": 0}
    for row in rows:
        tiers[risk_of(max(0.0, min(1.0, row["result"].aigcValue)))[0]] += 1
    parts = [f"高风险 {tiers['high']} 个", f"中风险 {tiers['medium']} 个", f"低风险 {tiers['low']} 个"]
    sentence = L(f"共标出 {count} 个疑似片段（{'、'.join(part for part in parts if not part.endswith(' 0 个'))}）",
                 f"{count} suspicious passage{'' if count == 1 else 's'} ({', '.join(f'{number} {name} risk' for name, number in tiers.items() if number)})")
    sections = [item for item in summary.get("sectionBreakdown") or [] if item.get("fragments")]
    weights = [(float(item["aiRate"]) * int(item["chars"]), T(item["section"])) for item in sections]
    total = sum(weight for weight, _name in weights)
    if total > 0 and len(weights) > 1:
        weights.sort(key=lambda pair: -pair[0])
        first, second = weights[0], weights[1]
        if first[0] >= total * 0.5:
            sentence += L(f"，主要集中在{first[1]}", f", mostly in “{first[1]}”")
        elif first[0] + second[0] >= total * 0.5 and second[0] >= total * 0.2:
            sentence += L(f"，主要集中在{first[1]}和{second[1]}", f", mostly in “{first[1]}” and “{second[1]}”")
        elif first[0] >= total * 0.3:
            sentence += L(f"，{first[1]}贡献最多", f"; “{first[1]}” contributes most")
    return sentence + L("。", ".")


def target_status(summary: dict[str, Any]) -> tuple[str, str]:
    """(short line under the big number, colour of the big number). Ink only, unless a target was given."""
    info = summary.get("target") or {}
    if info.get("overall") is None:
        return "", REPORT_INK
    goal = percent(float(info["overall"]))
    if info.get("overallMet"):
        return L(f"目标 ≤{goal}，已达标", f"Target ≤ {goal}: met"), REPORT_OK
    gap = round(float(info.get("excessRate") or 0) * 1000) / 10
    return L(f"目标 ≤{goal}，还差 {gap:.1f} 个百分点", f"Target ≤ {goal}: {gap:.1f} points above"), REPORT_BAD


def passage_where(chunk: dict[str, Any]) -> str:
    chapter, section = T(chunk.get("chapterTitle")).strip(), T(chunk.get("sectionTitle")).strip()
    if not section or section == chapter:
        return chapter
    return f"{chapter} · {section}" if chapter else section


def report_author(scan: dict[str, Any]) -> str:
    author = str(scan.get("author") or "").strip()
    return "" if author.lower() in ("unknown", "none", "null", "-", "未知") else author


def html_section(title: str, body: str, note: str = "", anchor: str = "") -> str:
    small = f" <small>{html.escape(note)}</small>" if note else ""
    ident = f' id="{anchor}"' if anchor else ""
    return f'<section class="block"{ident}>\n  <h2>{html.escape(title)}{small}</h2>\n{body}\n</section>'


def html_rate_bar(value: float) -> str:
    key, _label, ink, _tint = risk_of(value)
    width = max(1.5, min(100.0, value * 100))
    return (f'<div class="ratebar"><span class="track"><span class="fill {key}" style="width:{width:.1f}%"></span></span>'
            f'<b style="color:{ink}">{percent(value)}</b></div>')


def html_strip(scan: dict[str, Any], summary: dict[str, Any], linked: set[str]) -> str:
    """Inline SVG: the detected text left to right, one block per chunk; bar height and colour follow the risk tier.

    A block whose chunk has rows in the passages table links to the first of them (plain anchors, no script)."""
    strip = position_strip(scan, summary)
    width, top, height, font = 816.0, 4.0, 34.0, 11.5
    base = top + height
    parts = [f'<line x1="0" y1="{base}" x2="{width:.0f}" y2="{base}" stroke="#DEE2E6" stroke-width="1"/>']
    for block in strip["blocks"]:
        key, label, ink, _tint, share = strip_tier(block["value"])
        x, w = block["start"] * width, max(1.0, block["width"] * width - (0 if len(strip["blocks"]) > 120 else 1.5))
        bar = max(2.0, height * share)
        value = T("未判断") if block["value"] is None else f"{L('AIGC值', 'AIGC value')} {block['value']:.2f}"
        tip = f'<title>{html.escape(block["chapter"])} · {label} · {value}</title>'
        if key == "none":
            rect = (f'<rect x="{x + 0.5:.1f}" y="{top + 0.5}" width="{max(0.5, w - 1):.1f}" height="{height - 1}" fill="#fff" '
                    f'stroke="{ink}" stroke-width="1" stroke-dasharray="3 2">{tip}</rect>')
        else:
            rect = f'<rect x="{x:.1f}" y="{base - bar:.1f}" width="{w:.1f}" height="{bar:.1f}" fill="{ink}">{tip}</rect>'
        target = next((chunk_id for chunk_id in block["chunkIds"] if chunk_id in linked), "")
        parts.append(f'<a href="#{html.escape(target)}">{rect}</a>' if target else rect)
    labels = mark_labels(strip["marks"], width, font)
    for mark, label in zip(strip["marks"], labels):
        x = mark["start"] * width
        parts.append(f'<line x1="{x:.1f}" y1="{base}" x2="{x:.1f}" y2="{base + 8}" stroke="#868E96" stroke-width="1"/>')
        if label:
            parts.append(f'<text x="{x + 4:.1f}" y="{base + 18}" font-size="{font}" fill="#495057">{html.escape(label)}</text>')
    if not strip["blocks"]:
        parts.append(f'<text x="0" y="{top + 20}" font-size="12" fill="#6B7280">{L("没有可检测的正文。", "No text to check.")}</text>')
    svg = (f'<svg class="strip" viewBox="0 0 {width:.0f} 62" role="img" aria-label="' + L("疑似片段在全文中的位置", "Where the flagged passages are") + '">'
           + "".join(parts) + "</svg>")
    legend = "".join(f'<span><i class="dot {key}"></i>{T(label)}</span>' for _floor, key, label, _ink, _tint, _share in RISK_TIERS)
    legend += f'<span><i class="dot clear"></i>{T("未标出")}</span>'
    if any(block["risk"] == "none" for block in strip["blocks"]):
        legend += f'<span><i class="dot none"></i>{T("未判断")}</span>'
    return (f"  <div class=\"strip-wrap\">{svg}</div>\n"
            f'  <div class="legend">{legend}<span class="hint">{L(STRIP_HINT, STRIP_HINT_EN)}</span></div>')


def html_table(header: list[tuple[str, str]], body_rows: list[str], cls: str = "grid") -> str:
    head = "".join(('<th style="width:%s">' % width if width else "<th>") + html.escape(text) + "</th>" for text, width in header)
    return f'  <table class="{cls}"><thead><tr>{head}</tr></thead><tbody>\n' + "\n".join(body_rows) + "\n  </tbody></table>"


def html_extra_sections(summary: dict[str, Any], linked: set[str]) -> str:
    parts: list[str] = []
    residue = summary.get("generationResidue") or []
    if residue:
        body = [f"<tr><td><span class=\"tag high\">{html.escape(T(item['label']))}</span></td><td>{html.escape(str(item['text']))}</td></tr>" for item in residue]
        parts.append(html_section(L(RESIDUE_TITLE, RESIDUE_TITLE_EN) + count_note(len(residue)), f'  <p class="lead warn">{html.escape(L(RESIDUE_NOTE, RESIDUE_NOTE_EN))}</p>\n' + html_table([(L("类型", "Kind"), "22%"), (L("原文", "Text"), "")], body)))
    if summary.get("target"):
        body = [
            f'<tr><td class="num">{number}</td><td>{html.escape(where)}<div class="minor">{html.escape(excerpt)}</div></td>'
            f'<td class="num"><b style="color:{risk_of(float(value))[2]}">{value}</b></td><td class="num">{after}</td></tr>'
            for number, where, excerpt, value, after in plan_rows(summary)
        ]
        table = html_table([(L("顺序", "Order"), "8%"), (L("片段", "Passage"), ""), (L("AIGC值", "AIGC value"), "12%"), (L("改后全文（估算）", "Paper after it (est.)"), "18%")], body) + "\n" if body else ""
        parts.append(html_section(L(TARGET_TITLE, TARGET_TITLE_EN), f'  <p class="lead">{html.escape(target_headline(summary))}</p>\n{table}  <p class="note">{html.escape(summary["target"]["note"])}</p>'))
    delta = summary.get("delta")
    if delta:
        body = [f"<tr><td>{html.escape(chapter)}</td><td class=\"num\">{before}</td><td class=\"num\">{after}</td></tr>" for chapter, before, after in delta_rows(delta)]
        parts.append(html_section(L("与上次自查对比", "Compared with the last self-check"), f'  <p class="lead">{html.escape(delta_headline(delta))}</p>\n'
                                  + (html_table([(L("章节", "Section"), ""), (L("上次", "Last time"), "18%"), (L("本次", "Now"), "18%")], body) + "\n" if body else "")
                                  + f'  <p class="note">{html.escape(delta["note"])}</p>'))
    if summary.get("secondOpinion"):
        from second_opinion import html_block

        parts.append(html_block(summary["secondOpinion"], linked))
    sections = summary.get("sectionBreakdown") or []
    if sections:
        body = [
            ('<tr class="sub">' if sub else "<tr>")
            + f'<td>{html.escape(label.replace("└ ", ""))}</td><td class="num">{item["chars"]}</td><td class="num">{item["suspiciousChars"]}</td>'
            + f"<td>{html_rate_bar(float(item['aiRate']))}</td></tr>"
            for label, item, sub in breakdown_rows(sections)
        ]
        parts.append(html_section(L("章节分布", "By section"), html_table([(L("章节", "Section"), ""), (L("字数", "Characters"), "11%"), (L("疑似字数", "Suspicious"), "12%"), (L("章节AI率", "AI rate of the section"), "30%")], body), L("按对全文 AI 率的贡献排序", "ordered by contribution to the overall rate")))
    signals = summary.get("topSignals") or []
    if signals:
        body = [
            f"<tr><td>{html.escape(T(item['signal']))}</td><td class=\"num\">{item['chunks']}</td>"
            + "<td>" + ('<span class="quote">' + html.escape(str(item["sample"])) + "</span>" if item.get("sample") else "-") + "</td>"
            f"<td class=\"ids\">{html.escape(join(item['examples']))}</td></tr>"
            for item in signals
        ]
        parts.append(html_section(L("高频写作模式", "Frequent writing patterns"), html_table([(L("信号", "Signal"), "30%"), (L("出现片段数", "Chunks"), "11%"), (L("原文示例", "Example"), ""), (L("示例片段", "Found in"), "20%")], body), L("脚本统计，供改写参考", "counted by the script, as hints for revision")))
    if summary.get("ownWriting"):
        from own_writing import report_section

        own = report_section(summary["ownWriting"])
        body = [f'<tr><td>{html.escape(name)}</td><td class="num">{html.escape(before)}</td><td class="num">{html.escape(now)}</td><td><span class="tag {key}">{html.escape(label)}</span></td></tr>'
                for name, before, now, label, key in own["rows"]]
        parts.append(html_section(own["title"], f'  <p class="lead">{html.escape(own["lead"])}</p>\n'
                                  + (html_table([(L("信号", "Signal"), ""), (L("以往", "Earlier"), "22%; text-align: right"), (L("本文", "This paper"), "22%; text-align: right"), (L("对比", "Compared"), "18%")], body) + "\n" if body else "")
                                  + "\n".join(f'  <p class="note">{html.escape(line)}</p>' for line in [*own["lines"], own["note"]] if line)))
    repetition = summary.get("internalRepetition") or []
    if repetition:
        body = [
            f"<tr><td>{html.escape(str(item['first']['text']))}<div class=\"minor\">{html.escape(str(item['first'].get('sectionTitle') or ''))}</div></td>"
            f"<td>{html.escape(str(item['second']['text']))}<div class=\"minor\">{html.escape(str(item['second'].get('sectionTitle') or ''))}</div></td>"
            f"<td class=\"num\">{percent(item['similarity'])}</td></tr>"
            for item in repetition
        ]
        parts.append(html_section(L("前后重复表述", "Repeated sentences") + count_note(len(repetition)), html_table([(L("首次出现", "First"), "43%"), (L("再次出现", "Again"), "43%"), (L("相似度", "Similarity"), "")], body), L("仅同文比对，不是查重结果", "within this paper only; not a plagiarism check")))
    notes = []
    skipped = skipped_line(summary)
    if skipped:
        notes.append(f'  <p class="note">{html.escape(skipped)}</p>')
    for item in summary.get("structureWarnings") or []:
        notes.append(f'  <p class="note">{L("结构提示：", "Structure: ")}{html.escape(one_language(item.get("message")))}</p>')
    if notes:
        parts.append('<section class="block notes-only">\n' + "\n".join(notes) + "\n</section>")
    return "\n".join(parts)


HTML_STYLE = """
    :root { --ink: #1F2933; --muted: #6B7280; --line: #E3E7ED; --soft: #F6F7F9; --accent: #24406B;
            --high: #C92A2A; --high-t: #FFF0F0; --medium: #D9730D; --medium-t: #FFF4E6; --low: #2F9E44; --low-t: #EBF7EE; }
    * { box-sizing: border-box; }
    html { background: #ECEFF3; }
    body { margin: 0; color: var(--ink); font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC", "Helvetica Neue", Arial, sans-serif;
           font-size: 14px; line-height: 1.7; -webkit-font-smoothing: antialiased; }
    html[lang="en"] body { font-family: "Segoe UI", "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; }
    .page { max-width: 920px; margin: 28px auto; background: #fff; padding: 36px 52px 32px; border-radius: 2px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, .06), 0 10px 30px rgba(15, 23, 42, .06); }
    .eyebrow { font-size: 12px; color: var(--muted); letter-spacing: .04em; }
    h1 { font-size: 23px; line-height: 1.4; margin: 6px 0 8px; font-weight: 650; padding-bottom: 12px; border-bottom: 2px solid var(--accent); }
    .meta { color: var(--muted); font-size: 12.5px; display: flex; flex-wrap: wrap; gap: 2px 18px; }
    .meta b { color: var(--ink); font-weight: 500; }
    .banner { margin-top: 18px; border-left: 3px solid #E8A317; background: #FFF8E6; color: #7A4B00; padding: 10px 14px; font-weight: 600; }
    .hero { display: grid; grid-template-columns: 210px 1fr; margin-top: 22px; border: 1px solid var(--line); border-radius: 6px; }
    .hero .score { padding: 18px 22px 16px; background: var(--soft); border-right: 1px solid var(--line); border-radius: 6px 0 0 6px; }
    .hero .score .label { font-size: 12.5px; color: var(--muted); }
    .hero .score .value { font-size: 48px; line-height: 1.05; font-weight: 700; letter-spacing: -.02em; margin: 8px 0 6px; font-variant-numeric: tabular-nums; }
    .hero .score .goal { font-size: 12.5px; font-weight: 600; }
    .hero .side { padding: 18px 24px 16px; }
    .hero .headline { font-size: 15.5px; font-weight: 600; line-height: 1.6; margin: 0 0 10px; }
    .kpis { display: grid; grid-template-columns: 3fr 3fr 4fr; gap: 12px; margin: 0; }
    .kpis div { border-top: 1px solid var(--line); padding-top: 6px; }
    .kpis dt { font-size: 12px; color: var(--muted); }
    .kpis dd { margin: 0; font-size: 18px; font-weight: 650; font-variant-numeric: tabular-nums; }
    .hero .explain { margin: 10px 0 0; padding-top: 8px; border-top: 1px dashed var(--line); font-size: 12px; color: var(--muted); line-height: 1.6; }
    .block { margin-top: 28px; }
    .block.first { margin-top: 18px; }
    h2 { font-size: 16px; font-weight: 650; margin: 0 0 10px; padding-bottom: 7px; border-bottom: 1px solid var(--line); display: flex; align-items: baseline; gap: 10px; }
    h2 small { font-size: 12px; font-weight: 400; color: var(--muted); }
    svg.strip { width: 100%; height: auto; display: block; overflow: visible; }
    svg.strip a rect:hover { opacity: .75; }
    .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--muted); margin-top: 2px; }
    .legend .hint { flex-basis: 100%; }
    .dot { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
    .dot.high { background: var(--high); } .dot.medium { background: var(--medium); } .dot.low { background: var(--low); }
    .dot.clear { background: #ADB5BD; height: 3px; vertical-align: 2px; } .dot.none { border: 1px dashed #ADB5BD; background: #fff; }
    table { width: 100%; border-collapse: collapse; table-layout: fixed; }
    th { text-align: left; font-size: 12px; font-weight: 500; color: var(--muted); padding: 6px 10px; border-bottom: 1px solid var(--line); background: var(--soft); }
    td { padding: 8px 10px; border-bottom: 1px solid var(--line); vertical-align: top; overflow-wrap: anywhere; }
    tr { break-inside: avoid; page-break-inside: avoid; }
    td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
    td.ids { color: var(--muted); font-size: 12px; }
    tr.sub td { color: var(--muted); font-size: 12.5px; padding-top: 4px; padding-bottom: 4px; }
    tr.sub td:first-child { padding-left: 28px; }
    .ratebar { display: flex; align-items: center; gap: 10px; }
    .ratebar .track { flex: 1; height: 6px; background: #EEF0F3; border-radius: 3px; overflow: hidden; }
    .ratebar .fill { display: block; height: 100%; border-radius: 3px; }
    .fill.high { background: var(--high); } .fill.medium { background: var(--medium); } .fill.low { background: var(--low); } .fill.clear { background: #ADB5BD; }
    .ratebar b { width: 50px; text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }
    .minor { color: var(--muted); font-size: 12px; margin-top: 2px; }
    .quote { color: #374151; background: #F3F4F6; padding: 1px 6px; border-radius: 3px; font-size: 12.5px; }
    .lead { margin: 0 0 10px; }
    .lead.warn { color: #8A3B00; }
    .note { color: var(--muted); font-size: 12px; margin: 8px 0 0; }
    .notes-only { margin-top: 16px; }
    .tag { display: inline-block; font-size: 12px; line-height: 1.5; padding: 1px 8px; border-radius: 3px; font-weight: 600; white-space: nowrap; }
    .tag.high { color: var(--high); background: var(--high-t); } .tag.medium { color: var(--medium); background: var(--medium-t); } .tag.low { color: var(--low); background: var(--low-t); }
    table.passages td { padding: 12px 14px; }
    table.passages td.original { border-left: 3px solid var(--line); }
    table.passages tr.high td.original { border-left-color: var(--high); }
    table.passages tr.medium td.original { border-left-color: var(--medium); }
    table.passages tr.low td.original { border-left-color: var(--low); }
    table.passages tr:target td { background: #FFFBEA; }
    .where { font-size: 12px; color: var(--muted); margin-bottom: 4px; }
    .original-text { font-size: 14px; line-height: 1.85; }
    .why { margin-top: 8px; font-size: 12.5px; color: #4B5563; line-height: 1.65; }
    .why .k { color: var(--muted); margin-right: 6px; }
    .chip { display: inline-block; font-size: 11.5px; color: #4B5563; background: #F1F3F5; border-radius: 3px; padding: 0 6px; margin: 3px 4px 0 0; }
    td.score { text-align: center; vertical-align: middle; }
    td.score .v { display: block; margin-top: 6px; font-size: 13px; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap; }
    .closing { margin-top: 32px; padding-top: 12px; border-top: 1px solid var(--line); color: var(--muted); font-size: 12px; }
    .closing p { margin: 3px 0; }
    a { color: var(--accent); }
    @media (max-width: 760px) {
      .page { margin: 0; padding: 22px 18px; box-shadow: none; }
      .hero { grid-template-columns: 1fr; } .kpis { grid-template-columns: 1fr 1fr; } .hero .score { border-right: 0; border-bottom: 1px solid var(--line); border-radius: 6px 6px 0 0; }
    }
    @page { size: A4; margin: 14mm 14mm 16mm; }
    @media print {
      html { background: #fff; } .page { margin: 0; padding: 0; max-width: none; box-shadow: none; }
      h2 { break-after: avoid; page-break-after: avoid; }
      .hero, .tag, .dot, .fill, .chip, .quote, th, svg { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    }
"""


def converted_label(scan: dict[str, Any]) -> str:
    """`论文.doc（用 Word 转成 .docx）` for a scan of a converted old-format file, else ""."""
    info = scan.get("convertedFrom") or {}
    if not info.get("path"):
        return ""
    tool = str(info.get("converter") or "")
    return Path(str(info["path"]).replace("\\", "/")).name + (
        L(f"（用 {tool} 转成 .docx）", f" (converted to .docx with {tool})") if tool and tool != "copy" else L("（转成 .docx 检测）", " (converted to .docx)"))


def check_type(summary: dict[str, Any]) -> str:
    judge = str(summary.get("judge") or "")
    return L("AIGC 写作检测" + (f"（判断模型：{judge}）" if judge else ""), "AI writing self-check" + (f" (judged by {judge})" if judge else ""))


def render_html(scan: dict[str, Any], rows: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    from html_tools import script as tools_script, style as tools_style

    second = summary.get("secondOpinion")
    if second:
        from second_opinion import HTML_STYLE as SECOND_STYLE, html_row_note, row_note
    detection_time = datetime.now().strftime("%Y-%m-%d %H:%M")
    title = str(scan.get("documentTitle") or "untitled")
    author = report_author(scan)
    meta = []
    if author:
        meta.append((L("作者", "Author"), author))
    meta.append((L("检测时间", "Checked"), detection_time))
    meta.append((L("检测类型", "Type"), check_type(summary)))
    meta.append((L("检测字数", "Characters"), str(summary["totalChars"])))
    if converted_label(scan):
        meta.append((L("原稿", "Source"), converted_label(scan)))
    goal, rate_color = target_status(summary)
    banner = coverage_banner(summary)
    table_rows = []
    linked: set[str] = set()
    for row in rows:
        result: Result = row["result"]
        value = max(0.0, min(1.0, result.aigcValue))
        key, label, _ink, _tint = risk_of(value)
        chunk = row.get("chunk") or {}
        where = passage_where(chunk)
        chunk_id = str(chunk.get("chunkId") or "")
        anchor = ""
        if chunk_id and chunk_id not in linked:
            linked.add(chunk_id)
            anchor = f' id="{html.escape(chunk_id)}"'
        signals = "".join(f'<span class="chip">{html.escape(T(signal.strip()))}</span>' for signal in result.signals if signal.strip())
        why = []
        if result.reason.strip():
            why.append(f'<div><span class="k">{L("检测原因", "Reason")}</span>{html.escape(result.reason.strip())}</div>')
        if signals:
            why.append(f"<div>{signals}</div>")
        if row.get("hits"):
            why.append(f'<div class="minor">{html.escape(hits_text(row["hits"]))}</div>')
        kind = f' data-second="{row_note(row)[0]}"' if second else ""
        table_rows.append(
            f'<tr class="{key}"{anchor}{kind}>\n'
            + '  <td class="original">' + ('<div class="where">' + html.escape(where) + "</div>" if where else "")
            + f'<div class="original-text">{html.escape(row["text"])}</div>'
            + (f'<div class="why">{"".join(why)}</div>' if why else "")
            + f'</td>\n  <td class="score"><span class="tag {key}">{label}</span><span class="v">{L("AIGC值：", "AIGC value ")}{value:.3f}</span>{html_row_note(row) if second else ""}</td>\n</tr>'
        )
    passages = (html_table([(L("原文内容", "Passage"), "80%"), (L("疑似AI写作率", "AI writing"), "")], table_rows, cls="passages") if table_rows
                else f'  <p class="lead">{L(NO_PASSAGES, NO_PASSAGES_EN)}</p>')
    facts = (
        f'<div><dt>{L("疑似AI率", "Suspicious share")}</dt><dd>{percent(summary["suspiciousAiRate"])}</dd></div>'
        f'<div><dt>{L("人写作率", "Human writing")}</dt><dd>{percent(summary["humanRate"])}</dd></div>'
        f'<div><dt>{L("疑似AI写作字数 / 总字数", "Suspicious / all characters")}</dt><dd>{summary["suspiciousChars"]} / {summary["totalChars"]}</dd></div>'
    )
    goal_line = f'<div class="goal" style="color:{rate_color}">{html.escape(goal)}</div>' if goal else ""
    return f"""<!doctype html>
<html lang="{L("zh-CN", "en")}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{report_name()} · {html.escape(title)}</title>
  <style>{HTML_STYLE}  </style>{tools_style(SECOND_STYLE if second else "") if rows or second else ""}
</head>
<body>
<main class="page">
  <div class="eyebrow">{report_name()}</div>
  <h1>{html.escape(title)}</h1>
  <div class="meta">{"".join(f"<span>{html.escape(name)} <b>{html.escape(value)}</b></span>" for name, value in meta)}</div>
  {f'<div class="banner">{html.escape(banner)}</div>' if banner else ''}
  <section class="hero">
    <div class="score">
      <div class="label">{L("AI率（参考值）", "AI rate (reference)")}</div>
      <div class="value" style="color:{rate_color}">{percent(summary["aiRate"])}</div>
      {goal_line}
    </div>
    <div class="side">
      <p class="headline">{html.escape(report_headline(summary, rows))}</p>
      <dl class="kpis">{facts}</dl>
      <p class="explain">{html.escape(L(RATE_EXPLANATION, RATE_EXPLANATION_EN))}</p>
    </div>
  </section>
<section class="block first">
  <h2>{L("疑似片段分布", "Where the flagged passages are")} <small>{L("点色块可跳到对应原文", "click a block to jump to the passage")}</small></h2>
{html_strip(scan, summary, linked)}
</section>
{html_extra_sections(summary, linked)}
{html_section(passages_title(summary), passages, anchor="passages")}
  <footer class="closing">
    <p>{html.escape(scope_line())}</p>
    <p>{L(CLOSING, CLOSING_EN)}</p>
    <p>{L(FRAGMENT_NOTE + "EasyIdea官网：", FRAGMENT_NOTE_EN + " EasyIdea: ")}<a href="{OFFICIAL_SITE}">{OFFICIAL_SITE}</a></p>
  </footer>
</main>{tools_script(document_key(scan), bool(second)) if rows else ""}
</body>
</html>
"""


def cjk_font_candidates() -> list[str]:
    candidates = [
        os.environ.get("AI_CHECK_PDF_FONT"),
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simsun.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    ]
    return [candidate for candidate in candidates if candidate and Path(candidate).exists()]


def latin_font_candidates() -> list[str]:
    """For the English report: the Chinese fonts set curly quotes as wide as a Chinese character."""
    candidates = [
        r"C:\Windows\Fonts\arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    return [candidate for candidate in candidates if Path(candidate).exists()]


def render_pdf(path: Path, scan: dict[str, Any], rows: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    try:
        from reportlab.lib import colors  # type: ignore
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT  # type: ignore
        from reportlab.lib.pagesizes import A4  # type: ignore
        from reportlab.lib.styles import ParagraphStyle  # type: ignore
        from reportlab.lib.units import mm  # type: ignore
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont  # type: ignore
        from reportlab.pdfbase import pdfmetrics  # type: ignore
        from reportlab.pdfbase.ttfonts import TTFont  # type: ignore
        from reportlab.platypus import CondPageBreak, Flowable, LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # type: ignore
        from reportlab.platypus.doctemplate import LayoutError  # type: ignore
        from reportlab.platypus.flowables import HRFlowable  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on optional package
        raise RuntimeError("reportlab is required for PDF output: python -m pip install reportlab") from exc

    def register_pdf_font() -> str:
        # reportlab cannot load CFF-outline fonts (e.g. Noto Sans CJK .otf/.ttc, PingFang), so keep
        # trying candidates and fall back to the built-in STSong-Light CID font. There is no bold CJK
        # face: hierarchy comes from size and colour; numbers in the hero use Helvetica-Bold.
        for cjk_font in cjk_font_candidates():
            try:
                font_name = "AI_CHECK_CJK"
                pdfmetrics.registerFont(TTFont(font_name, cjk_font))
                pdfmetrics.registerFontFamily(font_name, normal=font_name, bold=font_name, italic=font_name, boldItalic=font_name)
                return font_name
            except Exception:
                continue
        fallback = "STSong-Light"
        pdfmetrics.registerFont(UnicodeCIDFont(fallback))
        return fallback

    def register_latin_font() -> Any:
        for candidate in latin_font_candidates() if language() == "en" else ():
            try:
                font = TTFont("AI_CHECK_LATIN", candidate)
                pdfmetrics.registerFont(font)
                pdfmetrics.registerFontFamily("AI_CHECK_LATIN", normal="AI_CHECK_LATIN", bold="AI_CHECK_LATIN", italic="AI_CHECK_LATIN", boldItalic="AI_CHECK_LATIN")
                return font
            except Exception:
                continue
        return None

    latin_font = register_latin_font()

    def font_for(text: Any) -> str:
        """The Latin font when it has every character of the text, else the Chinese one."""
        glyphs = latin_font.face.charToGlyph if latin_font else {}
        return "AI_CHECK_LATIN" if glyphs and all(ord(ch) in glyphs or ch.isspace() for ch in str(text or "")) else font_name

    font_name = register_pdf_font()
    number_font = "Helvetica-Bold"
    path.parent.mkdir(parents=True, exist_ok=True)
    page_w, page_h = A4
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=17 * mm,
        rightMargin=17 * mm,
        topMargin=15 * mm,
        bottomMargin=18 * mm,
        title=report_name(),
        author="AI-check",
    )
    width = doc.width - 12  # the frame keeps 6 pt padding on each side
    color = colors.HexColor
    ink, muted, line, soft, accent = color(REPORT_INK), color(REPORT_MUTED), color(REPORT_LINE), color(REPORT_SOFT), color(REPORT_ACCENT)

    base = ParagraphStyle("AICheckBase", fontName=font_name, fontSize=9, leading=13.6, textColor=ink, alignment=TA_LEFT, wordWrap="CJK")
    eyebrow_style = ParagraphStyle("AICheckEyebrow", parent=base, fontSize=7.8, leading=10, textColor=muted)
    title_style = ParagraphStyle("AICheckTitle", parent=base, fontSize=17, leading=22.5)
    meta_style = ParagraphStyle("AICheckMeta", parent=base, fontSize=7.9, leading=11.5, textColor=muted)
    h2_style = ParagraphStyle("AICheckH2", parent=base, fontSize=11.5, leading=15)
    headline_style = ParagraphStyle("AICheckHeadline", parent=base, fontSize=10.6, leading=15.6)
    body_style = ParagraphStyle("AICheckBody", parent=base, fontSize=8.9, leading=14.2)
    cell_style = ParagraphStyle("AICheckCell", parent=base, fontSize=8.3, leading=12)
    small_style = ParagraphStyle("AICheckSmall", parent=base, fontSize=7.5, leading=10.8, textColor=muted)
    reason_style = ParagraphStyle("AICheckReason", parent=base, fontSize=7.8, leading=11.6, textColor=color("#4B5563"))
    th_style = ParagraphStyle("AICheckTh", parent=base, fontSize=7.6, leading=10, textColor=muted)
    num_style = ParagraphStyle("AICheckNum", parent=cell_style, alignment=TA_RIGHT)
    score_style = ParagraphStyle("AICheckScore", parent=cell_style, alignment=TA_CENTER, fontSize=8.2)
    warn_style = ParagraphStyle("AICheckWarn", parent=cell_style, textColor=color("#8A3B00"))

    def safe(value: Any) -> str:
        return html.escape(str(value or "")).replace("\n", "<br/>")

    latin_styles: dict[tuple[int, str], ParagraphStyle] = {}

    def wrap(style: ParagraphStyle, text: Any) -> ParagraphStyle:
        """The CJK line breaking of the base style cuts English words in two; text without Chinese breaks at spaces."""
        if not is_latin(text):
            return style
        key = (id(style), font_for(text))
        if key not in latin_styles:
            latin_styles[key] = ParagraphStyle(style.name + "Latin", parent=style, wordWrap=None, fontName=key[1])  # keeps its parent alive, so the id stays unique
        return latin_styles[key]

    def para(value: Any, style: ParagraphStyle = base) -> Paragraph:
        return Paragraph(safe(value), wrap(style, value))

    def h2(title: str, note: str = "", need: float = 34 * mm) -> list[Any]:
        small = f'<font size="7.6" color="{REPORT_MUTED}">&nbsp;&nbsp;{safe(note)}</font>' if note else ""
        return [
            CondPageBreak(need),  # never leave a section title alone at the bottom of a page
            Spacer(1, 6.5 * mm),
            Paragraph(safe(title) + small, wrap(h2_style, title + note)),
            HRFlowable(width="100%", thickness=0.6, color=line, spaceBefore=3, spaceAfter=5),
        ]

    def grid(header: list[str], data: list[list[Any]], fractions: list[float], numeric: tuple[int, ...] = (), sub_rows: tuple[int, ...] = ()) -> LongTable:
        head = [para(text, ParagraphStyle("th%d" % index, parent=th_style, alignment=TA_RIGHT if index in numeric else TA_LEFT)) for index, text in enumerate(header)]
        table = LongTable([head] + data, colWidths=[width * fraction for fraction in fractions], repeatRows=1, hAlign="LEFT", splitInRow=1)
        commands: list[tuple[Any, ...]] = [
            ("BACKGROUND", (0, 0), (-1, 0), soft),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, line),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ]
        for row_index in sub_rows:
            commands += [("LEFTPADDING", (0, row_index), (0, row_index), 16), ("TOPPADDING", (0, row_index), (-1, row_index), 2.5),
                         ("BOTTOMPADDING", (0, row_index), (-1, row_index), 2.5)]
        table.setStyle(TableStyle(commands))
        return table

    class RateBar(Flowable):
        """Chapter rate: a thin track, a fill in the tier colour and the value on the right."""

        def __init__(self, value: float, sub: bool = False) -> None:
            super().__init__()
            self.value, self.sub, self.width = max(0.0, min(1.0, value)), sub, 0.0

        def wrap(self, avail_width: float, avail_height: float) -> tuple[float, float]:
            self.width = avail_width
            return avail_width, 10

        def draw(self) -> None:
            text = percent(self.value)
            ink_hex = risk_of(self.value)[2]
            text_w = 30
            track = max(10.0, self.width - text_w - 4)
            self.canv.setFillColor(color("#EEF0F3"))
            self.canv.roundRect(0, 3, track, 4, 2, stroke=0, fill=1)
            self.canv.setFillColor(color(ink_hex))
            self.canv.roundRect(0, 3, max(2.0, track * self.value), 4, 2, stroke=0, fill=1)
            self.canv.setFont(number_font, 7.6 if self.sub else 8)
            self.canv.setFillColor(color(ink_hex))
            self.canv.drawRightString(self.width, 1.6, text)

    class PositionStrip(Flowable):
        """The detected text left to right; bar height and colour follow the risk tier, chapter starts below."""

        def __init__(self) -> None:
            super().__init__()
            self.strip = position_strip(scan, summary)
            self.width, self.height = 0.0, 17.5 * mm

        def wrap(self, avail_width: float, avail_height: float) -> tuple[float, float]:
            self.width = avail_width
            return avail_width, self.height

        def draw(self) -> None:
            canvas_obj = self.canv
            bar_h = 10.5 * mm
            base_y = self.height - bar_h - 1
            canvas_obj.setStrokeColor(color("#DEE2E6"))
            canvas_obj.setLineWidth(0.6)
            canvas_obj.line(0, base_y, self.width, base_y)
            blocks = self.strip["blocks"]
            gap = 0.0 if len(blocks) > 120 else 0.9
            for block in blocks:
                key, _label, ink_hex, _tint, share = strip_tier(block["value"])
                x, w = block["start"] * self.width, max(0.6, block["width"] * self.width - gap)
                if key == "none":
                    canvas_obj.setStrokeColor(color(ink_hex))
                    canvas_obj.setDash(2, 1.5)
                    canvas_obj.setLineWidth(0.5)
                    canvas_obj.rect(x + 0.3, base_y + 0.3, max(0.3, w - 0.6), bar_h - 0.6, stroke=1, fill=0)
                    canvas_obj.setDash()
                else:
                    canvas_obj.setFillColor(color(ink_hex))
                    canvas_obj.rect(x, base_y, w, max(1.2, bar_h * share), stroke=0, fill=1)
            font_size = 6.8
            labels = mark_labels(self.strip["marks"], self.width, font_size, lambda text: pdfmetrics.stringWidth(text, font_for(text), font_size))
            canvas_obj.setLineWidth(0.6)
            for mark, label in zip(self.strip["marks"], labels):
                x = mark["start"] * self.width
                canvas_obj.setStrokeColor(color("#868E96"))
                canvas_obj.line(x, base_y, x, base_y - 5)
                if label:
                    canvas_obj.setFont(font_for(label), font_size)
                    canvas_obj.setFillColor(color("#495057"))
                    canvas_obj.drawString(x + 2.4, base_y - 9.5, label)
            if not blocks:
                canvas_obj.setFont(font_name, 8)
                canvas_obj.setFillColor(muted)
                canvas_obj.drawString(0, base_y + 8, L("没有可检测的正文。", "No text to check."))

    def legend() -> Paragraph:
        items = [f'<font name="{font_name}" color="{ink_hex}">■</font> {T(label)}' for _floor, _key, label, ink_hex, _tint, _share in RISK_TIERS]
        items.append(f'<font name="{font_name}" color="{CLEAR_TIER[2]}">▁</font> {T("未标出")}')
        if summary.get("coverage") and not summary["coverage"].get("complete", True):
            items.append(f'<font name="{font_name}" color="{UNJUDGED_TIER[2]}">□</font> {T("未判断")}')
        hint = L(STRIP_HINT, STRIP_HINT_EN)
        return Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;".join(items) + f'<br/><font color="{REPORT_MUTED}">{hint}</font>', wrap(small_style, hint))

    class Tag(Flowable):
        """Risk label on its tint, centred over the value below it."""

        def __init__(self, value: float) -> None:
            super().__init__()
            _key, self.label, self.ink_hex, self.tint = risk_of(value)
            self.width, self.height = 0.0, 13.5

        def wrap(self, avail_width: float, avail_height: float) -> tuple[float, float]:
            self.width = avail_width
            return avail_width, self.height

        def draw(self) -> None:
            font = font_for(self.label)
            box = pdfmetrics.stringWidth(self.label, font, 7.8) + 18
            self.canv.setFillColor(color(self.tint))
            self.canv.roundRect((self.width - box) / 2, 0, box, self.height, 2, stroke=0, fill=1)
            self.canv.setFont(font, 7.8)
            self.canv.setFillColor(color(self.ink_hex))
            self.canv.drawCentredString(self.width / 2, 4, self.label)

    title = str(scan.get("documentTitle") or "untitled")

    def make_story(split_rows: bool) -> list[Any]:
        """Passage rows stay whole on a page; split_rows is the fallback for a row taller than a page."""
        # ---------------------------------------------------------------- header and hero
        title = str(scan.get("documentTitle") or "untitled")
        author = report_author(scan)
        meta = []
        if author:
            meta.append((L("作者", "Author"), author))
        meta.append((L("检测时间", "Checked"), datetime.now().strftime("%Y-%m-%d %H:%M")))
        meta.append((L("检测类型", "Type"), check_type(summary)))
        meta.append((L("检测字数", "Characters"), str(summary["totalChars"])))
        if converted_label(scan):
            meta.append((L("原稿", "Source"), converted_label(scan)))
        story: list[Any] = [
            para(report_name(), eyebrow_style),
            Spacer(1, 1.5 * mm),
            para(title, title_style),
            HRFlowable(width="100%", thickness=1.3, color=accent, spaceBefore=3, spaceAfter=4),
            Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;".join(f'{safe(key)} <font color="{REPORT_INK}">{safe(value)}</font>' for key, value in meta),
                      wrap(meta_style, "".join(key + value for key, value in meta))),
        ]
        banner = coverage_banner(summary)
        if banner:
            box = Table([[para(banner, warn_style)]], colWidths=[width])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), color("#FFF8E6")), ("LINEBEFORE", (0, 0), (0, -1), 2.4, color("#E8A317")),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            story += [Spacer(1, 4 * mm), box]
        goal, rate_hex = target_status(summary)
        left = [
            para(L("AI率（参考值）", "AI rate (reference)"), small_style),
            Spacer(1, 2.5 * mm),
            Paragraph(f'<font name="{number_font}" size="30" color="{rate_hex}">{percent(summary["aiRate"])}</font>',
                      ParagraphStyle("big", parent=base, leading=33)),
        ]
        if goal:
            left += [Spacer(1, 1.5 * mm), Paragraph(f'<font color="{rate_hex}">{safe(goal)}</font>', wrap(ParagraphStyle("goal", parent=small_style, fontSize=7.9), goal))]

        kpi_label = ParagraphStyle("kpiLabel", parent=small_style, fontSize=7.4, leading=10)
        kpi_value = ParagraphStyle("kpiValue", parent=base, fontSize=12, leading=15)
        kpis = Table(
            [[para(L("疑似AI率", "Suspicious share"), kpi_label), para(L("人写作率", "Human writing"), kpi_label),
              para(L("疑似AI写作字数 / 总字数", "Suspicious / all characters"), kpi_label)],
             [Paragraph(f'<font name="{number_font}">{value}</font>', kpi_value)
              for value in (percent(summary["suspiciousAiRate"]), percent(summary["humanRate"]), f"{summary['suspiciousChars']} / {summary['totalChars']}")]],
            colWidths=[(width - 46 * mm - 22) * share for share in (0.3, 0.3, 0.4)], hAlign="LEFT",
        )
        kpis.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.5, line), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                                  ("TOPPADDING", (0, 0), (-1, 0), 4), ("TOPPADDING", (0, 1), (-1, 1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        right = [
            para(report_headline(summary, rows), headline_style),
            Spacer(1, 2.5 * mm),
            kpis,
            Spacer(1, 2.5 * mm),
            para(L(RATE_EXPLANATION, RATE_EXPLANATION_EN), small_style),
        ]
        hero = Table([[left, right]], colWidths=[46 * mm, width - 46 * mm])
        hero.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, line),
            ("LINEAFTER", (0, 0), (0, 0), 0.6, line),
            ("BACKGROUND", (0, 0), (0, 0), soft),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 11),
            ("RIGHTPADDING", (0, 0), (-1, -1), 11),
            ("TOPPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ]))
        story += [Spacer(1, 5 * mm), hero]
        story += h2(L("疑似片段分布", "Where the flagged passages are"), L(f"共 {summary['fragmentCount']} 个疑似片段", f"{summary['fragmentCount']} in all"))
        story += [PositionStrip(), Spacer(1, 1 * mm), legend()]

        # ---------------------------------------------------------------- the same sections as the HTML report
        residue = summary.get("generationResidue") or []
        if residue:
            story += h2(L(RESIDUE_TITLE, RESIDUE_TITLE_EN) + count_note(len(residue)))
            story += [para(L(RESIDUE_NOTE, RESIDUE_NOTE_EN), warn_style), Spacer(1, 2 * mm),
                      grid([L("类型", "Kind"), L("原文", "Text")], [[para(T(item["label"]), cell_style), para(item["text"], cell_style)] for item in residue], [0.22, 0.78])]
        if summary.get("target"):
            story += h2(L(TARGET_TITLE, TARGET_TITLE_EN))
            story += [para(target_headline(summary), cell_style), Spacer(1, 2 * mm)]
            plan = plan_rows(summary)
            if plan:
                story.append(grid(
                    [L("顺序", "Order"), L("片段", "Passage"), L("AIGC值", "AIGC value"), L("改后全文（估算）", "Paper after it (est.)")],
                    [[para(number, num_style), [para(where, cell_style), para(excerpt, small_style)], para(value, num_style), para(after, num_style)]
                     for number, where, excerpt, value, after in plan],
                    [0.08, 0.62, 0.12, 0.18], numeric=(0, 2, 3),
                ))
            story += [Spacer(1, 1.5 * mm), para(summary["target"]["note"], small_style)]
        delta = summary.get("delta")
        if delta:
            story += h2(L("与上次自查对比", "Compared with the last self-check"))
            story += [para(delta_headline(delta), cell_style), Spacer(1, 2 * mm)]
            changes = delta_rows(delta)
            if changes:
                story.append(grid([L("章节", "Section"), L("上次", "Last time"), L("本次", "Now")], [[para(chapter, cell_style), para(before, num_style), para(after, num_style)] for chapter, before, after in changes],
                                  [0.6, 0.2, 0.2], numeric=(1, 2)))
            story += [Spacer(1, 1.5 * mm), para(delta["note"], small_style)]
        if summary.get("secondOpinion"):
            from second_opinion import pdf_block

            story += pdf_block(summary["secondOpinion"], SimpleNamespace(
                para=para, h2=h2, grid=grid, wrap=wrap, rate_bar=RateBar, keep=CondPageBreak, width=width, line=REPORT_LINE, font_name=font_name, number_font=number_font,
                small=small_style, cell=cell_style, reason=reason_style, number=num_style, big=ParagraphStyle("second", parent=base, leading=20),
                sub_title=ParagraphStyle("h3", parent=base, fontSize=9.8, leading=13)))
        sections = summary.get("sectionBreakdown") or []
        if sections:
            story += h2(L("章节分布", "By section"), L("按对全文 AI 率的贡献排序", "ordered by contribution to the overall rate"))
            data, subs = [], []
            for index, (label, item, sub) in enumerate(breakdown_rows(sections), start=1):
                style = ParagraphStyle("sub", parent=cell_style, fontSize=7.7, textColor=muted) if sub else cell_style
                number = ParagraphStyle("subnum", parent=style, alignment=TA_RIGHT)
                data.append([para(label.replace("└ ", ""), style), para(item["chars"], number), para(item["suspiciousChars"], number), RateBar(float(item["aiRate"]), sub)])
                if sub:
                    subs.append(index)
            story.append(grid([L("章节", "Section"), L("字数", "Characters"), L("疑似字数", "Suspicious"), L("章节AI率", "AI rate of the section")], data, [0.5, 0.11, 0.12, 0.27], numeric=(1, 2), sub_rows=tuple(subs)))
        signals = summary.get("topSignals") or []
        if signals:
            story += h2(L("高频写作模式", "Frequent writing patterns"), L("脚本统计，供改写参考", "counted by the script, as hints for revision"))
            story.append(grid(
                [L("信号", "Signal"), L("出现片段数", "Chunks"), L("原文示例", "Example"), L("示例片段", "Found in")],
                [[para(T(item["signal"]), cell_style), para(item["chunks"], num_style), para(item.get("sample") or "-", cell_style),
                  para(join(item["examples"]), small_style)] for item in signals],
                [0.3, 0.11, 0.37, 0.22], numeric=(1,),
            ))
        if summary.get("ownWriting"):
            from own_writing import report_section

            own = report_section(summary["ownWriting"])
            tier_ink = {key: ink_hex for _floor, key, _label, ink_hex, _tint, _share in RISK_TIERS}
            story += h2(own["title"])
            story += [para(own["lead"], cell_style), Spacer(1, 2 * mm)]
            if own["rows"]:
                story.append(grid(
                    [L("信号", "Signal"), L("以往", "Earlier"), L("本文", "This paper"), L("对比", "Compared")],
                    [[para(name, cell_style), para(before, num_style), para(now, num_style), Paragraph(f'<font color="{tier_ink[key]}">{safe(label)}</font>', wrap(cell_style, label))] for name, before, now, label, key in own["rows"]],
                    [0.38, 0.22, 0.22, 0.18], numeric=(1, 2),
                ))
                story.append(Spacer(1, 1.5 * mm))
            story += [para(line, small_style) for line in own["lines"]]
            story += [Spacer(1, 1 * mm), para(own["note"], small_style)] if own["note"] else []
        repetition = summary.get("internalRepetition") or []
        if repetition:
            story += h2(L("前后重复表述", "Repeated sentences") + count_note(len(repetition)), L("仅同文比对，不是查重结果", "within this paper only; not a plagiarism check"))
            story.append(grid(
                [L("首次出现", "First"), L("再次出现", "Again"), L("相似度", "Similarity")],
                [[[para(item["first"]["text"], cell_style), para(item["first"].get("sectionTitle") or "", small_style)],
                  [para(item["second"]["text"], cell_style), para(item["second"].get("sectionTitle") or "", small_style)],
                  para(percent(item["similarity"]), num_style)] for item in repetition],
                [0.43, 0.43, 0.14], numeric=(2,),
            ))
        notes = []
        skipped = skipped_line(summary)
        if skipped:
            notes.append(skipped)
        notes += [L("结构提示：", "Structure: ") + one_language(item.get("message")) for item in summary.get("structureWarnings") or []]
        if notes:
            story.append(Spacer(1, 4 * mm))
            story += [para(note, small_style) for note in notes]

        # ---------------------------------------------------------------- passages
        passages_head = len(story)  # its title goes in here once the height of the first passage is known
        first_height = 34 * mm
        if rows:
            table_data: list[list[Any]] = [[para(L("原文内容", "Passage"), th_style), para(L("疑似AI写作率", "AI writing"), ParagraphStyle("thc", parent=th_style, alignment=TA_CENTER))]]
            edges = []
            for row in rows:
                result: Result = row["result"]
                value = max(0.0, min(1.0, result.aigcValue))
                cell: list[Any] = []
                where = passage_where(row.get("chunk") or {})
                if where:
                    cell += [para(where, small_style), Spacer(1, 1.5)]
                cell.append(para(row["text"], body_style))
                if result.reason.strip():
                    cell += [Spacer(1, 3), Paragraph(f'<font color="{REPORT_MUTED}">{L("检测原因　", "Reason&nbsp;&nbsp;")}</font>{safe(result.reason.strip())}', wrap(reason_style, result.reason))]
                signal_names = [T(signal.strip()) for signal in result.signals if signal.strip()]
                if signal_names:
                    cell += [Spacer(1, 1), Paragraph(f'<font color="{REPORT_MUTED}">{L("信号　", "Signals&nbsp;&nbsp;")}</font>' + " · ".join(safe(name) for name in signal_names), wrap(reason_style, "".join(signal_names)))]
                if row.get("hits"):
                    cell += [Spacer(1, 1), para(hits_text(row["hits"]), small_style)]
                score: list[Any] = [Tag(value), Spacer(1, 2.5), para(f"{L('AIGC值：', 'AIGC value ')}{value:.3f}", score_style)]
                if summary.get("secondOpinion"):
                    from second_opinion import row_note

                    _kind, note, second_value = row_note(row)
                    centred = ParagraphStyle("secondNote", parent=small_style, alignment=TA_CENTER)
                    score += [Spacer(1, 4), para(note, centred)] + ([para(second_value, centred)] if second_value else [])
                table_data.append([cell, score])
                edges.append(risk_of(value)[2])
            passages = LongTable(table_data, colWidths=[width * 0.8, width * 0.2], repeatRows=1, hAlign="LEFT", splitInRow=1 if split_rows else 0)
            commands: list[tuple[Any, ...]] = [
                ("BACKGROUND", (0, 0), (-1, 0), soft),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, line),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, 0), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 4.5),
                ("TOPPADDING", (1, 1), (1, -1), 10),
            ]
            for row_index, edge in enumerate(edges, start=1):
                commands.append(("LINEBEFORE", (0, row_index), (0, row_index), 2.4, color(edge)))
            passages.setStyle(TableStyle(commands))
            first_rows = Table(table_data[:2], colWidths=[width * 0.8, width * 0.2])
            first_rows.setStyle(TableStyle(commands[:-len(edges)]))
            first_height = min(first_rows.wrap(width, page_h)[1] + 22 * mm, 200 * mm)
            story.append(passages)
        else:
            story.append(para(L(NO_PASSAGES, NO_PASSAGES_EN), cell_style))
        story[passages_head:passages_head] = h2(passages_title(summary), need=first_height)

        story += h2(L("说明", "Notes"), need=24 * mm)
        story += [
            para(scope_line(), small_style),
            para(L(CLOSING, CLOSING_EN), small_style),
            para(L(FRAGMENT_NOTE, FRAGMENT_NOTE_EN), small_style),
            Paragraph(f'{L("EasyIdea 官网：", "EasyIdea: ")}<a href="{OFFICIAL_SITE}" color="{REPORT_ACCENT}">{OFFICIAL_SITE}</a>', small_style),
        ]

        return story

    room = 34 if not is_latin(title) else 62
    short_title = title if len(title) <= room else title[:room - 1] + "…"

    def draw_page(canvas_obj: Any, doc_obj: Any) -> None:
        canvas_obj.saveState()
        footer_y = 10 * mm
        canvas_obj.setStrokeColor(line)
        canvas_obj.setLineWidth(0.5)
        left_x, right_x = doc_obj.leftMargin + 6, page_w - doc_obj.rightMargin - 6
        canvas_obj.line(left_x, footer_y + 4.5, right_x, footer_y + 4.5)
        canvas_obj.setFont(font_for(report_name() + short_title), 7.2)
        canvas_obj.setFillColor(muted)
        canvas_obj.drawString(left_x, footer_y - 1, f"{report_name()} · {short_title}")
        canvas_obj.drawRightString(right_x, footer_y - 1, L(f"第 {doc_obj.page} 页", f"Page {doc_obj.page}"))
        canvas_obj.restoreState()

    try:
        doc.build(make_story(False), onFirstPage=draw_page, onLaterPages=draw_page)
    except LayoutError:
        doc.build(make_story(True), onFirstPage=draw_page, onLaterPages=draw_page)


def annotated_docx_name(source: Path) -> str:
    return f"{original_stem(source)}.AI-check-comments.docx"


def generate_report(
    scan_path: Path,
    results_path: Path | Iterable[Path],
    out_dir: Path,
    annotate: bool = True,
    *,
    allow_partial: bool = False,
    previous: Path | None = None,
    target: float | None = None,
    chapter_target: float | None = None,
    lang: str = "auto",
    second: Iterable[Path] | None = None,
    second_judge: str = "",
) -> dict[str, Any]:
    """Render HTML/PDF from a scan and the assistant's results (one or several files, or a folder).

    Every chunk needs a result: otherwise skipped chunks would silently lower the overall rate.
    ``allow_partial`` reports over the judged text instead, with a banner saying so.
    ``target`` / ``chapter_target`` (0-1) add the gap to the user's target and a revision order.
    ``lang``: zh, en, or auto = the language of the assistant's reasons (without reasons, of the paper).
    ``second``: results files, saved chat replies or a folder of them from another AI; adds ``secondOpinion`` (see
    second_opinion.py) and changes no rate. ``second_judge`` names that AI when its answer does not.
    """
    scan = load_json(scan_path)
    paths = [Path(results_path)] if isinstance(results_path, (str, Path)) else [Path(path) for path in results_path]
    results, duplicates = merge_results(paths)
    cover = coverage(scan, results)
    if not cover["complete"] and not allow_partial:
        raise IncompleteResults(cover)
    with using(report_language(lang, results, scan)):
        return _write_report(scan, results, duplicates, cover, paths, out_dir, annotate, previous, target, chapter_target, [Path(path) for path in second or []], second_judge)


def report_language(lang: str | None, results: list[Result], scan: dict[str, Any]) -> str:
    return pick(lang, [result.reason for result in results], scan, detect_lang)


def _write_report(scan: dict[str, Any], results: list[Result], duplicates: list[str], cover: dict[str, Any], paths: list[Path], out_dir: Path,
                  annotate: bool, previous: Path | None, target: float | None, chapter_target: float | None, second: list[Path], second_judge: str) -> dict[str, Any]:
    rows = get_report_rows(scan, results)
    summary = calculate_summary(scan, rows, results, cover)
    summary["createdAt"] = datetime.now().astimezone().isoformat(timespec="seconds")
    summary["reportLanguage"] = language()
    judges = results_judges(paths)
    if judges:
        summary["judge"] = " / ".join(judges)
    summary["judgmentWarnings"] = judgment_warnings(scan, results)
    if scan.get("ownWriting"):
        summary["ownWriting"] = scan["ownWriting"]
    if target is not None or chapter_target is not None:
        summary.update(target_plan(rows, summary, target, chapter_target))
    if duplicates:
        summary["duplicateChunkIds"] = duplicates
    if previous is not None:
        summary["delta"] = delta_summary(load_json(Path(previous)), summary)
    second_results: dict[str, Result] | None = None
    if second:
        from second_opinion import add_second_opinion

        second_results = add_second_opinion(scan, results, judges, rows, summary, second, results_files(paths), second_judge, out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    html_path = out_dir / f"AI-check-EasyIdea-AI-rate-report-{timestamp}.html"
    pdf_path = out_dir / f"AI-check-EasyIdea-AI-rate-report-{timestamp}.pdf"
    summary_path = out_dir / f"AI-check-EasyIdea-AI-rate-summary-{timestamp}.json"

    html_path.write_text(render_html(scan, rows, summary), encoding="utf-8", newline="\n")
    pdf_error = ""
    try:
        render_pdf(pdf_path, scan, rows, summary)
    except Exception as exc:
        pdf_error = str(exc)
        pdf_path = Path("")

    annotated_path, annotate_error, comment_count = "", "", 0
    source = Path(str(scan.get("sourcePath") or ""))
    if annotate and str(scan.get("sourceFormat") or "") == "docx" and source.is_file():
        try:
            from docx_annotate import annotate_docx

            annotated = annotate_docx(source, scan, results, out_dir / annotated_docx_name(source), second=second_results, second_judge=(summary.get("secondOpinion") or {}).get("judges", {}).get("second", ""))
            annotated_path, comment_count = annotated["annotatedPath"], annotated["commentCount"]
        except Exception as exc:
            annotate_error = str(exc)

    output = {
        **summary,
        "annotatedDocxPath": annotated_path,
        "annotatedComments": comment_count,
        "annotateError": annotate_error,
        "htmlPath": str(html_path.resolve()),
        "pdfPath": str(pdf_path.resolve()) if str(pdf_path) else "",
        "pdfError": pdf_error,
        "reportPath": str(pdf_path.resolve()) if str(pdf_path) else str(html_path.resolve()),
        "easyIdea": OFFICIAL_SITE,
    }
    write_json(summary_path, output)
    output["summaryPath"] = str(summary_path.resolve())
    return output


CITATION_COUNT_RE = EVIDENCE_MARKER_PATTERNS[0][1]


def scan_stats(scan: dict[str, Any]) -> dict[str, Any]:
    chunks = scan.get("chunks", [])
    signals: dict[str, int] = {}
    for chunk in chunks:
        for signal in (chunk.get("traceFeatures") or {}).get("riskSignals") or []:
            signals[str(signal)] = signals.get(str(signal), 0) + 1
    densities = [float((chunk.get("traceFeatures") or {}).get("connectorDensity") or 0) for chunk in chunks]
    return {
        "chunks": len(chunks),
        "totalChars": int(scan.get("totalChars") or 0),
        "riskSignalTotal": sum(signals.values()),
        "riskSignals": signals,
        "uniformRhythmChunks": sum(1 for chunk in chunks if (chunk.get("traceFeatures") or {}).get("uniformSentenceRhythm")),
        "meanConnectorDensity": round(sum(densities) / len(densities), 3) if densities else 0.0,
        "citationMarks": sum(len(CITATION_COUNT_RE.findall(str(chunk.get("text") or ""))) for chunk in chunks),
        "internalRepetition": len(scan.get("internalRepetition") or []),
    }


def compare_scans(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Deterministic before/after self-check for a revision. Not a detector score."""
    old, new = scan_stats(before), scan_stats(after)
    labels = sorted(set(old["riskSignals"]) | set(new["riskSignals"]))
    changes = [
        {"signal": label, "before": old["riskSignals"].get(label, 0), "after": new["riskSignals"].get(label, 0)}
        for label in labels
        if old["riskSignals"].get(label, 0) != new["riskSignals"].get(label, 0)
    ]
    changes.sort(key=lambda item: item["after"] - item["before"])
    warnings: list[str] = []
    if new["uniformRhythmChunks"] > old["uniformRhythmChunks"]:
        warnings.append("改写后句式均匀的片段变多：改写可能把文字改得更“顺”，反而更像模板。")
    if new["riskSignalTotal"] > old["riskSignalTotal"]:
        warnings.append("改写后风险信号总数增加，请检查新引入的套话或连接词。")
    if new["citationMarks"] < old["citationMarks"]:
        warnings.append(f"引用标记从 {old['citationMarks']} 个减少到 {new['citationMarks']} 个，请确认没有丢失引用。")
    if old["totalChars"] and new["totalChars"] < old["totalChars"] * 0.85:
        warnings.append("正文字数减少超过 15%，请确认没有删掉实质内容。")
    if new["internalRepetition"] > old["internalRepetition"]:
        warnings.append("前后重复表述变多。")
    return {
        "before": {key: value for key, value in old.items() if key != "riskSignals"} | {"sourcePath": (before.get("convertedFrom") or before).get("path") or before.get("sourcePath")},
        "after": {key: value for key, value in new.items() if key != "riskSignals"} | {"sourcePath": (after.get("convertedFrom") or after).get("path") or after.get("sourcePath")},
        "signalChanges": changes,
        "warnings": warnings,
        "note": "脚本信号对比，仅用于检查改写是否真正去掉了模板化写法；不是任何检测平台的分数。",
    }


def load_or_scan(path: Path, include_tables: bool = False) -> dict[str, Any]:
    if path.suffix.lower() == ".json":
        return load_json(path)
    if not is_legacy(path):
        return scan_docx(path, include_tables=include_tables)
    with tempfile.TemporaryDirectory(prefix="ai-check-") as folder:  # only the signals are compared: leave no copy behind
        return scan_docx(path, include_tables=include_tables, convert_dir=Path(folder))


def command_compare(args: argparse.Namespace) -> int:
    output = compare_scans(load_or_scan(Path(args.before), args.include_tables), load_or_scan(Path(args.after), args.include_tables))
    if args.out:
        write_json(Path(args.out), output)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def split_packs(scan: dict[str, Any], pack_chars: int, only_changed: bool = False) -> list[list[dict[str, Any]]]:
    """The passages in packs of about ``pack_chars`` characters, broken at chapter boundaries where possible."""
    chunks = list(scan.get("chunks", []))
    if only_changed:
        changed = set((scan.get("recheck") or {}).get("changedChunkIds") or [])
        if not scan.get("recheck"):
            raise ValueError("--only-changed needs a scan made with --previous")
        chunks = [chunk for chunk in chunks if chunk.get("chunkId") in changed]
    packs: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    size = 0
    for chunk in chunks:
        chars = int(chunk.get("charCount") or 0)
        new_chapter = current and chapter_label(chunk) != chapter_label(current[-1])
        if current and (size + chars > pack_chars or (new_chapter and size >= pack_chars * 0.5)):
            packs.append(current)
            current, size = [], 0
        current.append(chunk)
        size += chars
    if current:
        packs.append(current)
    return packs


def write_sheets(scan: dict[str, Any], out_dir: Path, pack_chars: int = 12000, only_changed: bool = False) -> dict[str, Any]:
    """Judging packs for long papers: judge-NN.md to read, results-NN.json skeletons to fill.

    A skeleton entry left at ``aigcValue: null`` counts as not judged, so `report` refuses to run until
    every chunk has a value.
    """
    packs = split_packs(scan, pack_chars, only_changed)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for number, pack in enumerate(packs, start=1):
        md_path = out_dir / f"judge-{number:02d}.md"
        json_path = out_dir / f"results-{number:02d}.json"
        lines = [
            f"# 判断包 {number:02d} / Judging pack {number:02d}",
            "",
            f"{pack[0]['chunkId']} – {pack[-1]['chunkId']}，{len(pack)} 段，{sum(int(c.get('charCount') or 0) for c in pack)} 字。",
            f"每段都要在 {json_path.name} 里填 aigcValue（0–1，低值也要填）、verdict、sensitivity、reason、signals。",
            "",
        ]
        if scan.get("ownWriting"):
            from own_writing import sheet_header, sheet_lines

            lines += sheet_header(scan)
        for chunk in pack:
            features = chunk.get("traceFeatures") or {}
            where = " › ".join(chunk.get("sectionPath") or []) or section_label(chunk)
            lines.append(f"## {chunk['chunkId']} · {where} · {chunk.get('sectionRole', 'other')} · {chunk.get('lang', 'zh')}")
            if features.get("riskSignals"):
                lines.append(f"- 风险信号：{'、'.join(features['riskSignals'])}")
            examples = list((features.get("signalExamples") or {}).items())[:6]
            if examples:
                lines.append("- 命中片段：" + "；".join(f"{label}「{excerpt}」" for label, excerpt in examples))
            if features.get("mitigatingSignals"):
                lines.append(f"- 缓和信号：{'、'.join(features['mitigatingSignals'])}")
            if features.get("contextNotes"):
                lines.append(f"- 上下文提示：{'、'.join(features['contextNotes'])}")
            if chunk.get("ownWriting"):
                lines += sheet_lines(chunk, scan)
            if chunk.get("previousValue") is not None:
                lines.append(f"- 上次判断（仅供参考）：{chunk['previousValue']}")
            lines += ["", str(chunk.get("text") or ""), ""]
        md_path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
        skeleton = [
            {"chunkId": chunk["chunkId"], "aigcValue": None, "verdict": "", "sensitivity": "", "reason": "", "signals": []}
            for chunk in pack
        ]
        write_json(json_path, {"results": skeleton})
        written.append({"pack": str(md_path.resolve()), "results": str(json_path.resolve()), "chunks": len(pack), "chars": sum(int(c.get("charCount") or 0) for c in pack)})
    return {"outDir": str(out_dir.resolve()), "packs": written, "chunks": sum(len(pack) for pack in packs)}


def command_scan(args: argparse.Namespace) -> int:
    source = Path(args.docx)
    previous = load_json(Path(args.previous)) if args.previous else None
    previous_results = load_json(Path(args.previous_results)) if args.previous_results else None
    if args.previous_results and not args.previous:
        raise ValueError("--previous-results needs --previous (the earlier scan JSON)")
    data = scan_docx(
        source,
        title=args.title,
        author=args.author,
        max_chars=args.max_chars,
        include_tables=args.include_tables,
        include_appendix=args.include_appendix,
        only_sections=args.only_section,
        exclude_sections=args.exclude_section,
        previous=previous,
        previous_results=previous_results,
        convert_dir=Path(args.out).resolve().parent if args.out else None,
        own_writing=[Path(path) for path in args.own_writing or []],
    )
    carried_path = ""
    recheck = data.get("recheck")
    if recheck is not None:
        carried = recheck.pop("carriedResults")
        if args.out and carried:
            out = Path(args.out)
            carried_file = out.with_name(f"{out.stem}.carried-results.json")
            write_json(carried_file, {"results": carried, "carriedFrom": str(Path(args.previous_results).resolve()) if args.previous_results else ""})
            carried_path = str(carried_file.resolve())
            recheck["carriedResultsPath"] = carried_path
    if args.out:
        write_json(Path(args.out), data)
    brief: dict[str, Any] = {
        "scanPath": str(Path(args.out).resolve()) if args.out else "",
        "chunks": len(data["chunks"]),
        "totalChars": data["totalChars"],
        "internalRepetition": len(data["internalRepetition"]),
        "generationResidue": len(data["generationResidue"]),
        "skipped": [f"{item['label']}: {item['paragraphs']} 段 / {item['chars']} 字" for item in data.get("skipped", []) if item["kind"] != "short"],
    }
    if data.get("structureWarnings"):
        brief["structureWarnings"] = [item["message"] for item in data["structureWarnings"]]
    if data.get("convertedFrom"):
        brief["sourcePath"] = data["sourcePath"]
    for key in ("convertedFrom", "includedFiles", "missingIncludes", "extraction"):
        if data.get(key):
            brief[key] = data[key]
    if data.get("ownWriting"):
        from own_writing import brief as own_writing_brief

        brief["ownWriting"] = own_writing_brief(data["ownWriting"])
        for warning in brief["ownWriting"].get("warnings", []):
            print(f"AI-check own writing: {warning}", file=sys.stderr)
    if recheck is not None:
        brief["carriedChunks"] = recheck["carriedChunks"]
        brief["changedChunkIds"] = recheck["changedChunkIds"]
        if carried_path:
            brief["carriedResultsPath"] = carried_path
    print(json.dumps(data if not args.out else brief, ensure_ascii=False, indent=2))
    return 0


def command_report(args: argparse.Namespace) -> int:
    try:
        output = generate_report(
            Path(args.scan_json),
            [Path(path) for path in args.results_json],
            Path(args.out_dir),
            annotate=not args.no_annotate,
            allow_partial=args.allow_partial,
            previous=Path(args.previous) if args.previous else None,
            target=parse_rate(args.target, "target"),
            chapter_target=parse_rate(args.chapter_target, "chapter-target"),
            lang=args.lang,
            second=[Path(path) for path in args.second or []],
            second_judge=args.second_judge or "",
        )
    except IncompleteResults as exc:
        print(f"AI-check: {exc}", file=sys.stderr)
        print(json.dumps({"error": "incomplete-results", "coverage": exc.coverage}, ensure_ascii=False, indent=2))
        return 2
    for warning in output.get("judgmentWarnings") or []:
        print(f"AI-check judgment warning ({warning['kind']}): {warning['message']}", file=sys.stderr)
    # chunkValues (one entry per chunk, only read by a later --previous run) stays in the summary file.
    brief = {key: value for key, value in output.items() if key != "chunkValues"}
    if output.get("secondOpinion"):
        for message in output["secondOpinion"].get("warnings") or []:
            print(f"AI-check second opinion: {message}", file=sys.stderr)
        listed = output["secondOpinion"]["disagreements"]
        brief["secondOpinion"] = {**output["secondOpinion"], "disagreements": listed[:10], "disagreementCount": len(listed)}
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    return 0


def command_sheet(args: argparse.Namespace) -> int:
    scan = load_json(Path(args.scan_json))
    if args.for_chat:
        from chat_judge import write_chat_packs

        output = write_chat_packs(scan, Path(args.out_dir), args.pack_chars, only_changed=args.only_changed, lang=args.lang)
    else:
        output = write_sheets(scan, Path(args.out_dir), pack_chars=args.pack_chars or 12000, only_changed=args.only_changed)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def command_annotate(args: argparse.Namespace) -> int:
    from docx_annotate import annotate_docx

    scan = load_json(Path(args.scan_json))
    source = Path(args.source or str(scan.get("sourcePath") or ""))
    output = Path(args.out) if args.out else source.with_name(annotated_docx_name(source))
    results = normalize_results(load_json(Path(args.results_json)))
    second: dict[str, Any] = {}
    if args.second:
        from chat_judge import read_replies

        second = read_replies([Path(path) for path in args.second], scan, [Path(args.results_json)], args.second_judge or "")
    with using(report_language(args.lang, results, scan)):
        result = annotate_docx(source, scan, results, output, second={item.chunkId: item for item in second["results"]} if second else None, second_judge=" / ".join(second.get("judges") or []))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def command_features(args: argparse.Namespace) -> int:
    text = args.text
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    print(json.dumps(asdict(scan_trace_features(text)), ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI-check deterministic DOCX scanner and report generator")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="read DOCX/DOC/WPS/RTF/ODT/Markdown/LaTeX/TXT/PDF and write chunk/traceFeatures JSON")
    scan.add_argument("docx", help="source .docx, .doc, .wps, .rtf, .odt, .md, .tex, .txt or .pdf path (old formats are converted next to --out first)")
    scan.add_argument("--out", help="output scan JSON path")
    scan.add_argument("--title", help="override document title")
    scan.add_argument("--author", help="override author")
    scan.add_argument("--max-chars", type=int, default=MAX_CHARS_PER_CHUNK, help="maximum Chinese-aware chars per chunk")
    scan.add_argument("--include-tables", action="store_true", help="also scan text inside tables (skipped by default)")
    scan.add_argument("--include-appendix", action="store_true", help="judge appendices as body text (skipped by default)")
    scan.add_argument("--only-section", action="append", metavar="REGEX", help="only chunks whose chapter › section path matches (repeatable)")
    scan.add_argument("--exclude-section", action="append", metavar="REGEX", help="leave out chunks whose chapter › section path matches (repeatable)")
    scan.add_argument("--previous", metavar="SCAN_JSON", help="re-check: the scan JSON of the earlier version")
    scan.add_argument("--previous-results", metavar="RESULTS_JSON", help="re-check: results of the earlier version; unchanged chunks keep them")
    scan.add_argument("--own-writing", action="extend", nargs="+", metavar="PATH", help="papers, theses or reports (files or folders) the same author wrote earlier without AI: shows which signals are the author's habit")
    scan.set_defaults(func=command_scan)

    report = sub.add_parser("report", help="render HTML/PDF report from scan JSON and assistant results JSON")
    report.add_argument("scan_json", help="scan JSON path")
    report.add_argument("results_json", nargs="+", help="results JSON file(s) or a folder of results-NN.json; a later file wins")
    report.add_argument("--out-dir", required=True, help="output directory")
    report.add_argument("--no-annotate", action="store_true", help="DOCX: do not write the copy with one Word comment per flagged passage")
    report.add_argument("--allow-partial", action="store_true", help="report even if some chunks have no result (rate over judged text, with a banner)")
    report.add_argument("--previous", metavar="SUMMARY_JSON", help="summary JSON of an earlier self-check: adds a comparison block")
    report.add_argument("--target", metavar="RATE", help="target reference AI rate (0.2 or 20): adds the gap and a revision order")
    report.add_argument("--chapter-target", metavar="RATE", help="target rate for every chapter (0.3 or 30)")
    report.add_argument("--lang", choices=("auto", "zh", "en"), default="auto", help="report language; auto (default) follows the language of the reasons in the results")
    report.add_argument("--second", action="extend", nargs="+", metavar="PATH", help="second opinion: results JSON or saved chat replies of another AI (files or a folder); compares the two, the AI rate stays the first one's")
    report.add_argument("--second-judge", metavar="NAME", help="name of the second AI, when its answer does not say it or says it wrongly")
    report.set_defaults(func=command_report)

    sheet = sub.add_parser("sheet", help="split a long paper into judging packs (judge-NN.md + results-NN.json skeletons)")
    sheet.add_argument("scan_json", help="scan JSON path")
    sheet.add_argument("--out-dir", required=True, help="folder for the packs")
    sheet.add_argument("--pack-chars", type=int, help="characters per pack (default 12000; with --for-chat 5000 Chinese or 9000 English)")
    sheet.add_argument("--only-changed", action="store_true", help="re-check: only chunks changed since the --previous scan")
    sheet.add_argument("--for-chat", action="store_true", help="self-contained packs chat-NN.txt for a second AI, also in a chat website (rules, passages, answer form)")
    sheet.add_argument("--lang", choices=("auto", "zh", "en"), default="auto", help="--for-chat: language of the rules and of the reasons asked for; auto (default) is the language of the paper")
    sheet.set_defaults(func=command_sheet)

    annotate = sub.add_parser("annotate", help="DOCX: write a copy with one Word comment (批注) per flagged passage")
    annotate.add_argument("scan_json", help="scan JSON path")
    annotate.add_argument("results_json", help="assistant-provided results JSON path")
    annotate.add_argument("--out", help="output .docx (default: <source>.AI-check-comments.docx next to the source)")
    annotate.add_argument("--source", help="source .docx (default: sourcePath in the scan JSON)")
    annotate.add_argument("--lang", choices=("auto", "zh", "en"), default="auto", help="report language; auto (default) follows the language of the reasons in the results")
    annotate.add_argument("--second", action="extend", nargs="+", metavar="PATH", help="second opinion: the comments also give the value of another AI (same files as for report)")
    annotate.add_argument("--second-judge", metavar="NAME", help="name of the second AI")
    annotate.set_defaults(func=command_annotate)

    compare = sub.add_parser("compare", help="compare deterministic signals before and after a revision")
    compare.add_argument("before", help="original document or its scan JSON")
    compare.add_argument("after", help="revised document or its scan JSON")
    compare.add_argument("--out", help="write comparison JSON")
    compare.add_argument("--include-tables", action="store_true")
    compare.set_defaults(func=command_compare)

    features = sub.add_parser("features", help="scan deterministic trace features for text")
    features.add_argument("text", nargs="?", default="", help="text to scan")
    features.add_argument("--file", help="UTF-8 text file to scan")
    features.set_defaults(func=command_features)

    return parser


def use_utf8_output() -> None:
    """JSON and help text contain Chinese; never crash on a cp1252/cp437 console or pipe."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):  # pragma: no cover - replaced or detached streams
            pass


def main(argv: list[str] | None = None) -> int:
    use_utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"AI-check error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
