import time

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402


def get_app():
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    return a


def pump(app, secs=0.3):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def make_window(app, theme="ember", **appearance):
    from tekspeak import paths
    from tekspeak.audio import NullOutput
    from tekspeak.gui.theme import Appearance, ThemeManager, set_manager
    from tekspeak.gui.window import TekSpeakWindow
    set_manager(ThemeManager(Appearance(theme=theme, **appearance)))
    w = TekSpeakWindow(output=NullOutput(), startup_checks=False)
    w.resize(1400, 860)
    w.show()
    pump(app)
    w.ensure_backdrop() if hasattr(w, "ensure_backdrop") else None
    pump(app)
    return w
