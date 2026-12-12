from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest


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
ai_batch = load_module("ai_batch", ROOT / "ai-check" / "scripts" / "ai_batch.py")


def risks(text, role=None):
    return ai_check.scan_trace_features(text, None, role).riskSignals


# --- sentence splitting -------------------------------------------------------


def test_abbreviations_do_not_end_sentences():
    text = (
        "As shown in Fig. 3, the model converges quickly. Smith et al. (2020) reported a similar trend in Eq. 4 of their work. "
        "The data set No. 2 contains 500 samples, i.e. 50 per class. We compare A vs. B in Tab. 2 and Sec. 4."
    )
    sentences = ai_check.split_sentences(text)
    assert len(sentences) == 4
    assert sentences[1].startswith("Smith et al. (2020)")
    # chunking keeps the plain split, so chunk text and textHash stay as in 0.5
    assert ai_check.split_paragraph(text, 60)[0] == "As shown in Fig. 3, the model converges quickly. Smith et al."


# --- new risk signals ---------------------------------------------------------


@pytest.mark.parametrize(
    "text, signal",
    [
        ("为什么这种方法有效？这是因为它利用了上下文信息。", "模板表达:设问自答"),
        ("数据从哪里来？答案是：从现场采集。", "模板表达:设问自答"),
        ("Why does this work? The answer is that the encoder sees more context.", "模板表达:设问自答"),
        ("问题的关键在于：样本量不足。", "模板表达:冒号揭示句"),
        ("The key insight is simple: models memorize.", "模板表达:冒号揭示句"),
        ("该系统上线后运行稳定，充分彰显了数字化转型的重要性。", "模板表达:意义拔高尾句"),
        ("We retrained the model on the new corpus, highlighting the need for curated data.", "模板表达:意义拔高尾句"),
        ("The model does not merely memorize; it generalizes to new data.", "模板表达:否定递进句"),
        ("Crucially, the model adapts. Importantly, it scales. The rest is detail.", "句首评价副词"),
        ("理解其底层逻辑是关键。本质上，这是一个优化问题。", "泛化套话:深层逻辑流行语"),
    ],
)
def test_new_signals_fire(text, signal):
    assert signal in risks(text)


@pytest.mark.parametrize(
    "text",
    [
        "本文拟回答以下问题：数据从哪里来？如何清洗？模型如何评估？",
        "实验在北京、上海、广州三地进行，共采集 1200 份问卷[3]。",
        "The accuracy rose to 91.2%, suggesting that the encoder helps. Taken together, these results are consistent with [4].",
        "Notably, the error rate fell to 3.1% on the held-out set.",
        "We do not just report accuracy, but also calibration error (ECE = 0.04).",
    ],
)
def test_control_sentences_stay_quiet(text):
    assert risks(text) == []


METHODS = (
    "本研究采用的方法首先对原始数据进行清洗，然后构建特征，再利用模型进行训练和评估。在数据清洗环节，我们去除了异常值和缺失值，"
    "并对文本进行了规范化处理。在特征构建环节，我们综合考虑了多种因素，力求反映研究对象的特点。在模型训练环节，我们选择了合适的参数，"
    "并通过反复实验确定了最优配置。整个流程设计合理，能够支撑后续分析，也便于其他研究者在类似场景中参照使用。我们对每个环节都进行了仔细检查，确保流程规范，便于复现和推广应用。"
)


def test_missing_specifics_only_in_long_methods_results_or_discussion():
    assert "缺少具体信息" in risks(METHODS, "methods")
    assert "缺少具体信息" not in risks(METHODS, "introduction")
    assert "缺少具体信息" not in risks(METHODS)
    assert "缺少具体信息" not in risks(METHODS.replace("合适的参数", "学习率为 0.001 的参数"), "methods")
    assert "缺少具体信息" not in risks(METHODS.replace("合适的参数", "合适的参数[12]"), "methods")
    assert "缺少具体信息" not in risks(METHODS[:120], "methods")


