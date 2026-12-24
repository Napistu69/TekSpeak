"""Voices page (engine + offline Voice Manager) and About page."""
from __future__ import annotations

import re
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QSizePolicy, QVBoxLayout, QWidget

from ..branding import APP_COPYRIGHT, APP_NAME, APP_VERSION, URL_GITHUB, URL_OVERSEER
from ..paths import app_icon_path, voices_dir
from ..tts import packs
from .theme.brand import AppLogo, SplitTitle
from .theme.flowlayout import FlowLayout
from .theme.layout import SideBySide, px, scroll_page
from .theme.manager import manager as mgr
from .theme.widgets import AppMark, GlassPanel, ShrinkLabel, button, label


class _Bridge(QObject):
    progress = Signal(int, int)
    done = Signal(bool, str)


class VoicesPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        root = scroll_page(self, 10)
        root.addWidget(label("Voices", "h2"))
        root.addWidget(label("TekSpeak can read with offline neural voices (natural sounding, downloaded once) or "
                             "the voices already built into Windows.", "dim", wrap=True))

        card = GlassPanel("panel", 16)
        v = QVBoxLayout(card)
        v.setContentsMargins(px(20), px(16), px(20), px(16))
        v.setSpacing(px(8))
        v.addWidget(label("OFFLINE NEURAL VOICES (KOKORO)", "eyebrow"))
        self.pack_status = label("", "title", wrap=True)
        v.addWidget(self.pack_status)
        v.addWidget(label("Voices: American and British, female and male, 28 in all. Runs fully on this PC: no "
                          "internet is needed after the download. Licence: Apache-2.0.", "caption", wrap=True))
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.bar.hide()
        v.addWidget(self.bar)
        row = FlowLayout(spacing=px(8))
        self.btn_download = button("Download voice pack", "primary")
        self.btn_cancel = button("Cancel")
        self.btn_delete = button("Delete voice pack", "danger")
        self.btn_use = button("Use neural voices")
        self.btn_cancel.hide()
        for b in (self.btn_download, self.btn_cancel, self.btn_use, self.btn_delete):
            row.addWidget(b)
        v.addLayout(row)
        self.folder = label("", "faint", wrap=True)
        v.addWidget(self.folder)
        root.addWidget(card)

        card2 = GlassPanel("panel", 16)
        v2 = QVBoxLayout(card2)
        v2.setContentsMargins(px(20), px(16), px(20), px(16))
        v2.addWidget(label("WINDOWS BUILT-IN VOICES", "eyebrow"))
        self.win_status = label("", "title", wrap=True)
        v2.addWidget(self.win_status)
        v2.addWidget(label("Always available on Windows, no download. Add more voices in Windows Settings, under "
                           "Time & language, Speech.", "caption", wrap=True))
        self.btn_use_win = button("Use Windows voices")
        r2 = FlowLayout(spacing=px(8))
        r2.addWidget(self.btn_use_win)
        v2.addLayout(r2)
        root.addWidget(card2)
        root.addStretch(1)

        self.bridge = _Bridge()
        self.bridge.progress.connect(self._progress)
        self.bridge.done.connect(self._done)
        self._cancel = threading.Event()
        self._busy = False
        self.btn_download.clicked.connect(self.download)
        self.btn_cancel.clicked.connect(self._cancel.set)
        self.btn_delete.clicked.connect(self.delete)
        self.btn_use.clicked.connect(lambda: win.set_engine("neural"))
        self.btn_use_win.clicked.connect(lambda: win.set_engine("windows"))
        self.refresh()

    def refresh(self) -> None:
        inst = packs.is_installed()
        if inst:
            mb = packs.installed_size() / 1e6
            self.pack_status.setText(f"Installed ({mb:.0f} MB).")
        else:
            self.pack_status.setText("Not installed yet.")
        self.btn_download.setEnabled(not inst and not self._busy)
        self.btn_download.setText("Download voice pack" if not inst else "Installed")
        self.btn_delete.setEnabled(inst and not self._busy)
        self.btn_use.setEnabled(inst)
        self.folder.setText(f"Stored in: {voices_dir()}")
        ok, why = self.win.windows_engine.available()
        if ok:
            n = len(self.win.windows_engine.voices())
            self.win_status.setText(f"{n} Windows voice{'s' if n != 1 else ''} found.")
        else:
            self.win_status.setText(why)
        self.btn_use_win.setEnabled(ok)

    def download(self) -> None:
        if self._busy:
            return
        self._busy = True
        self._cancel.clear()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.show()
        self.btn_cancel.show()
        self.refresh()
        self.win.status("Downloading the neural voice pack…")

        def work():
            try:
                packs.download_pack(progress=lambda d, t: self.bridge.progress.emit(d, t),
                                    cancelled=self._cancel.is_set)
                self.bridge.done.emit(True, "Neural voice pack installed.")
            except packs.DownloadCancelled:
                self.bridge.done.emit(False, "Download cancelled.")
            except Exception as exc:  # noqa: BLE001
                self.bridge.done.emit(False, f"Download failed: {exc}")
        threading.Thread(target=work, daemon=True, name="tekspeak-voice-download").start()

    def _progress(self, d: int, t: int) -> None:
        pct = int(d * 100 / t) if t else 0
        self.bar.setValue(pct)
        self.bar.setFormat(f"{d / 1e6:.0f} of {t / 1e6:.0f} MB (%p%)")

    def _done(self, ok: bool, msg: str) -> None:
        self._busy = False
        self.bar.hide()
        self.btn_cancel.hide()
        self.refresh()
        self.win.status(msg)
        if ok:
            self.win.neural_ready()

    def delete(self) -> None:
        def do():
            packs.delete_pack()
            self.win.neural_removed()
            self.refresh()
            self.win.status("Neural voice pack deleted.")
        self.win.show_message("Delete the neural voice pack?",
                              "You can download it again later from this page.",
                              [("Delete", "danger", do), ("Keep", None, None)])


