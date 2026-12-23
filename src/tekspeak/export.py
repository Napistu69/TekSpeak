"""Save to Audio: turn text into a 16-bit WAV on a worker thread, with progress and cancel."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from .audio import AudioClip, silence, write_wav
from .sentences import split_sentences
from .tts.engines import Engine


class ExportCancelled(Exception):
    pass


def export_wav(text: str, path: str | Path, engine: Engine, voice: str, speed: float,
               progress: Callable[[int, int], None] | None = None,
               cancelled: Callable[[], bool] | None = None) -> float:
    """Returns the length in seconds. Raises ExportCancelled or the engine's error."""
    sentences = split_sentences(text)
    if not sentences:
        raise ValueError("There is no text to save.")
    clips: list[AudioClip] = []
    for i, s in enumerate(sentences):
        if cancelled and cancelled():
            raise ExportCancelled()
        clip = engine.synthesize(s.text, voice, speed)
        clips.append(clip)
        clips.append(silence(0.15, clip.sample_rate))
        if progress:
            progress(i + 1, len(sentences))
    if cancelled and cancelled():
        raise ExportCancelled()
    tmp = Path(str(path) + ".part")
    secs = write_wav(tmp, clips)
    tmp.replace(path)
    return secs


class ExportJob:
    """Runs export_wav on a thread. Callbacks may come from that thread; the GUI wraps them."""

    def __init__(self, text, path, engine, voice, speed, on_progress=None, on_done=None):
        self.args = (text, path, engine, voice, speed)
        self.on_progress = on_progress or (lambda d, t: None)
        self.on_done = on_done or (lambda ok, msg, secs: None)
        self._cancel = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name="tekspeak-export")

    def start(self) -> None:
        self.thread.start()

    def cancel(self) -> None:
        self._cancel.set()

    def _run(self) -> None:
        try:
            secs = export_wav(*self.args, progress=self.on_progress, cancelled=self._cancel.is_set)
            self.on_done(True, str(self.args[1]), secs)
        except ExportCancelled:
            self.on_done(False, "cancelled", 0.0)
        except Exception as exc:  # noqa: BLE001
            self.on_done(False, str(exc), 0.0)
