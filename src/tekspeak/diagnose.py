"""`TekSpeak.exe --diagnose [out.json]`: a self-check for the build and for support.

No window is shown. It builds the reader offscreen with throwaway settings, reads each document type from
generated samples, splits sentences, makes speech with the test voice, writes a WAV and checks it, and reports
which speech engines are available. The only network access is none: no update check runs here.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import sys
import tempfile
import traceback
import wave
import zipfile
from pathlib import Path

from .branding import APP_NAME, APP_VERSION


def _samples(tmp: Path) -> dict[str, Path]:
    out = {}
    out["txt"] = tmp / "sample.txt"
    out["txt"].write_text("Hello from TekSpeak. This is a test.", encoding="utf-8")
    out["md"] = tmp / "sample.md"
    out["md"].write_text("# Title\n\nSome **bold** text. A [link](https://overseer.ae).\n", encoding="utf-8")
    out["docx"] = tmp / "sample.docx"
    import docx
    d = docx.Document()
    d.add_paragraph("A Word paragraph. Second sentence.")
    d.save(str(out["docx"]))
    out["epub"] = tmp / "sample.epub"
    with zipfile.ZipFile(out["epub"], "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c1"/></spine></package>')
        z.writestr("OEBPS/c1.xhtml", "<html><body><h1>Chapter one</h1><p>An EPUB sentence.</p></body></html>")
    out["pdf"] = tmp / "sample.pdf"
    out["pdf"].write_bytes(_tiny_pdf("A PDF sentence. Another one."))
    return out


def _tiny_pdf(text: str) -> bytes:
    stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def run(out_path: str | None) -> int:
    result = {"app": APP_NAME, "version": APP_VERSION, "python": sys.version.split()[0],
              "platform": platform.platform(), "frozen": bool(getattr(sys, "frozen", False))}
    tmp = Path(tempfile.mkdtemp(prefix="tekspeak-diag-"))
    os.environ["TEKSPEAK_CONFIG_DIR"] = str(tmp / "config")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        import numpy
        import PySide6
        import pypdf
        from PySide6.QtCore import qVersion
        result.update(pyside6=qVersion(), numpy=numpy.__version__, pypdf=pypdf.__version__)
        for mod in ("sherpa_onnx", "sounddevice", "docx"):
            try:
                m = __import__(mod)
                result[mod] = getattr(m, "__version__", "installed")
            except Exception as exc:  # noqa: BLE001
                result[mod] = f"unavailable: {exc}"

        from .documents import load_document
        docs = {}
        for kind, p in _samples(tmp).items():
            docs[kind] = load_document(p)[:60]
        result["documents"] = docs

        from .sentences import split_sentences
        result["sentences"] = len(split_sentences("Dr. Smith arrived. He read 3.5 pages! Done"))

        from .audio import NullOutput
        from .export import export_wav
        from .player import Player
        from .tts.engines import NeuralEngine, TestEngine, WindowsEngine
        eng = TestEngine()
        wav = tmp / "out.wav"
        secs = export_wav("One sentence. Two sentences. Three.", wav, eng, "test-a", 1.0)
        with wave.open(str(wav), "rb") as w:
            result["wav"] = {"channels": w.getnchannels(), "width": w.getsampwidth(), "rate": w.getframerate(),
                             "frames": w.getnframes(), "seconds": round(secs, 2)}
        player = Player(eng, NullOutput())
        player.set_text("One. Two.")

        neural = NeuralEngine()
        windows = WindowsEngine()
        result["engines"] = {"neural": dict(zip(("available", "note"), neural.available())),
                             "windows": dict(zip(("available", "note"), windows.available()))}
        if neural.available()[0]:
            clip = neural.synthesize("TekSpeak offline neural voice check.", "af_heart", 1.0)
            result["neural_seconds"] = round(clip.seconds, 2)
        if windows.available()[0]:
            result["windows_voices"] = [v.name for v in windows.voices()]
            clip = windows.synthesize("TekSpeak Windows voice check.", "", 1.0)
            result["windows_seconds"] = round(clip.seconds, 2)

        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from . import paths
        from .gui.theme.manager import install
        install(paths.config_dir())
        from .gui.window import TekSpeakWindow
        win = TekSpeakWindow(output=NullOutput(), startup_checks=False)
        win.show()
        for key in ("reader", "voices", "about"):
            win.navigate(key)
            app.processEvents()
        win.open_settings()
        app.processEvents()
        result["gui"] = win.windowTitle() == APP_NAME
        win.close()
        player.close()

        result["ok"] = (all(docs.values()) and result["sentences"] == 3 and result["wav"]["frames"] > 0
                        and result["wav"]["width"] == 2 and result["gui"]
                        and result.get("neural_seconds", 1) > 0.2 and result.get("windows_seconds", 1) > 0.2)
    except Exception:
        result["ok"] = False
        result["error"] = traceback.format_exc()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0 if result["ok"] else 1


def smoke_gui() -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    tmp = tempfile.mkdtemp(prefix="tekspeak-smoke-")
    os.environ["TEKSPEAK_CONFIG_DIR"] = tmp
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
        from . import paths
        from .gui.theme.manager import install
        install(paths.config_dir())
        from .audio import NullOutput
        from .gui.window import TekSpeakWindow
        win = TekSpeakWindow(output=NullOutput(), startup_checks=False)
        win.show()
        for key in ("reader", "voices", "about"):
            win.navigate(key)
        win.open_settings()
        app.processEvents()
        ok = win.windowTitle() == APP_NAME
        win.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("GUI OK" if ok else "GUI FAILED")
    return 0 if ok else 1