def test_scan_passes_the_section_role_and_allows_twelve_signals(tmp_path):
    source = tmp_path / "paper.md"
    source.write_text("# 第三章 研究方法\n\n" + METHODS + "\n", encoding="utf-8")
    chunk = ai_check.scan_docx(source)["chunks"][0]
    assert chunk["sectionRole"] == "methods"
    assert "缺少具体信息" in chunk["traceFeatures"]["riskSignals"]

    crowded = (
        "随着人工智能的快速发展，在数字化浪潮背景下，综上所述，由此可见，值得注意的是，不可否认，毋庸置疑，显而易见，众所周知，不言而喻。"
        "首先要赋能，其次要助力，最后要深度融合。一是抓手，二是提质增效，三是全链条。为什么？这是因为底层逻辑变了。"
    )
    assert len(risks(crowded)) > 8
    assert len(risks(crowded)) <= ai_check.RISK_SIGNAL_LIMIT


# --- target and revision plan --------------------------------------------------


FILLER = "本段讨论实验设计中的一个具体问题，" * 6


def target_scan(tmp_path):
    values = [0.9, 0.8, 0.6, 0.5, 0.4, 0.1, 0.1, 0.1, 0.1, 0.1]
    chunks = []
    for index, _value in enumerate(values, start=1):
        text = f"第{index:02d}段" + FILLER[:95] + "。"
        assert ai_check.count_chars(text) == 100
        chunks.append(
            {
                "chunkId": f"chunk-{index:04d}",
                "sectionType": "body",
                "sectionTitle": None,
                "chapterTitle": "第一章 绪论" if index <= 5 else "第二章 方法",
                "sectionPath": [],
                "text": text,
                "charCount": 100,
                "importance": "medium",
                "traceFeatures": {"riskSignals": [], "mitigatingSignals": []},
                "textHash": f"h{index}",
            }
        )
    scan_path = tmp_path / "scan.json"
    ai_check.write_json(scan_path, {"documentTitle": "t", "totalChars": 1000, "chunks": chunks})
    results = tmp_path / "results.json"
    ai_check.write_json(
        results,
        {
            "judge": "Model A",
            "results": [
                {"chunkId": f"chunk-{i:04d}", "aigcValue": v, "verdict": "ai" if v >= 0.45 else "human", "reason": "测试", "signals": ["模板表达", "泛化套话"]}
                for i, v in enumerate(values, start=1)
            ],
        },
    )
    return scan_path, results


def test_revision_plan_reaches_the_target(tmp_path):
    scan_path, results = target_scan(tmp_path)
    report = ai_check.generate_report(scan_path, results, tmp_path / "out", annotate=False, target=0.20)
    assert report["aiRate"] == pytest.approx(0.32)
    assert report["target"]["met"] is False
    assert report["target"]["excessRate"] == pytest.approx(0.12)
    plan = report["revisionPlan"]
    assert [item["chunkId"] for item in plan] == ["chunk-0001", "chunk-0002"]
    assert [item["rateAfter"] for item in plan] == [0.23, 0.15]
    assert report["judge"] == "Model A"
    page = Path(report["htmlPath"]).read_text(encoding="utf-8")
    assert "达标差距与优先修改清单" in page and "判断模型：Model A" in page

    met = ai_check.generate_report(scan_path, results, tmp_path / "out2", annotate=False, target=0.35)
    assert met["target"]["met"] is True and met["revisionPlan"] == []


def test_chapter_target_adds_chunks_of_the_chapter_over_target(tmp_path):
    scan_path, results = target_scan(tmp_path)
    report = ai_check.generate_report(scan_path, results, tmp_path / "out", annotate=False, chapter_target=0.5)
    # 第一章: (90 + 80 + 60 + 50 + 40) / 500 = 0.64 > 0.5; 第二章 has no flagged text
    over = report["target"]["chaptersOverTarget"]
    assert [item["chapter"] for item in over] == ["第一章 绪论"]
    assert [item["chunkId"] for item in report["revisionPlan"]] == ["chunk-0001"]
    assert report["revisionPlan"][0]["for"] == "chapter"


