"""Old word-processor files (.doc, .wps, .rtf, .odt) -> .docx, with whatever converter this computer has.

Windows: Microsoft Word, then WPS (both through COM), then LibreOffice. macOS / Linux: LibreOffice, then macOS's own
`textutil`. The original is copied to a temporary folder first and never opened itself; the result is written as
`<name>.converted.docx` to the folder the caller names. Standard library only.
"""

from __future__ import annotations

import atexit
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

LEGACY_SUFFIXES = {".doc", ".wps", ".rtf", ".odt"}
CONVERTED_MARK = ".converted"
DEFAULT_TIMEOUT = 180

WORD_XML = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"


class ConversionError(ValueError):
    """The file could not be converted; the message tells the user what to do instead."""


def is_legacy(path) -> bool:
    return Path(path).suffix.lower() in LEGACY_SUFFIXES


def converted_name(source) -> str:
    return f"{Path(source).stem}{CONVERTED_MARK}.docx"


def original_stem(path) -> str:
    """`thesis.converted.docx` -> `thesis`: reports and annotated copies carry the original name."""
    stem = Path(path).stem
    return stem[: -len(CONVERTED_MARK)] if stem.endswith(CONVERTED_MARK) and len(stem) > len(CONVERTED_MARK) else stem


def real_suffix(path) -> str:
    """The format by content: `.doc` files are often RTF, HTML or a renamed .docx, and WPS writes `.wps` in Word's own format.

    "" means binary data that is no known document (damaged, or encrypted by a company's file protection): LibreOffice
    would open it as pages of garbage characters.
    """
    path = Path(path)
    with open(path, "rb") as handle:
        head = handle.read(4096)
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as package:
                names = set(package.namelist())
                if "word/document.xml" in names:
                    types = package.read("[Content_Types].xml").decode("utf-8", "replace")
                    return ".docx" if WORD_XML in types else ".docm"
                if "mimetype" in names and b"opendocument.text" in package.read("mimetype"):
                    return ".odt"
        except (zipfile.BadZipFile, KeyError):
            pass
        return path.suffix.lower()
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return ".doc"
    text = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if text.startswith(b"{\\rtf"):
        return ".rtf"
    lowered = text[:2048].lower()
    if lowered.startswith(b"mime-version:") or b"\nmime-version:" in lowered:
        return ".mht"
    if lowered.startswith((b"<html", b"<!doctype html")) or b"<html" in lowered:
        return ".html"
    if not head.startswith((b"\xff\xfe", b"\xfe\xff")) and sum(byte < 9 or 13 < byte < 32 for byte in head) > len(head) / 50:
        return ""
    return path.suffix.lower()


# ---------------------------------------------------------------- converters

