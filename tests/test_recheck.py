from __future__ import annotations

import importlib.util
import json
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

ORIGINAL = "随着海洋开发的快速发展，水声目标识别技术日益凸显其重要作用。本文首先分析了现有方法的不足，其次提出了改进方案，最后通过实验验证了方法的有效性。"
REVISED = "海上风电和航运监测都需要识别水下声源。本文对比了 3 类特征在 ShipsEar 上的表现，并在 5-shot 条件下把准确率从 61.2% 提高到 70.4%。"


def write_versions(tmp_path):
    old = (FIXTURES / "thesis.md").read_text(encoding="utf-8")
    assert ORIGINAL in old
    v1 = tmp_path / "v1.md"
    v2 = tmp_path / "v2.md"
    v1.write_text(old, encoding="utf-8")
    v2.write_text(old.replace(ORIGINAL, REVISED), encoding="utf-8")
    return v1, v2


def judge_all(scan, value_for):
    return {"results": [
        {"chunkId": chunk["chunkId"], "aigcValue": value_for(chunk), "verdict": "suspicious", "sensitivity": "medium", "reason": "测试", "signals": []}
        for chunk in scan["chunks"]
    ]}


def test_unchanged_chunks_carry_over_and_only_edits_need_judging(tmp_path):
    v1, v2 = write_versions(tmp_path)
    scan1 = ai_check.scan_docx(v1)
    results1 = judge_all(scan1, lambda chunk: 0.8 if ORIGINAL in chunk["text"] else 0.2)

    scan2 = ai_check.scan_docx(v2, previous=scan1, previous_results=results1)
    recheck = scan2["recheck"]
    assert recheck["carriedChunks"] == len(scan2["chunks"]) - 1
    assert len(recheck["changedChunkIds"]) == 1
    changed = next(chunk for chunk in scan2["chunks"] if chunk["chunkId"] in recheck["changedChunkIds"])
    assert REVISED in changed["text"]
    assert changed["carried"] is False
    assert "previousValue" not in changed  # rewritten text gets no hint from the old value
    assert all(item["carried"] for item in recheck["carriedResults"])


def test_cli_recheck_writes_carried_results_and_delta(tmp_path, capsys):
    v1, v2 = write_versions(tmp_path)
    scan1_path, scan2_path = tmp_path / "scan1.json", tmp_path / "scan2.json"

    assert ai_check.main(["scan", str(v1), "--out", str(scan1_path)]) == 0
    capsys.readouterr()
    scan1 = json.loads(scan1_path.read_text(encoding="utf-8"))
    results1_path = tmp_path / "results1.json"
    ai_check.write_json(results1_path, judge_all(scan1, lambda chunk: 0.8 if ORIGINAL in chunk["text"] else 0.2))
    first = ai_check.generate_report(scan1_path, results1_path, tmp_path / "report1", annotate=False)

    code = ai_check.main(["scan", str(v2), "--out", str(scan2_path), "--previous", str(scan1_path), "--previous-results", str(results1_path)])
    assert code == 0
    brief = json.loads(capsys.readouterr().out)
    carried_path = Path(brief["carriedResultsPath"])
    assert carried_path.name == "scan2.carried-results.json"
    assert len(brief["changedChunkIds"]) == 1

    # only the edited chunk is judged by hand; the carried file covers the rest
    scan2 = json.loads(scan2_path.read_text(encoding="utf-8"))
    sheets = ai_check.write_sheets(scan2, tmp_path / "sheets", only_changed=True)
    assert sheets["chunks"] == 1
    new_path = tmp_path / "results-new.json"
    ai_check.write_json(new_path, {"results": [
        {"chunkId": brief["changedChunkIds"][0], "aigcValue": 0.15, "verdict": "human", "sensitivity": "medium", "reason": "具体数据", "signals": []}
    ]})
    second = ai_check.generate_report(scan2_path, [carried_path, new_path], tmp_path / "report2", annotate=False, previous=Path(first["summaryPath"]))

    delta = second["delta"]
    assert delta["previousAiRate"] == first["aiRate"]
    assert second["aiRate"] < first["aiRate"]
    assert delta["resolved"] == 1
    assert delta["new"] == 0
    assert delta["rejudgedChunks"] == 1
    assert "不是任何检测平台" in delta["note"]
    html = Path(second["htmlPath"]).read_text(encoding="utf-8")
    assert "上次" in html or "对比" in html


def test_previous_value_hint_for_lightly_edited_chunk(tmp_path):
    v1, _ = write_versions(tmp_path)
    scan1 = ai_check.scan_docx(v1)
    results1 = judge_all(scan1, lambda chunk: 0.66)
    touched = tmp_path / "v3.md"
    # one extra sentence appended to a five-sentence paragraph: most sentences unchanged
    old_paragraph = "本文共分为五章。第一章为绪论，介绍研究背景与意义；第二章介绍相关理论基础；第三章提出基于原型网络的识别方法；第四章给出实验结果与分析；第五章总结全文并展望未来工作。"
    source = v1.read_text(encoding="utf-8")
    assert old_paragraph in source
    touched.write_text(source.replace(old_paragraph, old_paragraph[:-1] + "，并附录给出问卷。"), encoding="utf-8")
    scan3 = ai_check.scan_docx(touched, previous=scan1, previous_results=results1)
    changed = [chunk for chunk in scan3["chunks"] if not chunk["carried"]]
    assert len(changed) == 1
    assert changed[0]["previousValue"] == 0.66  # 5 of 6 sentences unchanged: earlier value shown as a hint