def test_target_accepts_percentages_and_rejects_nonsense():
    assert ai_check.parse_rate("20") == pytest.approx(0.2)
    assert ai_check.parse_rate("20%") == pytest.approx(0.2)
    assert ai_check.parse_rate(0.15) == pytest.approx(0.15)
    assert ai_check.parse_rate(None) is None
    with pytest.raises(ValueError):
        ai_check.parse_rate("abc")
    with pytest.raises(ValueError):
        ai_check.parse_rate("150")


def test_cli_report_with_target(tmp_path, capsys):
    scan_path, results = target_scan(tmp_path)
    code = ai_check.main(["report", str(scan_path), str(results), "--out-dir", str(tmp_path / "cli"), "--no-annotate", "--target", "20"])
    assert code == 0
    output = json.loads(capsys.readouterr().out)
    assert len(output["revisionPlan"]) == 2


# --- judgment warnings and judge -------------------------------------------------


def test_judgment_warnings():
    chunks = [
        {"chunkId": f"c{i}", "traceFeatures": {"riskSignals": [], "mitigatingSignals": ["具体证据:引用编号", "具体证据:实验指标", "领域方法细节"]}}
        for i in range(12)
    ]
    R = ai_check.Result
    results = [R(f"c{i}", "medium", 0.2, "human", "具体", []) for i in range(12)]
    results[0] = R("c0", "medium", 0.8, "ai", "", ["模板表达"])
    results[1] = R("c1", "medium", 0.6, "human", "理由", ["a", "b"])
    kinds = {warning["kind"]: warning for warning in ai_check.judgment_warnings({"chunks": chunks}, results)}
    assert kinds["high_value_few_signals"]["chunkIds"] == ["c0"]
    assert kinds["high_value_strong_evidence"]["chunkIds"] == ["c0"]
    assert "flat_values" in kinds  # 10 of 12 at 0.2
    assert kinds["verdict_value_mismatch"]["chunkIds"] == ["c1"]

    varied = [R(f"c{i}", "medium", round(0.05 * i, 2), "human" if i < 9 else "suspicious", "具体", []) for i in range(12)]
    assert ai_check.judgment_warnings({"chunks": chunks}, varied) == []


def test_previous_report_with_another_judge_is_noted(tmp_path):
    scan_path, results = target_scan(tmp_path)
    first = ai_check.generate_report(scan_path, results, tmp_path / "a", annotate=False)
    payload = json.loads(results.read_text(encoding="utf-8"))
    payload["judge"] = "Model B"
    results.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    second = ai_check.generate_report(scan_path, results, tmp_path / "b", annotate=False, previous=Path(first["summaryPath"]))
    assert second["delta"]["judgeChanged"] is True
    assert "Model A → Model B" in second["delta"]["note"]


# --- batch -----------------------------------------------------------------------


def test_batch_report_target_column(tmp_path):
    folder = tmp_path / "papers"
    folder.mkdir()
    (folder / "a.md").write_text((FIXTURES / "thesis.md").read_text(encoding="utf-8"), encoding="utf-8")
    out = tmp_path / "batch"
    manifest = ai_batch.batch_scan(folder, out)
    entry = manifest["documents"][0]
    scan = json.loads(Path(entry["scanPath"]).read_text(encoding="utf-8"))
    ai_check.write_json(
        Path(entry["resultsPath"]),
        {"results": [{"chunkId": c["chunkId"], "aigcValue": 0.8, "verdict": "ai", "reason": "模板", "signals": ["a", "b"]} for c in scan["chunks"]]},
    )
    summary = ai_batch.batch_report(out, annotate=False, rate_target=0.2)
    row = summary["rows"][0]
    assert row["targetMet"] is False and row["revisionChunks"] >= 1
    assert summary["meetingTarget"] == 0
    with open(summary["summaryCsv"], encoding="utf-8-sig") as handle:
        header, first = list(csv.reader(handle))[:2]
    assert "达标 / meets target" in header
    assert first[header.index("达标 / meets target")] == "否"
    assert "<th>达标</th>" in Path(summary["summaryHtml"]).read_text(encoding="utf-8")

    plain = ai_batch.batch_report(out, annotate=False)
    with open(plain["summaryCsv"], encoding="utf-8-sig") as handle:
        assert "达标 / meets target" not in next(csv.reader(handle))
