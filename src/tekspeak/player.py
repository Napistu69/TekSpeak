"""Playback controller: play / pause / resume / stop / previous / next / jump, with sentence highlighting.

States: stopped -> preparing -> playing <-> paused -> stopped (or finished).
Synthesis runs on one worker thread and stays one sentence ahead; the audio output calls back when a
sentence ends. Callbacks that arrive from other threads are handed to the GUI thread through `dispatch`.
No Qt in here, so the whole state machine is testable without a window.
"""
from __future__ import annotations

import queue
import threading
from typing import Callable

from .audio import AudioClip, silence
from .sentences import Sentence, split_sentences
from .settings import clamp_speed, clamp_volume
from .tts.engines import Engine, EngineError

STOPPED, PREPARING, PLAYING, PAUSED = "stopped", "preparing", "playing", "paused"
GAP_SECONDS = 0.12


class Player:
    def __init__(self, engine: Engine, output, voice: str = "", speed: float = 1.0, volume: int = 100,
                 dispatch: Callable[[Callable[[], None]], None] | None = None):
        self.engine = engine
        self.output = output
        self.voice = voice
        self.speed = clamp_speed(speed)
        self.volume = clamp_volume(volume)
        self.dispatch = dispatch or (lambda fn: fn())
        self.text = ""
        self.sentences: list[Sentence] = []
        self.index = 0
        self.state = STOPPED
        self.finished = False
        self.error = ""
        self.on_change: Callable[[], None] = lambda: None
        self._cache: dict[tuple, AudioClip] = {}
        self._jobs: queue.Queue = queue.Queue()
        self._pending: set[tuple] = set()
        self._lock = threading.Lock()
        self._gen = 0                      # bumps whenever playback is redirected; stale results are ignored
        self._worker = threading.Thread(target=self._work, daemon=True, name="tekspeak-synth")
        self._worker.start()
        output.set_volume(self.volume / 100)

    # ---- content -------------------------------------------------------------------------------------
    def set_text(self, text: str) -> None:
        self.stop()
        self.text = text
        self.sentences = split_sentences(text)
        self.index = 0
        self.finished = False
        self._notify()

    def set_engine(self, engine: Engine, voice: str) -> None:
        was = self.state
        idx = self.index
        self.stop()
        self.engine, self.voice = engine, voice
        with self._lock:
            self._cache.clear()
        if was in (PLAYING, PREPARING, PAUSED):
            self.play(idx)

    def set_voice(self, voice: str) -> None:
        if voice != self.voice:
            self.set_engine(self.engine, voice)

    def set_speed(self, speed: float) -> None:
        speed = clamp_speed(speed)
        if speed == self.speed:
            return
        self.speed = speed
        if self.state in (PLAYING, PREPARING, PAUSED):
            idx = self.index
            self._halt()
            self._start(idx)
        else:
            self._notify()

    def set_volume(self, volume: int) -> None:
        self.volume = clamp_volume(volume)
        self.output.set_volume(self.volume / 100)
        self._notify()

    # ---- transport -----------------------------------------------------------------------------------
    def play(self, index: int | None = None) -> None:
        if not self.sentences:
            self.error = "There is nothing to read yet."
            self._notify()
            return
        if self.state == PAUSED and index is None:
            self.resume()
            return
        if self.state in (PLAYING, PREPARING) and index is None:
            return
        if index is None and self.finished:
            self.index = 0
        start = self.index if index is None else index
        if self.state != STOPPED:
            self._halt()
        self._start(start)

    def pause(self) -> None:
        if self.state == PLAYING:
            self.output.pause()
            self.state = PAUSED
            self._notify()
        elif self.state == PREPARING:
            self.state = PAUSED          # will hold when the sentence is ready
            self._notify()

    def resume(self) -> None:
        if self.state != PAUSED:
            return
        if self._waiting_to_start:
            self._waiting_to_start = False
            self.state = PREPARING
            self._request(self.index, play_when_ready=True)
        else:
            self.output.resume()
            self.state = PLAYING
        self._notify()

    def toggle(self) -> None:
        if self.state == PLAYING or self.state == PREPARING:
            self.pause()
        elif self.state == PAUSED:
            self.resume()
        else:
            self.play()

    def stop(self) -> None:
        if self.state != STOPPED:
            self._halt()
        self.finished = False
        self._notify()

    def next(self) -> None:
        self._move(self.index + 1)

    def prev(self) -> None:
        self._move(self.index - 1)

    def jump(self, index: int) -> None:
        """Click on a sentence: read from there (starts playing even if stopped)."""
        if 0 <= index < len(self.sentences):
            if self.state != STOPPED:
                self._halt()
            self._start(index)

    def _move(self, index: int) -> None:
        if not self.sentences:
            return
        index = max(0, min(len(self.sentences) - 1, index))
        active = self.state != STOPPED
        if active:
            self._halt()
            self._start(index)
        else:
            self.index = index
            self.finished = False
            self._notify()

    # ---- internals -----------------------------------------------------------------------------------
    _waiting_to_start = False

    def _halt(self) -> None:
        self._gen += 1
        self.output.stop()
        self.state = STOPPED
        self._waiting_to_start = False

    def _start(self, index: int) -> None:
        self.index = max(0, min(len(self.sentences) - 1, index))
        self.finished = False
        self.error = ""
        self.state = PREPARING
        self._notify()
        self._request(self.index, play_when_ready=True)
        if self.index + 1 < len(self.sentences):
            self._request(self.index + 1, play_when_ready=False)

    def _key(self, index: int) -> tuple:
        return (self.engine.id, self.voice, self.speed, self.sentences[index].text)

    def _request(self, index: int, play_when_ready: bool) -> None:
        key = self._key(index)
        with self._lock:
            clip = self._cache.get(key)
        if clip is not None:
            if play_when_ready:
                self._ready(self._gen, index, clip, None)
            return
        with self._lock:
            if key in self._pending and not play_when_ready:
                return
            self._pending.add(key)
        self._jobs.put((self._gen, index, key, play_when_ready, self.engine, self.voice, self.speed))

    def _work(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            gen, index, key, play_when_ready, engine, voice, speed = job
            clip, err = None, None
            try:
                clip = engine.synthesize(key[3], voice, speed)
                gap = silence(GAP_SECONDS, clip.sample_rate)
                clip = AudioClip(__import__("numpy").concatenate([clip.samples, gap.samples]), clip.sample_rate)
            except EngineError as exc:
                err = str(exc)
            except Exception as exc:  # noqa: BLE001
                err = f"Could not make speech: {exc}"
            with self._lock:
                self._pending.discard(key)
                if clip is not None:
                    self._cache[key] = clip
                    if len(self._cache) > 64:
                        self._cache.pop(next(iter(self._cache)))
            if play_when_ready:
                self.dispatch(lambda g=gen, i=index, c=clip, e=err: self._ready(g, i, c, e))

    def _ready(self, gen: int, index: int, clip: AudioClip | None, err: str | None) -> None:
        if gen != self._gen or index != self.index or self.state not in (PREPARING, PAUSED):
            return
        if err or clip is None:
            self.error = err or "Could not make speech."
            self._halt()
            self._notify()
            return
        hold = self.state == PAUSED
        self.output.play(clip, lambda g=gen: self.dispatch(lambda: self._ended(g)))
        if hold:
            self.output.pause()
            self._waiting_to_start = False
        else:
            self.state = PLAYING
        self._notify()

    def _ended(self, gen: int) -> None:
        if gen != self._gen or self.state not in (PLAYING, PAUSED):
            return
        if self.index + 1 >= len(self.sentences):
            self._halt()
            self.finished = True
            self._notify()
            return
        paused = self.state == PAUSED
        self.index += 1
        self.state = PAUSED if paused else PREPARING
        self._waiting_to_start = paused
        self._notify()
        if not paused:
            self._request(self.index, play_when_ready=True)
        if self.index + 1 < len(self.sentences):
            self._request(self.index + 1, play_when_ready=False)

    def _notify(self) -> None:
        try:
            self.on_change()
        except Exception:  # noqa: BLE001 - a GUI error must not kill playback
            pass

    def close(self) -> None:
        self.stop()
        self._jobs.put(None)
        self.output.close()

    @property
    def current(self) -> Sentence | None:
        if self.state == STOPPED and not self.finished:
            return self.sentences[self.index] if self.sentences and self.index else None
        return self.sentences[self.index] if self.sentences else None
