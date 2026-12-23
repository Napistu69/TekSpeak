# PyInstaller spec: one-folder build with a windowed TekSpeak.exe.
# Run from the repo root:  pyinstaller packaging/tekspeak.spec --noconfirm
# One folder (not one file) keeps the LGPL Qt/PySide6 libraries as separate files that can be replaced.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))
from tekspeak.branding import APP_NAME, APP_VERSION  # noqa: E402

datas = [(str(ROOT / "LICENSE"), "."), (str(ROOT / "NOTICE"), "."), (str(ROOT / "README.md"), "."),
         (str(ROOT / "CHANGELOG.md"), "."), (str(ROOT / "licenses"), "licenses")]
if (ROOT / "packaging" / "icon.ico").is_file():
    datas.append((str(ROOT / "packaging" / "icon.ico"), "icon"))

binaries = collect_dynamic_libs("sherpa_onnx")

# The Steinberg ASIO build of PortAudio is not used (and ASIO SDK terms are not open source): leave it out.
binaries = [b for b in binaries if "asio" not in Path(b[0]).name.lower()]

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=["comtypes.stream", "sherpa_onnx"],
    # Nothing GPL/LGPL beyond Qt itself may be bundled; these are not used by TekSpeak.
    excludes=["tkinter", "misaki", "num2words", "phonemizer", "espeakng_loader", "kokoro_onnx", "ebooklib",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtMultimedia",
              "PySide6.QtMultimediaWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml"],
)
# sounddevice ships PortAudio DLLs, including ASIO builds; drop the ASIO ones wherever they came from.
a.binaries = [b for b in a.binaries if "asio" not in Path(b[0]).name.lower()]
a.datas = [d for d in a.datas if "espeak" not in d[0].lower()]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APP_NAME, console=False,
          icon=str(ROOT / "packaging" / "icon.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME, strip=False, upx=False)
