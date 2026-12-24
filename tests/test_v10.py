"""0.10: .doc / .wps / .rtf / .odt are converted to .docx and scanned."""

import json
import sys
import zipfile
from pathlib import Path

import pytest
from docx import Document

SCRIPTS = Path(__file__).resolve().parents[1] / "ai-check" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ai_batch  # noqa: E402
import ai_check  # noqa: E402
import ai_rewrite_docx  # noqa: E402
import legacy_doc  # noqa: E402

OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600
BODY = "随着电网规模的不断扩大，绝缘子的可靠性对输电线路的安全运行具有重要意义，相关缺陷检测方法得到了广泛研究。" * 3


def write_docx(path, title="第1章 绪论"):
    document = Document()
    document.add_heading(title, 1)
    document.add_heading("1.1 研究背景", 2)
    document.add_paragraph(BODY)
    document.add_paragraph(BODY.replace("电网", "通信网"))
    document.save(str(path))
    return path


def fake_converter(calls=None, fail=""):
    def convert(source, target, timeout):
        if calls is not None:
            calls.append((source.name, source.read_bytes()))
        if fail:
            raise legacy_doc.ConversionError(fail)
        write_docx(target)

    return convert


@pytest.fixture
def word(monkeypatch):
    calls = []
    tools = [("Word", fake_converter(calls))]
    monkeypatch.setattr(legacy_doc, "available_converters", lambda: tools)
    monkeypatch.setattr(ai_batch, "available_converters", lambda: tools)
    return calls


# --- format by content ----------------------------------------------------------------


@pytest.mark.parametrize(
    "name, content, expected",
    [
        ("a.doc", OLE, ".doc"),
        ("a.wps", OLE, ".doc"),
        ("a.doc", b"{\\rtf1\\ansi text}", ".rtf"),
        ("a.doc", b"\xef\xbb\xbf<html><body>x</body></html>", ".html"),
        ("a.doc", b"MIME-Version: 1.0\r\nContent-Type: multipart/related", ".mht"),
        ("a.doc", "纯文本".encode("utf-8"), ".doc"),
        ("a.doc", bytes(range(256)) * 4, ""),
    ],
)
def test_format_is_read_from_the_content(tmp_path, name, content, expected):
    path = tmp_path / name
    path.write_bytes(content)
    assert legacy_doc.real_suffix(path) == expected


def test_odt_and_renamed_docx(tmp_path):
    odt = tmp_path / "a.odt"
    with zipfile.ZipFile(odt, "w") as package:
        package.writestr("mimetype", "application/vnd.oasis.opendocument.text")
    assert legacy_doc.real_suffix(odt) == ".odt"
    renamed = write_docx(tmp_path / "b.docx").rename(tmp_path / "b.wps")
    assert legacy_doc.real_suffix(renamed) == ".docx"
    result = legacy_doc.convert_to_docx(renamed, tmp_path / "out", converters=[])  # needs no converter
    assert result["converter"] == "copy" and Document(result["path"]).paragraphs


# --- conversion -----------------------------------------------------------------------


def test_the_original_is_copied_and_never_handed_to_the_converter(tmp_path):
    source = tmp_path / "论文 初稿.doc"
    source.write_bytes(OLE)
    calls = []
    result = legacy_doc.convert_to_docx(source, tmp_path / "out", converters=[("Word", fake_converter(calls))])
    assert calls == [("source.doc", OLE)]
    assert Path(result["path"]).name == "论文 初稿.converted.docx"
    assert result["converter"] == "Word" and not result["reused"] and not result["lossy"]
    assert source.read_bytes() == OLE
    again = legacy_doc.convert_to_docx(source, tmp_path / "out", converters=[("Word", fake_converter(calls))])
    assert again["reused"] and len(calls) == 1


def test_a_newer_source_is_converted_again(tmp_path):
    import os

    source = tmp_path / "a.doc"
    source.write_bytes(OLE)
    calls = []
    tools = [("Word", fake_converter(calls))]
    target = Path(legacy_doc.convert_to_docx(source, tmp_path, converters=tools)["path"])
    os.utime(target, (1, 1))
    assert not legacy_doc.convert_to_docx(source, tmp_path, converters=tools)["reused"]
    assert len(calls) == 2


def test_the_next_converter_is_tried_and_failures_are_listed(tmp_path):
    source = tmp_path / "a.doc"
    source.write_bytes(OLE)
    good = legacy_doc.convert_to_docx(source, tmp_path / "1", converters=[("Word", fake_converter(fail="boom")), ("LibreOffice", fake_converter())])
    assert good["converter"] == "LibreOffice"
    with pytest.raises(legacy_doc.ConversionError) as error:
        legacy_doc.convert_to_docx(source, tmp_path / "2", converters=[("Word", fake_converter(fail="The password is incorrect"))])
    assert "Word: The password is incorrect" in str(error.value) and "打开密码" in str(error.value) and ".docx" in str(error.value)
    assert not list((tmp_path / "2").iterdir())


