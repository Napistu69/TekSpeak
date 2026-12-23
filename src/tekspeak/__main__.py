"""Entry point: GUI by default; --diagnose [out.json], --smoke-gui and --version for checks."""
from __future__ import annotations

import sys

from .branding import APP_NAME, APP_VERSION


def _safe_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    _safe_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--diagnose"]:
        from .diagnose import run
        return run(argv[1] if len(argv) > 1 else None)
    if argv[:1] == ["--smoke-gui"]:
        from .diagnose import smoke_gui
        return smoke_gui()
    if argv[:1] in (["--version"], ["-V"]):
        print(f"{APP_NAME} {APP_VERSION}")
        return 0
    if argv[:1] in (["--help"], ["-h"]):
        print(f"{APP_NAME} {APP_VERSION}\n  (no options)        open the reader\n  --diagnose [FILE]   self-check, prints JSON"
              "\n  --smoke-gui         open and close the window offscreen\n  --version")
        return 0
    from .gui.app import main as gui_main
    return gui_main(argv)


if __name__ == "__main__":
    sys.exit(main())
