import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import pytest
from gui_helpers import get_app, make_window, pump
from helpers import wait_for

from fixtures import make_all
from tekspeak.player import PAUSED, PLAYING, STOPPED

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def app():
    return get_app()


@pytest.fixture
def win(app):
    w = make_window(app)
    w.settings.engine = "test"
    w.set_engine("test")
    yield w
    w.close()
    pump(app, 0.1)


def test_open_each_document_type(win, app, tmp_path):
    docs = make_all(tmp_path / "d")
    for kind, needle in (("txt", "Plain text line one."), ("md", "Heading One"), ("pdf", "First PDF sentence."),
                         ("docx", "A Word paragraph."), ("epub", "First chapter text & more.")):
        assert win.open_file(str(docs[kind])), kind
        assert needle in win.reader.edit.toPlainText(), kind
        assert win.player.sentences
    assert not win.open_file(str(tmp_path / "nope.txt"))
    assert "not found" in win.status_msg.lower()


def test_transport_and_highlight(win, app):
    r = win.reader
    r.set_text("Alpha one. Beta two. Gamma three.")
    p = win.player
    r.btn_play.click()
    assert wait_for(lambda: p.state == PLAYING, app=app)
    pump(app, 0.1)
    assert r.btn_play._label == "Pause"
    sels = r.edit.extraSelections()
    assert len(sels) == 1 and sels[0].cursor.selectedText() == "Alpha one."
    r.btn_play.click()
    assert p.state == PAUSED and r.btn_play._label == "Resume"
    r.btn_play.click()
    assert p.state == PLAYING
    r.btn_next.click()
    assert wait_for(lambda: p.state == PLAYING and p.index == 1, app=app)
    pump(app, 0.1)
    assert r.edit.extraSelections()[0].cursor.selectedText() == "Beta two."
    r.btn_prev.click()
    assert wait_for(lambda: p.state == PLAYING and p.index == 0, app=app)
    r.btn_stop.click()
    assert p.state == STOPPED


def test_click_sentence_jumps(win, app):
    from PySide6.QtGui import QTextCursor
    r = win.reader
    r.set_text("Alpha one. Beta two. Gamma three.")
    pos = r.edit.toPlainText().index("Gamma") + 1
    r.edit.clicked_at.emit(pos)
    assert wait_for(lambda: win.player.state == PLAYING and win.player.index == 2, app=app)


def test_speed_and_volume_controls(win, app):
    r = win.reader
    r.speed.setValue(150)
    assert win.player.speed == 1.5 and win.settings.speed == 1.5
    r.speed.setValue(200)
    assert win.player.speed == 2.0
    r.volume.setValue(30)
    assert win.player.volume == 30 and win.output.volume == pytest.approx(0.3)
    assert r.volume_label.text() == "30%"


def test_clipboard_mode_gui(win, app):
    from PySide6.QtWidgets import QApplication
    r = win.reader
    cb = QApplication.clipboard()
    cb.setText("before enabling")
    assert not r.clip_switch.isChecked()
    r.clip_switch.setChecked(True)
    assert win.settings.clip_enabled and win.watch.enabled

    cb.setText("Copied from another app. Read me.")
    pump(app, 0.2)
    assert r.edit.toPlainText() == "Copied from another app. Read me."
    assert wait_for(lambda: win.player.state == PLAYING, app=app)
    win.player.stop()

    # duplicate suppressed
    win.player.index = 0
    r.set_text("something else")
    cb.setText("Copied from another app. Read me.")
    pump(app, 0.2)
    assert r.edit.toPlainText() == "something else"

    # too short ignored
    cb.setText("ok")
    pump(app, 0.2)
    assert r.edit.toPlainText() == "something else"

    # autoplay off: load only
    win.settings.clip_autoplay = False
    win.watch.configure(autoplay=False)
    cb.setText("Loaded but not read aloud.")
    pump(app, 0.2)
    assert r.edit.toPlainText() == "Loaded but not read aloud."
    pump(app, 0.3)
    assert win.player.state == STOPPED

    r.clip_switch.setChecked(False)
    cb.setText("Ignored because the mode is off.")
    pump(app, 0.2)
    assert r.edit.toPlainText() == "Loaded but not read aloud."


def test_save_to_audio_gui(win, app, tmp_path):
    r = win.reader
    r.set_text("Save this sentence. And this one.")
    out = tmp_path / "saved.wav"
    win.save_audio(r.selected_or_all_text(), str(out))
    assert win.export_job is not None or out.exists()
    assert wait_for(lambda: win.export_job is None and out.exists(), app=app)
    data = out.read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    with wave.open(str(out)) as w:
        assert w.getsampwidth() == 2 and w.getnframes() > 0
    assert win.status_msg.startswith("Saved")


def test_selection_only_export_text(win):
    from PySide6.QtGui import QTextCursor
    r = win.reader
    r.set_text("Keep this. Skip that.")
    c = r.edit.textCursor()
    c.setPosition(0)
    c.setPosition(10, QTextCursor.KeepAnchor)
    r.edit.setTextCursor(c)
    assert r.selected_or_all_text() == "Keep this."


def test_settings_sections_and_persistence(win, app):
    win.open_settings()
    pump(app, 0.2)
    keys = [s.key for s in win.settings_sections()]
    assert keys == ["reading", "clipboard", "appearance", "updates"]
    from tekspeak.settings import Settings
    win.set_clip_enabled(True)
    win.settings.clip_min_chars = 7
    win.settings.save()
    s = Settings.load()
    assert s.clip_enabled and s.clip_min_chars == 7


def test_appearance_controls_present(win, app):
    from PySide6.QtWidgets import QComboBox
    from tekspeak.gui.theme.palette import COLOUR_ROWS, FONT_SIZE_MAX, FONT_SIZE_MIN
    win.open_settings("appearance")
    pump(app, 0.3)
    panel = win.settings_panel
    combos = panel.findChildren(QComboBox)
    texts = [c.itemText(i) for c in combos for i in range(c.count())]
    assert "Auto" in texts and "200%" in texts
    assert len(COLOUR_ROWS) == 4 and (FONT_SIZE_MIN, FONT_SIZE_MAX) == (7, 28)


def test_about_links(win, app):
    win.navigate("about")
    pump(app, 0.2)
    page = win.pages["about"]
    html = page.links._html
    assert 'href="https://github.com/Napistu69/TekSpeak"' in html
    assert 'href="https://overseer.ae"' in html
    assert "0.1.1" in html and "MIT" in html


def test_voices_page(win, app):
    win.navigate("voices")
    pump(app, 0.2)
    page = win.pages["voices"]
    assert "Not installed" in page.pack_status.text()
    if sys.platform == "win32":
        assert "Windows voice" in page.win_status.text() or "found" in page.win_status.text()
    else:
        assert "only available on Windows" in page.win_status.text()


def test_theme_switch_rebuild_keeps_text(win, app):
    win.reader.set_text("Kept across a theme change.")
    win.set_appearance(theme="jungle")
    pump(app, 0.3)
    assert win.reader.edit.toPlainText() == "Kept across a theme change."
    assert hasattr(win, "status_strip")


def _run(*args):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, "-m", "tekspeak", *args], capture_output=True, text=True, env=env,
                          timeout=180)


def test_diagnose_json():
    res = _run("--diagnose")
    data = json.loads(res.stdout)
    assert res.returncode == 0 and data["ok"] is True and data["version"] == "0.1.1"
    assert set(data["documents"]) == {"txt", "md", "docx", "epub", "pdf"}


def test_version_flag():
    assert _run("--version").stdout.strip() == "TekSpeak 0.1.1"
