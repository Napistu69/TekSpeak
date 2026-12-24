"""TekSpeak main window."""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QSpinBox, QVBoxLayout, QWidget

from .. import paths
from ..audio import default_output
from ..branding import APP_NAME, APP_VERSION
from ..clipboard import ClipboardWatch
from ..documents import OPEN_FILTER, DocumentError, load_document
from ..export import ExportJob
from ..player import PAUSED, PLAYING, PREPARING, STOPPED, Player
from ..settings import Settings
from ..tts import packs
from ..tts.engines import NeuralEngine, TestEngine, WindowsEngine, make_engine
from ..updates import NEWER, check_latest
from .pages import AboutPage, VoicesPage, title_roles
from .reader import ReaderPage
from .status_strip import StatusStrip
from .theme.manager import manager
from .theme.settings_kit import APPEARANCE, Section, SettingRow, section
from .theme.shell import SETTINGS, GlassShell, NavItem
from .theme.widgets import GlassCombo, ToggleSwitch, button, label


class _Gui(QObject):
    """Carries callbacks from worker threads onto the GUI thread."""
    call = Signal(object)
    export_progress = Signal(int, int)
    export_done = Signal(bool, str, float)
    update_done = Signal(object)


class TekSpeakWindow(GlassShell):
    def __init__(self, settings: Settings | None = None, output=None, startup_checks: bool = True,
                 engine_override=None):
        super().__init__(APP_NAME, APP_VERSION, glyph="speaker", start_page="reader", defer_build=True,
                         logo_path=app_icon_path_str(), split_prefix="Tek")
        self.settings = settings or Settings.load()
        self.gui = _Gui()
        self.gui.call.connect(lambda fn: fn(), Qt.QueuedConnection)
        self.gui.export_progress.connect(self._export_progress)
        self.gui.export_done.connect(self._export_done)
        self.gui.update_done.connect(self._update_done)

        self.neural = NeuralEngine()
        self.windows_engine = WindowsEngine()
        self.test_engine = TestEngine()
        self.output = output or default_output()
        engine_id = self.settings.engine
        self.engine = engine_override or self._engine_for(engine_id)
        self.status_msg = "Ready."
        self.doc_name = ""
        self.export_job: ExportJob | None = None
        self.update_status = ""

        self.player = Player(self.engine, self.output, self._voice_for(engine_id), self.settings.speed,
                             self.settings.volume, dispatch=lambda fn: self.gui.call.emit(fn))
        self.player.on_change = self._player_changed
        s = self.settings
        self.watch = ClipboardWatch(s.clip_enabled, s.clip_autoplay, s.clip_ignore_duplicates, s.clip_min_chars)
        QApplication.clipboard().dataChanged.connect(self._clipboard_changed)

        self.build()
        if startup_checks and s.check_updates_on_start:
            QTimer.singleShot(1500, self.check_updates)

    # ---- engines -------------------------------------------------------------------------------------
    def _engine_for(self, engine_id: str):
        return {"neural": self.neural, "windows": self.windows_engine, "test": self.test_engine}.get(
            engine_id, self.neural)

    def _voice_for(self, engine_id: str) -> str:
        return self.settings.windows_voice if engine_id == "windows" else self.settings.neural_voice

    def engine_choices(self) -> list[tuple[str, str]]:
        out = [("neural", "Offline neural"), ("windows", "Windows voices")]
        if self.settings.engine == "test":
            out.append(("test", "Test voice"))
        return out

    def set_engine(self, engine_id: str) -> None:
        self.settings.engine = engine_id
        self.settings.save()
        eng = self._engine_for(engine_id)
        self.player.set_engine(eng, self._voice_for(engine_id))
        ok, why = eng.available()
        self.status(f"Using {eng.name}." if ok else why)
        self._fill_engine_combos()

    def set_voice(self, voice_id: str) -> None:
        if self.settings.engine == "windows":
            self.settings.windows_voice = voice_id
        else:
            self.settings.neural_voice = voice_id
        self.settings.save()
        self.player.set_voice(voice_id)

    def neural_ready(self) -> None:
        self._fill_engine_combos()

    def neural_removed(self) -> None:
        self.neural._tts = None
        self._fill_engine_combos()

    # ---- shell hooks ---------------------------------------------------------------------------------
    def nav_items(self):
        return [NavItem("reader", "speaker", "Reader", lambda: self._make_reader()),
                NavItem("voices", "voice", "Voices", lambda: VoicesPage(self)),
                NavItem(SETTINGS, "settings", "Settings", None, bottom=True),
                NavItem("about", "info", "About", lambda: AboutPage(self), bottom=True)]

    def _make_reader(self):
        page = ReaderPage(self)
        page.open_requested.connect(self.open_file_dialog)
        page.save_requested.connect(self.save_audio_dialog)
        page.clip_toggled.connect(self.set_clip_enabled)
        if self.player.text:
            page.set_text(self.player.text)
        return page

    def settings_sections(self):
        return [Section("reading", "Reading", "speaker", self.reading_section),
                Section("clipboard", "Read what I copy", "clipboard", self.clipboard_section),
                Section(APPEARANCE, "Appearance", "palette"),
                Section("updates", "Updates", "retry", self.updates_section)]

    def build(self):
        super().build()
        if not hasattr(self, "status_strip") or self.status_strip.parent() is not self:
            self.status_strip = StatusStrip()
            self.layout().addWidget(self.status_strip)
            self.status_strip.set_status(self.status_msg)

    def rebuild(self):
        super().rebuild()
        self.status_strip = StatusStrip()
        self.layout().addWidget(self.status_strip)
        self.status_strip.set_status(self.status_msg)
        self.on_built()

    def on_built(self) -> None:
        tb = getattr(self, "titlebar", None)
        if tb is not None and hasattr(getattr(tb, "title", None), "first_role"):
            tb.title.first_role, tb.title.second_role = title_roles()
            tb.title._refresh()
        self._fill_engine_combos()
        self._player_changed()
        if getattr(self, "status_strip", None) is not None:
            self.status_strip.set_status(self.status_msg)

    @property
    def reader(self) -> ReaderPage | None:
        return self.pages.get("reader")

    # ---- combos --------------------------------------------------------------------------------------
    def _fill_engine_combos(self) -> None:
        r = self.reader
        if r is None:
            return
        for combo in (r.engine_combo,):
            combo.blockSignals(True)
            combo.clear()
            for eid, name in self.engine_choices():
                combo.addItem(name, eid)
            i = combo.findData(self.settings.engine)
            combo.setCurrentIndex(max(0, i))
            combo.blockSignals(False)
            if combo.property("wired"):
                combo.currentIndexChanged.disconnect()
            combo.setProperty("wired", True)
            combo.currentIndexChanged.connect(lambda i, c=combo: self.set_engine(c.itemData(i)))
        vc = r.voice_combo
        vc.blockSignals(True)
        vc.clear()
        eng = self._engine_for(self.settings.engine)
        voices = eng.voices()
        if eng.id == "neural" and not packs.is_installed():
            vc.addItem("No voice pack yet", "")
        for v in voices:
            vc.addItem(v.name, v.id)
        cur = self._voice_for(self.settings.engine)
        i = vc.findData(cur)
        if i < 0 and eng.id == "windows" and vc.count():
            i = 0
        vc.setCurrentIndex(max(0, i))
        vc.blockSignals(False)
        if vc.property("wired"):
            vc.currentIndexChanged.disconnect()
        vc.setProperty("wired", True)
        vc.currentIndexChanged.connect(lambda i, c=vc: self.set_voice(c.itemData(i)) if c.itemData(i) else None)

    # ---- status --------------------------------------------------------------------------------------
    def status(self, msg: str) -> None:
        self.status_msg = msg
        if getattr(self, "status_strip", None) is not None:
            self.status_strip.set_status(msg)

    def _player_changed(self) -> None:
        p = self.player
        r = self.reader
        if r is not None:
            r.refresh()
        strip = getattr(self, "status_strip", None)
        if strip is None:
            return
        strip.set_left(self.doc_name or "")
        n = len(p.sentences)
        strip.set_right(f"Sentence {min(p.index + 1, n)} of {n}" if n else "")
        if p.error:
            self.status(p.error)
        elif p.state == PREPARING:
            self.status("Preparing speech…")
        elif p.state == PLAYING:
            self.status("Reading…")
        elif p.state == PAUSED:
            self.status("Paused.")
        elif p.finished:
            self.status("Finished reading.")

    # ---- speed / volume ------------------------------------------------------------------------------
    def set_speed(self, speed: float) -> None:
        self.settings.speed = speed
        self.player.set_speed(speed)
        self.settings.save()

    def set_volume(self, volume: int) -> None:
        self.settings.volume = volume
        self.player.set_volume(volume)
        self.settings.save()

    # ---- files ---------------------------------------------------------------------------------------
    def open_file_dialog(self) -> None:
        start = self.settings.last_folder or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "Open a document", start, OPEN_FILTER)
        if path:
            self.open_file(path)

    def open_file(self, path: str) -> bool:
        try:
            text = load_document(path)
        except DocumentError as exc:
            self.status(str(exc))
            return False
        except Exception as exc:  # noqa: BLE001
            self.status(f"Could not open the file: {exc}")
            return False
        self.doc_name = str(path)
        self.settings.last_folder = str(Path(path).parent)
        self.settings.save()
        self.navigate("reader")
        if self.reader is not None:
            self.reader.set_text(text)
        n = len(self.player.sentences)
        self.status(f"Opened {path} ({n} sentence{'s' if n != 1 else ''}).")
        self.status_strip.set_left(str(path))
        return True

    def save_audio_dialog(self) -> None:
        r = self.reader
        if r is None:
            return
        r.flush_text()
        text = r.selected_or_all_text()
        if not text.strip():
            self.status("There is no text to save.")
            return
        base = Path(self.doc_name).stem if self.doc_name else "TekSpeak"
        start = str(Path(self.settings.last_folder or Path.home()) / f"{base}.wav")
        path, _ = QFileDialog.getSaveFileName(self, "Save to Audio", start, "WAV audio (*.wav)")
        if path:
            if not path.lower().endswith(".wav"):
                path += ".wav"
            self.save_audio(text, path)

    def save_audio(self, text: str, path: str) -> None:
        if self.export_job is not None:
            self.status("A Save to Audio is already running.")
            return
        eng = self._engine_for(self.settings.engine)
        ok, why = eng.available()
        if not ok:
            self.status(why)
            return
        self.export_job = ExportJob(text, path, eng, self._voice_for(self.settings.engine), self.settings.speed,
                                    on_progress=lambda d, t: self.gui.export_progress.emit(d, t),
                                    on_done=lambda ok, msg, secs: self.gui.export_done.emit(ok, msg, secs))
        r = self.reader
        if r is not None:
            r.export_row.show()
            r.export_bar.setRange(0, 100)
            r.export_bar.setValue(0)
            r.export_label.setText("Saving audio…")
            r.btn_cancel_export.clicked.connect(self.export_job.cancel)
        self.status(f"Saving audio to {path}…")
        self.export_job.start()

    def _export_progress(self, d: int, t: int) -> None:
        r = self.reader
        if r is not None:
            r.export_bar.setValue(int(d * 100 / max(1, t)))
            r.export_label.setText(f"Saving audio… sentence {d} of {t}")

    def _export_done(self, ok: bool, msg: str, secs: float) -> None:
        self.export_job = None
        r = self.reader
        if r is not None:
            r.export_row.hide()
        if ok:
            m, s = divmod(int(round(secs)), 60)
            self.status(f"Saved {msg} ({m}:{s:02d}).")
        elif msg == "cancelled":
            self.status("Save to Audio cancelled.")
        else:
            self.status(f"Could not save audio: {msg}")

    # ---- clipboard -----------------------------------------------------------------------------------
    def set_clip_enabled(self, on: bool) -> None:
        self.settings.clip_enabled = bool(on)
        self.settings.save()
        self.watch.configure(enabled=on)
        r = self.reader
        if r is not None and r.clip_switch.isChecked() != bool(on):
            r.clip_switch.setChecked(bool(on))
        self.status("Read what I copy is on. Copy text anywhere and TekSpeak reads it." if on
                    else "Read what I copy is off.")

    def _clipboard_changed(self) -> None:
        cb = QApplication.clipboard()
        md = cb.mimeData()
        if md is None or not md.hasText():
            return
        self.handle_clipboard_text(cb.text())

    def handle_clipboard_text(self, text: str) -> bool:
        d = self.watch.consider(text)
        if not d.accept:
            return False
        self.doc_name = "Copied text"
        self.navigate("reader")
        r = self.reader
        if r is not None:
            r.set_text(d.text)
        else:
            self.player.set_text(d.text)
        if self.watch.autoplay:
            self.player.play(0)
            self.status("Reading copied text…")
        else:
            self.status("Loaded copied text. Press Play to read it.")
        return True

    # ---- updates -------------------------------------------------------------------------------------
    def check_updates(self) -> None:
        self.update_status = "Checking for updates…"
        self._show_update_status()

        def work():
            self.gui.update_done.emit(check_latest())
        threading.Thread(target=work, daemon=True).start()

    def _update_done(self, res) -> None:
        self.update_status = res.message
        self._show_update_status()
        if res.status == NEWER:
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            self.show_message("Update available", res.message,
                              [("Open release page", "primary", lambda: QDesktopServices.openUrl(QUrl(res.url))),
                               ("Later", None, None)])

    def _show_update_status(self) -> None:
        lb = getattr(self, "_update_label", None)
        if lb is not None:
            try:
                lb.setText(self.update_status)
            except RuntimeError:
                self._update_label = None

    # ---- settings sections ---------------------------------------------------------------------------
    def reading_section(self):
        eng = GlassCombo()
        for eid, name in self.engine_choices():
            eng.addItem(name, eid)
        eng.setCurrentIndex(max(0, eng.findData(self.settings.engine)))
        eng.currentIndexChanged.connect(lambda i: self.set_engine(eng.itemData(i)))
        voice = GlassCombo()
        e = self._engine_for(self.settings.engine)
        for v in e.voices():
            voice.addItem(v.name, v.id)
        voice.setCurrentIndex(max(0, voice.findData(self._voice_for(self.settings.engine))))
        voice.currentIndexChanged.connect(lambda i: self.set_voice(voice.itemData(i)) if voice.itemData(i) else None)
        manage = button("Manage voices")
        manage.clicked.connect(lambda: (self.settings_panel.close_panel(), self.navigate("voices")))
        return section("Reading", [
            SettingRow("Voice engine", "Offline neural voices, or the voices built into Windows.", eng),
            SettingRow("Voice", "", voice),
            SettingRow("Offline voice packs", "Download or delete the neural voices.", manage),
        ])

    def clipboard_section(self):
        s = self.settings
        on = ToggleSwitch(s.clip_enabled)
        on.toggled.connect(self.set_clip_enabled)
        auto = ToggleSwitch(s.clip_autoplay)

        def set_auto(v):
            s.clip_autoplay = bool(v)
            s.save()
            self.watch.configure(autoplay=v)
        auto.toggled.connect(set_auto)
        dup = ToggleSwitch(s.clip_ignore_duplicates)

        def set_dup(v):
            s.clip_ignore_duplicates = bool(v)
            s.save()
            self.watch.configure(ignore_duplicates=v)
        dup.toggled.connect(set_dup)
        mn = QSpinBox()
        mn.setRange(1, 500)
        mn.setValue(s.clip_min_chars)
        mn.setSuffix(" letters")

        def set_min(v):
            s.clip_min_chars = int(v)
            s.save()
            self.watch.configure(min_chars=v)
        mn.valueChanged.connect(set_min)
        return section("Read what I copy", [
            SettingRow("Read what I copy", "When on, text copied anywhere is loaded into the reader.", on),
            SettingRow("Start reading straight away", "Off: copied text is only loaded; press Play to hear it.",
                       auto),
            SettingRow("Ignore the same text copied twice in a row", "", dup),
            SettingRow("Shortest text to read", "Tiny accidental copies are ignored.", mn),
        ], intro="Uses the normal clipboard notice from Windows. TekSpeak never watches your keyboard.")

    def updates_section(self):
        s = self.settings
        chk = button("Check for updates", "primary")
        chk.clicked.connect(self.check_updates)
        self._update_label = label(self.update_status, "caption", wrap=True)
        start = ToggleSwitch(s.check_updates_on_start)

        def set_start(v):
            s.check_updates_on_start = bool(v)
            s.save()
        start.toggled.connect(set_start)
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(chk)
        return section("Updates", [
            SettingRow("Check for a newer TekSpeak", "Asks GitHub once. Nothing about you is sent.", box),
            self._update_label,
            SettingRow("Check when TekSpeak starts", "Off by default.", start, last=True),
        ])

    def closeEvent(self, e):
        self.player.close()
        if self.export_job is not None:
            self.export_job.cancel()
        self.settings.save()
        super().closeEvent(e)


def app_icon_path_str():
    p = paths.app_icon_path()
    return str(p) if p else None