class LinkLabel(ShrinkLabel):
    """About links drawn in the theme's accent colour instead of Qt's default blue."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._html = text
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setOpenExternalLinks(True)
        self.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self._apply()
        mgr().changed.connect(self._apply)

    def _apply(self, *_):
        colour = mgr().theme.accent_fg
        self.setText(re.sub(r'<a href="([^"]*)">', lambda m: f'<a href="{m.group(1)}" style="color:{colour}">',
                            self._html))


TITLE_ROLES = ("accent", "action")
THEME_TITLE_ROLES = {"jungle": ("action", "text")}   # Jungle: "Tek" in spring green #00FF7F, "Speak" in white


def title_roles() -> tuple[str, str]:
    return THEME_TITLE_ROLES.get(mgr().appearance.theme, TITLE_ROLES)


def about_html() -> str:
    return (f'{APP_NAME} {APP_VERSION} · MIT licence · {APP_COPYRIGHT} · no tracking, no account.<br>'
            f'<a href="{URL_GITHUB}">GitHub: {URL_GITHUB}</a><br>'
            f'<a href="{URL_OVERSEER}">overseer.ae</a><br>'
            "Third-party licences: see NOTICE and the <i>licenses</i> folder next to the program.")


class AboutPage(QWidget):
    BUILT_ON = [
        ("Kokoro-82M", "Apache-2.0", "The offline neural voices"),
        ("sherpa-onnx", "Apache-2.0", "Runs the neural voices on this PC"),
        ("ONNX Runtime", "MIT", "The engine under sherpa-onnx"),
        ("Windows SAPI 5", "Part of Windows", "The voices built into Windows"),
        ("comtypes", "MIT", "Talks to the Windows voices"),
        ("sounddevice + PortAudio", "MIT", "Plays the sound"),
        ("pypdf", "BSD-3-Clause", "Reads PDF files"),
        ("python-docx", "MIT", "Reads Word documents"),
        ("Qt for Python (PySide6)", "LGPL-3.0", "The windows and controls you see"),
    ]

    def __init__(self, win):
        super().__init__()
        self.win = win
        root = scroll_page(self, 8)
        wrap = QHBoxLayout()
        wrap.addStretch(1)
        card = GlassPanel("panel", 20)
        card.setMaximumWidth(px(780))
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        wrap.addWidget(card, 100)
        wrap.addStretch(1)
        root.addLayout(wrap)
        root.addStretch(1)
        v = QVBoxLayout(card)
        v.setContentsMargins(px(36), px(32), px(36), px(30))
        v.setSpacing(px(8))
        logo = AppLogo(app_icon_path(), 68)
        col_holder = QWidget()
        col = QVBoxLayout(col_holder)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)
        row = FlowLayout(spacing=10)
        first_role, second_role = title_roles()
        self.title = SplitTitle.from_name(APP_NAME, "Tek", first_role=first_role, second_role=second_role)
        self.title.setProperty("role", "h1")
        row.addWidget(self.title)
        row.addWidget(label(f"v{APP_VERSION}", chip="accent"))
        col.addLayout(row)
        col.addWidget(label("Reads text and documents aloud on your Windows PC. Offline, MIT licence, no tracking, "
                            "no account.", "dim", wrap=True))
        v.addWidget(SideBySide(logo if logo.has_image() else AppMark(68, "speaker"), col_holder,
                               min_main=300, spacing=20))
        v.addSpacing(px(14))
        v.addWidget(label("BUILT ON", "eyebrow"))
        for name, lic, why in self.BUILT_ON:
            r = FlowLayout(spacing=px(14))
            r.setContentsMargins(0, px(7), 0, px(7))
            r.addWidget(label(name, "title"))
            r.addWidget(label(why, "caption"))
            r.addWidget(label(lic, chip="accent"))
            holder = QWidget()
            holder.setLayout(r)
            v.addWidget(holder)
        v.addSpacing(px(6))
        self.links = LinkLabel(about_html())
        self.links.setProperty("role", "dim")
        v.addWidget(self.links)
        v.addWidget(label("Please only turn documents into audio when you have the right to do so.", "faint",
                          wrap=True))
