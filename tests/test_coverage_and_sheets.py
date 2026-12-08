from __future__ import annotations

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


def scan_thesis(tmp_path):
    scan = ai_check.scan_docx(FIXTURES / "thesis.md")
    scan_path = tmp_path / "scan.json"
    ai_check.write_json(scan_path, scan)
    return scan, scan_path


def results_file(path, entries):
    ai_check.write_json(path, {"results": entries})
    return path


def entry(chunk_id, value, verdict="human"):
    return {"chunkId": chunk_id, "aigcValue": value, "verdict": verdict, "sensitivity": "medium", "reason": "测试", "signals": []}


def test_report_refuses_missing_chunks(tmp_path):
    scan, scan_path = scan_thesis(tmp_path)
    first = scan["chunks"][0]["chunkId"]
    partial = results_file(tmp_path / "results.json", [entry(first, 0.7, "suspicious")])

    with pytest.raises(ai_check.IncompleteResults) as caught:
        ai_check.generate_report(scan_path, partial, tmp_path / "report", annotate=False)
    cover = caught.value.coverage
    assert not cover["complete"]
    assert cover["judged"] == 1
    assert len(cover["missingChunkIds"]) == len(scan["chunks"]) - 1
    assert "--allow-partial" in str(caught.value)

    # the CLI exits 2 with the coverage as JSON instead of a too-low rate
    code = ai_check.main(["report", str(scan_path), str(partial), "--out-dir", str(tmp_path / "cli")])
    assert code == 2


def test_allow_partial_reports_over_judged_text_with_banner(tmp_path):
    scan, scan_path = scan_thesis(tmp_path)
    first = scan["chunks"][0]
    partial = results_file(tmp_path / "results.json", [entry(first["chunkId"], 0.7, "suspicious")])

    output = ai_check.generate_report(scan_path, partial, tmp_path / "report", annotate=False, allow_partial=True)
    assert output["coverage"]["complete"] is False
    assert output["totalChars"] == first["charCount"]  # denominator = judged text only
    html = Path(output["htmlPath"]).read_text(encoding="utf-8")
    assert "仅判断了" in html


def test_null_skeleton_values_count_as_not_judged(tmp_path):
    scan, scan_path = scan_thesis(tmp_path)
    entries = [entry(chunk["chunkId"], 0.1) for chunk in scan["chunks"]]
    entries[-1]["aigcValue"] = None
    with pytest.raises(ai_check.IncompleteResults):
        ai_check.generate_report(scan_path, results_file(tmp_path / "r.json", entries), tmp_path / "report", annotate=False)


def test_results_merge_from_several_files_and_folders(tmp_path):
    scan, scan_path = scan_thesis(tmp_path)
    ids = [chunk["chunkId"] for chunk in scan["chunks"]]
    folder = tmp_path / "packs"
    folder.mkdir()
    results_file(folder / "results-01.json", [entry(chunk_id, 0.1) for chunk_id in ids[:2]])
    results_file(folder / "results-02.json", [entry(chunk_id, 0.1) for chunk_id in ids[2:]])
    (folder / "judge-01.md").write_text("# not a results file", encoding="utf-8")

    output = ai_check.generate_report(scan_path, folder, tmp_path / "report", annotate=False)
    assert output["coverage"]["complete"] is True

    override = results_file(tmp_path / "late.json", [entry(ids[0], 0.9, "suspicious")])
    output = ai_check.generate_report(scan_path, [folder, override], tmp_path / "report2", annotate=False)
    assert output["duplicateChunkIds"] == [ids[0]]
    assert any(item["chunkId"] == ids[0] and item["aigcValue"] == 0.9 for item in output["chunkValues"])


def test_sheet_writes_packs_and_skeletons(tmp_path):
    scan, scan_path = scan_thesis(tmp_path)
    out = ai_check.write_sheets(scan, tmp_path / "sheets", pack_chars=200)

    assert out["chunks"] == len(scan["chunks"])
    assert len(out["packs"]) >= 2
    covered = []
    for pack in out["packs"]:
        markdown = Path(pack["pack"]).read_text(encoding="utf-8")
        skeleton = json.loads(Path(pack["results"]).read_text(encoding="utf-8"))["results"]
        assert all(item["aigcValue"] is None for item in skeleton)
        for item in skeleton:
            assert item["chunkId"] in markdown
        covered += [item["chunkId"] for item in skeleton]
    assert covered == [chunk["chunkId"] for chunk in scan["chunks"]]
    assert "上下文提示" in "".join(Path(pack["pack"]).read_text(encoding="utf-8") for pack in out["packs"])

    # skeletons as written are not results yet
    with pytest.raises(ai_check.IncompleteResults):
        ai_check.generate_report(scan_path, tmp_path / "sheets", tmp_path / "report", annotate=False)


def test_sheet_cli(tmp_path, capsys):
    _, scan_path = scan_thesis(tmp_path)
    assert ai_check.main(["sheet", str(scan_path), "--out-dir", str(tmp_path / "s"), "--pack-chars", "100000"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert len(printed["packs"]) == 1
