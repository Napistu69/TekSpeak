import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_license_audit_passes():
    res = subprocess.run([sys.executable, str(ROOT / "scripts" / "license_audit.py")], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "Licence audit OK" in res.stdout


def test_no_copyleft_packages_in_requirements():
    text = (ROOT / "pyproject.toml").read_text().lower()
    for bad in ("ebooklib", "num2words", "phonemizer", "kokoro-onnx", "pyqt", "misaki", "espeak"):
        assert bad not in text, bad


def test_qt_multimedia_not_used():
    for f in (ROOT / "src").rglob("*.py"):
        assert "QtMultimedia" not in f.read_text(encoding="utf-8"), f


def test_mit_license_file():
    t = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert t.startswith("MIT License") and "Copyright (c) 2026 Napištu / TekTribe" in t


def test_notice_lists_every_runtime_dependency():
    import tomllib
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    for d in deps:
        name = re.split(r"[\s<>=!~;\[]", d, 1)[0]
        assert name.lower() in notice.lower(), name
    for must in ("Kokoro", "PortAudio", "espeak-ng", "LGPL"):
        assert must in notice


def test_packaging_files():
    iss = (ROOT / "packaging" / "tekspeak.iss").read_text(encoding="utf-8")
    assert 'AppId={{7C3E9B52-4D1A-4F0E-9A36-5E2B8C1D6A47}' in iss
    assert 'AppUserModelID: "TekTribe.TekSpeak"' in iss
    assert "[InstallDelete]" in iss and "_internal" in iss
    make = (ROOT / "packaging" / "make_release.ps1").read_text(encoding="utf-8")
    assert "win64-portable.zip" in make and "SHA256SUMS.txt" in make
    ci = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(encoding="utf-8")
    assert "license_audit.py" in ci and "--diagnose" in ci
    assert (ROOT / "packaging" / "icon.ico").is_file()


def test_docs_present():
    for f in ("README.md", "CHANGELOG.md", "NOTICE", "LICENSE"):
        assert (ROOT / f).is_file(), f
    assert "0.1.0" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