# Runs in Windows PowerShell; paths come in through the environment, so quotes and Chinese names need no escaping.
# DisplayAlerts 0 and a dummy password keep Word from waiting for a click; AutomationSecurity 3 disables macros.
# WPS may hand out the instance the user is working in: that one is neither hidden nor closed. The ids of processes
# this script started go to a file, so that a hung one can be stopped after a timeout.
_COM_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$names = 'WINWORD', 'wps'
$before = @(Get-Process -Name $names -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$app = New-Object -ComObject $env:LEGACY_DOC_PROGID
$own = $app.Documents.Count -eq 0
if ($own) {
  $new = @(Get-Process -Name $names -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id } | ForEach-Object { $_.Id })
  [IO.File]::WriteAllText($env:LEGACY_DOC_PIDS, ($new -join ' '))
}
try {
  if ($own) { try { $app.Visible = $false } catch {} }
  try { $app.DisplayAlerts = 0 } catch {}
  try { $app.AutomationSecurity = 3 } catch {}
  $doc = $app.Documents.Open($env:LEGACY_DOC_SRC, $false, $true, $false, '-')
  try { $doc.SaveAs2($env:LEGACY_DOC_DST, 12) } catch { $doc.SaveAs([ref]$env:LEGACY_DOC_DST, [ref]12) }
  $doc.Close($false)
} finally { if ($own) { try { $app.Quit() } catch {} } }
"""


def _run(command, timeout, env=None):
    """subprocess.run that also stops the children on a timeout (soffice starts soffice.bin)."""
    posix = os.name == "posix"
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=posix,
        creationflags=0 if posix else getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        output, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if posix:
            os.killpg(process.pid, signal.SIGKILL)
        else:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        process.communicate()
        raise ConversionError(f"{timeout} 秒内没有完成 / timed out after {timeout} s") from None
    return process.returncode, output.decode("utf-8", "replace")


def _first_line(text) -> str:
    lines = [line.strip() for line in str(text).splitlines() if line.strip()]
    return lines[0][:200] if lines else "no output"


def _com_converter(progid):
    def convert(source: Path, target: Path, timeout: int) -> None:
        pids = source.parent / "started.txt"
        env = {**os.environ, "LEGACY_DOC_PROGID": progid, "LEGACY_DOC_SRC": str(source), "LEGACY_DOC_DST": str(target), "LEGACY_DOC_PIDS": str(pids)}
        try:
            code, output = _run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _COM_SCRIPT], timeout, env)
        except ConversionError:
            for pid in re.findall(r"\d+", pids.read_text(encoding="utf-8")) if pids.is_file() else []:
                subprocess.run(["taskkill", "/T", "/F", "/PID", pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            raise
        if code or not target.is_file():
            raise ConversionError(_first_line(output))

    return convert


_soffice_profile = None


def _profile() -> Path:
    """One LibreOffice profile per run: it works while the user has LibreOffice open, and only the first start is slow."""
    global _soffice_profile
    if _soffice_profile is None or not _soffice_profile.is_dir():
        _soffice_profile = Path(tempfile.mkdtemp(prefix="legacy-doc-profile-")).resolve()
        atexit.register(shutil.rmtree, str(_soffice_profile), ignore_errors=True)
    return _soffice_profile


def _soffice_converter(program):
    def convert(source: Path, target: Path, timeout: int) -> None:
        out_dir = source.parent / "soffice-out"
        profile = _profile()
        command = [program, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore", "--writer",
                   "--convert-to", "docx:MS Word 2007 XML", "--outdir", str(out_dir), str(source)]
        code, output = _run(command, timeout)
        produced = out_dir / f"{source.stem}.docx"
        if not produced.is_file():
            raise ConversionError(_first_line(output) if code == 0 else f"exit {code}: {_first_line(output)}")
        shutil.move(str(produced), str(target))

    return convert


def _textutil_converter(program):
    def convert(source: Path, target: Path, timeout: int) -> None:
        code, output = _run([program, "-convert", "docx", "-output", str(target), str(source)], timeout)
        if code or not target.is_file():
            raise ConversionError(_first_line(output))

    return convert


def _registered(progid) -> bool:
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\CLSID"))
        return True
    except OSError:
        return False


def _find_soffice():
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    places = ["/Applications/LibreOffice.app/Contents/MacOS/soffice"]
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(variable):
            places += [os.path.join(os.environ[variable], "LibreOffice", "program", name) for name in ("soffice.com", "soffice.exe")]
    return next((place for place in places if os.path.isfile(place)), None)


def available_converters() -> list:
    """[(name, function)] in the order they are tried."""
    found = []
    if sys.platform == "win32":
        for name, progids in (("Word", ("Word.Application",)), ("WPS", ("KWPS.Application", "WPS.Application"))):
            progid = next((item for item in progids if _registered(item)), None)
            if progid:
                found.append((name, _com_converter(progid)))
    soffice = _find_soffice()
    if soffice:
        found.append(("LibreOffice", _soffice_converter(soffice)))
    textutil = shutil.which("textutil") if sys.platform == "darwin" else None
    if textutil:
        found.append(("textutil", _textutil_converter(textutil)))
    return found


# ---------------------------------------------------------------- entry point


def _valid_docx(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as package:
            return "word/document.xml" in package.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def convert_to_docx(source, out_dir, timeout: int = DEFAULT_TIMEOUT, converters=None) -> dict:
    """Convert `source` and return {"path", "converter", "original", "reused", "lossy"}.

    `lossy`: made by textutil, which drops heading styles and turns table cells into paragraphs.
    A result that is newer than the source is reused. Raises ConversionError with instructions for the user when no
    converter is installed or none of them can read the file.
    """
    source = Path(source).resolve()
    if not source.is_file():
        raise ConversionError(f"找不到文件 / file not found: {source}")
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / converted_name(source)
    result = {"path": str(target), "original": str(source), "converter": "", "reused": False, "lossy": False}
    tools = available_converters() if converters is None else converters
    only_textutil = [name for name, _convert in tools] == ["textutil"]  # instant, and its result must be marked again
    if not only_textutil and target.is_file() and target.stat().st_mtime >= source.stat().st_mtime and _valid_docx(target):
        return {**result, "reused": True}
    suffix = real_suffix(source)
    if suffix == ".docx":  # a .docx that was renamed
        shutil.copyfile(source, target)
        return {**result, "converter": "copy"}
    advice = "请用 Word 或 WPS 打开它，另存为 .docx 后再检测 / open it in Word or WPS and save it as .docx first"
    if not suffix:
        raise ConversionError(f"{source.name}：不是能识别的 Word 文档，可能已损坏或被加密软件加密 / not a readable document: damaged, or encrypted by a file-protection tool。{advice}")
    if suffix == ".mht":
        tools = [tool for tool in tools if tool[0] != "textutil"]
    if not tools:
        raise ConversionError(f"{source.name}：这台电脑上没有找到能转换旧格式的 Word、WPS 或 LibreOffice / no Word, WPS or LibreOffice found。{advice}")
    problems = []
    work = Path(tempfile.mkdtemp(prefix="legacy-doc-")).resolve()
    try:
        for index, (name, convert) in enumerate(tools):
            stage = work / str(index)
            stage.mkdir()
            copy = stage / f"source{suffix}"
            shutil.copyfile(source, copy)
            produced = stage / "result.docx"
            try:
                convert(copy, produced, timeout)
                if not _valid_docx(produced):
                    raise ConversionError("输出不是 .docx / the output is not a .docx")
            except (ConversionError, OSError) as exc:
                problems.append(f"{name}: {exc}")
                continue
            shutil.copyfile(produced, target)
            return {**result, "converter": name, "lossy": name == "textutil"}
    finally:
        shutil.rmtree(work, ignore_errors=True)
    protected = any(re.search(r"password|密码", item, re.I) for item in problems)
    hint = "文件可能有打开密码，请先去掉密码。" if protected else ""
    raise ConversionError(f"{source.name}：转换失败（{'；'.join(problems)}）。{hint}{advice}")
