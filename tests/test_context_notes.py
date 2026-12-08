from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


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


def notes(text, title=None):
    return ai_check.scan_trace_features(text, section_title=title).contextNotes


def test_thesis_roadmap_is_explained_not_penalized():
    text = "本文共分为五章。第一章为绪论；第二章介绍相关理论；第三章提出识别方法；第四章给出实验结果；第五章总结全文。"
    features = ai_check.scan_trace_features(text, section_title="1.4 论文组织结构")
    assert "论文结构说明" in features.contextNotes
    assert not any("节奏" in signal for signal in features.riskSignals)


def test_concrete_steps_are_a_procedure_not_template_wording():
    text = "首先，对原始音频进行分帧加窗处理，帧长为 25 ms；其次，提取 64 维对数梅尔谱特征；最后，将特征输入原型网络，学习率设为 0.001。"
    assert "步骤描述" in notes(text)


def test_vague_sequence_words_get_no_step_note():
    text = "首先，本文分析了问题的重要意义。其次，本文提出了一种新的思路。最后，本文总结了研究的价值。"
    assert "步骤描述" not in notes(text)


def test_symbol_definitions():
    text = "其中，x 表示输入信号，y 表示输出标签，W 为权重矩阵，b 为偏置项，σ 表示激活函数。"
    assert "符号说明" in notes(text)


def test_quotation_heavy_paragraph():
    text = "受访者表示：“系统操作很方便，查找数据比以前快多了。”另一位受访者说：“希望以后能支持手机端查看和导出报表功能。”"
    assert "引文占比高" in notes(text)


def test_chapter_summary_title():
    assert "本章小结" in notes("本章介绍了原型网络的结构和训练过程，并给出了实验设置。", title="3.5 本章小结")
    assert "本章小结" not in notes("本章介绍了原型网络的结构和训练过程，并给出了实验设置。", title="3.5 训练过程")


def test_plain_paragraph_has_no_notes():
    assert notes("水声目标识别是声呐系统的核心任务之一，传统方法依赖人工特征，泛化能力有限。") == []