def test_no_converter_and_damaged_files_are_explained(tmp_path):
    source = tmp_path / "a.doc"
    source.write_bytes(OLE)
    with pytest.raises(legacy_doc.ConversionError, match="另存为 .docx"):
        legacy_doc.convert_to_docx(source, tmp_path, converters=[])
    source.write_bytes(bytes(range(256)) * 8)
    calls = []
    with pytest.raises(legacy_doc.ConversionError, match="加密"):
        legacy_doc.convert_to_docx(source, tmp_path, converters=[("LibreOffice", fake_converter(calls))])
    assert not calls


def test_a_hung_converter_is_stopped():
    with pytest.raises(legacy_doc.ConversionError, match="timed out after 1 s"):
        legacy_doc._run([sys.executable, "-c", "import time; time.sleep(60)"], 1)


# --- scan, report, compare, rewrite ---------------------------------------------------


def judged(scan):
    return {"results": [{"chunkId": chunk["chunkId"], "aigcValue": 0.7, "verdict": "suspicious", "reason": "模板化", "signals": ["套话"]} for chunk in scan["chunks"]]}


def test_scan_and_report_of_a_doc_file(tmp_path, word, capsys):
    source = tmp_path / "papers" / "论文.doc"
    source.parent.mkdir()
    source.write_bytes(OLE)
    out = tmp_path / "check" / "scan.json"
    out.parent.mkdir()
    assert ai_check.main(["scan", str(source), "--out", str(out)]) == 0
    brief = json.loads(capsys.readouterr().out)
    copy = out.parent / "论文.converted.docx"
    assert brief["sourcePath"] == str(copy.resolve()) and brief["convertedFrom"]["converter"] == "Word"
    assert [path.name for path in source.parent.iterdir()] == ["论文.doc"]
    scan = json.loads(out.read_text(encoding="utf-8"))
    assert scan["sourceFormat"] == "docx" and scan["chunks"][0]["chapterTitle"] == "第1章 绪论"
    assert scan["documentTitle"] == "论文"  # not "论文.converted"

    results = tmp_path / "results.json"
    results.write_text(json.dumps(judged(scan)), encoding="utf-8")
    report = ai_check.generate_report(out, results, tmp_path / "report")
    assert Path(report["annotatedDocxPath"]).name == "论文.AI-check-comments.docx" and not report["annotateError"]
    assert "论文.doc（用 Word 转成 .docx）" in Path(report["htmlPath"]).read_text(encoding="utf-8")
    assert not report["pdfError"]


def test_textutil_results_carry_a_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(legacy_doc, "available_converters", lambda: [("textutil", fake_converter())])
    source = tmp_path / "a.doc"
    source.write_bytes(OLE)
    for _ in range(2):  # the second scan must say it too
        scan = ai_check.scan_docx(source)
        assert [item["code"] for item in scan["structureWarnings"]] == ["converted_without_styles"]


def test_a_docx_scan_has_no_conversion_fields(tmp_path):
    scan = ai_check.scan_docx(write_docx(tmp_path / "a.docx"))
    assert "convertedFrom" not in scan and scan["structureWarnings"] == []


def test_compare_leaves_no_copy_behind(tmp_path, word, capsys):
    old, new = tmp_path / "old.doc", write_docx(tmp_path / "new.docx")
    old.write_bytes(OLE)
    assert ai_check.main(["compare", str(old), str(new)]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["before"]["sourcePath"] == str(old.resolve())
    assert sorted(path.name for path in tmp_path.iterdir()) == ["new.docx", "old.doc"]


def test_rewrite_points_to_the_converted_copy(tmp_path):
    source = tmp_path / "论文.doc"
    source.write_bytes(OLE)
    with pytest.raises(ValueError, match="论文.converted.docx"):
        ai_rewrite_docx.apply_replacements(source, tmp_path / "r.json", tmp_path / "out.docx")


# --- batch ----------------------------------------------------------------------------


def test_batch_converts_old_files_and_scans_each_paper_once(tmp_path, word):
    folder = tmp_path / "papers"
    folder.mkdir()
    for name in ("a.doc", "b.doc", "c.wps", "~$c.wps"):
        (folder / name).write_bytes(OLE)
    (folder / "bad.doc").write_bytes(bytes(range(256)) * 8)
    write_docx(folder / "b.docx")  # already saved as .docx
    write_docx(folder / "c.converted.docx")  # left by a single scan
    write_docx(folder / "d.converted.docx")  # the user's own file: no original next to it
    manifest = ai_batch.batch_scan(folder, tmp_path / "out")
    entries = {entry["file"]: entry for entry in manifest["documents"]}
    assert sorted(entries) == ["a.doc", "b.docx", "bad.doc", "c.wps", "d.converted.docx"]
    assert "加密" in entries["bad.doc"]["error"]
    assert entries["a.doc"]["convertedFrom"]["converter"] == "Word" and Path(entries["a.doc"]["sourcePath"]).is_file()
    assert (tmp_path / "out").resolve() in Path(entries["a.doc"]["sourcePath"]).parents
    skipped = {item["path"]: item["reason"] for item in manifest["skipped"]}
    assert set(skipped) == {"b.doc", "c.converted.docx", "~$c.wps"}
    assert sorted(path.name for path in folder.iterdir() if ".converted" in path.name) == ["c.converted.docx", "d.converted.docx"]
    # a second run does not pick up its own copies
    assert len(ai_batch.batch_scan(folder, tmp_path / "out")["documents"]) == 5
