from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .. import paths
from ..branding import APP_NAME, APP_USER_MODEL_ID, APP_VERSION, ORG_NAME
from .theme.manager import install
from .theme.wheel import install_wheel_router


def set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:  # noqa: BLE001
        pass


def main(argv: list[str] | None = None) -> int:
    set_windows_app_id()
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(ORG_NAME)
    app.setStyle("Fusion")
    icon = paths.app_icon_path()
    if icon is not None:
        from PySide6.QtGui import QIcon
        app.setWindowIcon(QIcon(str(icon)))
    install(paths.config_dir())
    install_wheel_router()
    from .window import TekSpeakWindow
    win = TekSpeakWindow()
    win.show()
    files = [a for a in (argv or []) if not a.startswith("-")]
    if files:
        win.open_file(files[0])
    return app.exec()
