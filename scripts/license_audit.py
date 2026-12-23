"""Licence audit: every runtime dependency of TekSpeak, and everything it pulls in, must be MIT, Apache-2.0,
BSD, ISC, Zlib, PSF or similar permissive. GPL, LGPL, AGPL and MPL are not allowed.

One declared exception: Qt for Python (PySide6 / shiboken6) is LGPL-3.0. It is the TekTribe Glass UI used by
every TekTribe tool, shipped unmodified as separate files in a one-folder build so it can be replaced.

Also checks that no source file imports a banned package and that the Kokoro voice pack is unpacked without
its espeak-ng-data folder.

Run:  python scripts/license_audit.py      (exit 0 = clean)
"""
from __future__ import annotations

import importlib.metadata as md
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = ("mit", "apache", "bsd", "isc", "zlib", "psf", "python software foundation", "cmu", "cnri")
BANNED = re.compile(r"\b(a?gpl|lgpl|mpl|mozill|general public licen|lesser general)", re.I)
QT_EXCEPTION = {"pyside6-essentials", "pyside6", "shiboken6"}
BANNED_IMPORTS = ("ebooklib", "misaki", "num2words", "phonemizer", "espeakng_loader", "kokoro_onnx", "pyttsx3")


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def license_of(dist: md.Distribution) -> str:
    m = dist.metadata
    parts = [m.get("License-Expression") or ""]
    lic = m.get("License") or ""
    parts.append(lic if len(lic) < 200 else lic[:0])
    parts += [c.split("::")[-1].strip() for c in (m.get_all("Classifier") or []) if c.startswith("License")]
    return " | ".join(p for p in parts if p)


def runtime_roots() -> list[str]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    roots = []
    for dep in data["project"]["dependencies"]:  # noqa
        roots.append(norm(re.split(r"[\s<>=!~;\[]", dep, 1)[0]))
    return roots


def closure(roots: list[str]) -> dict[str, md.Distribution | None]:
    seen: dict[str, md.Distribution | None] = {}
    todo = list(roots)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            seen[name] = None
            continue
        seen[name] = dist
        for req in dist.requires or []:
            if "extra ==" in req:
                continue
            if ";" in req and "sys_platform" in req and "win32" not in req:
                continue
            todo.append(norm(re.split(r"[\s<>=!~;\[\(]", req, 1)[0]))
    return seen


def main() -> int:
    problems = []
    rows = []
    for name, dist in sorted(closure(runtime_roots()).items()):
        if dist is None:
            if name == "comtypes" and sys.platform != "win32":
                rows.append((name, "-", "MIT (Windows only, not installed here)"))
                continue
            problems.append(f"{name}: not installed, cannot check")
            continue
        lic = license_of(dist)
        rows.append((name, dist.version, lic))
        if name in QT_EXCEPTION:
            continue
        if BANNED.search(lic) or not any(a in lic.lower() for a in ALLOWED):
            problems.append(f"{name} {dist.version}: licence not allowed or unknown: {lic!r}")
    for f in (ROOT / "src").rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        for banned in BANNED_IMPORTS:
            if re.search(rf"^\s*(import|from)\s+{banned}\b", text, re.M):
                problems.append(f"{f.relative_to(ROOT)} imports {banned}")
    from sys import path as _p
    _p.insert(0, str(ROOT / "src"))
    from tekspeak.tts.packs import KOKORO
    if any("espeak" in k or k.startswith("dict") for k in KOKORO.keep):
        problems.append("voice pack keeps espeak-ng data")
    print(f"{'package':24} {'version':10} licence")
    for n, v, lic in rows:
        mark = "  (Qt, LGPL-3.0, declared exception)" if n in QT_EXCEPTION else ""
        print(f"{n:24} {v:10} {lic}{mark}")
    if problems:
        print("\nPROBLEMS:")
        print("\n".join("  " + p for p in problems))
        return 1
    print("\nLicence audit OK: no GPL / LGPL / AGPL / MPL runtime dependency besides Qt for Python (declared).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
