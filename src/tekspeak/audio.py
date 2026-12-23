"""Audio pieces, WAV writing (16-bit PCM, Python's own wave module) and playback outputs."""
from __future__ import annotations

import threading
import wave
from dataclasses import dataclass, field
from typing import Callable

import numpy as np


@dataclass
class AudioClip:
    samples: np.ndarray            # float32 mono, -1..1
    sample_rate: int

    @property
    def seconds(self) -> float:
        return len(self.samples) / self.sample_rate if self.sample_rate else 0.0


def silence(seconds: float, sample_rate: int) -> AudioClip:
    return AudioClip(np.zeros(max(0, int(seconds * sample_rate)), dtype=np.float32), sample_rate)


def resample(clip: AudioClip, rate: int) -> AudioClip:
    if clip.sample_rate == rate or len(clip.samples) == 0:
        return AudioClip(clip.samples, rate)
    n = int(round(len(clip.samples) * rate / clip.sample_rate))
    x = np.linspace(0, len(clip.samples) - 1, n)
    return AudioClip(np.interp(x, np.arange(len(clip.samples)), clip.samples).astype(np.float32), rate)


def to_int16(samples: np.ndarray) -> np.ndarray:
    return (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")


def write_wav(path, clips: list[AudioClip], sample_rate: int | None = None) -> float:
    """Join clips (resampling to the first clip's rate if needed) into a 16-bit mono WAV. Returns seconds."""
    rate = sample_rate or (clips[0].sample_rate if clips else 24000)
    parts = [to_int16(resample(c, rate).samples) for c in clips]
    data = np.concatenate(parts) if parts else np.zeros(0, dtype="<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())
    return len(data) / rate


def read_wav(path) -> AudioClip:
    with wave.open(str(path), "rb") as w:
        ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if width == 2:
        a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        a = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        a = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width {width}")
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return AudioClip(a.astype(np.float32), rate)


class NullOutput:
    """Deterministic output for tests: plays nothing, remembers what was asked, and finishes when told."""

    realtime = False

    def __init__(self):
        self.played: list[AudioClip] = []
        self.state = "idle"
        self.volume = 1.0
        self._done: Callable[[], None] | None = None

    def play(self, clip: AudioClip, on_done: Callable[[], None]) -> None:
        self.played.append(clip)
        self._done = on_done
        self.state = "playing"

    def pause(self) -> None:
        if self.state == "playing":
            self.state = "paused"

    def resume(self) -> None:
        if self.state == "paused":
            self.state = "playing"

    def stop(self) -> None:
        self.state = "idle"
        self._done = None

    def set_volume(self, v: float) -> None:
        self.volume = v

    def finish(self) -> None:
        """Pretend the current clip reached its end."""
        cb, self._done = self._done, None
        self.state = "idle"
        if cb:
            cb()

    def close(self) -> None:
        self.stop()


class SoundDeviceOutput:
    """Real playback through sounddevice (MIT) and PortAudio (MIT). Pause keeps the position."""

    realtime = True

    def __init__(self):
        import sounddevice as sd  # noqa: F401  (raises if no audio backend)
        self._sd = sd
        self._lock = threading.Lock()
        self._stream = None
        self._data = np.zeros(0, dtype=np.float32)
        self._pos = 0
        self._paused = False
        self._done: Callable[[], None] | None = None
        self.volume = 1.0

    def play(self, clip: AudioClip, on_done: Callable[[], None]) -> None:
        self.stop()
        data = np.ascontiguousarray(clip.samples, dtype=np.float32)
        with self._lock:
            self._data, self._pos, self._paused, self._done = data, 0, False, on_done

        finished = threading.Event()

        def callback(outdata, frames, _time, _status):
            with self._lock:
                if self._paused:
                    outdata.fill(0)
                    return
                chunk = self._data[self._pos:self._pos + frames]
                n = len(chunk)
                outdata[:n, 0] = chunk * self.volume
                if n < frames:
                    outdata[n:, 0] = 0
                self._pos += n
                if self._pos >= len(self._data):
                    raise self._sd.CallbackStop

        def on_finished():
            finished.set()

        stream = self._sd.OutputStream(samplerate=clip.sample_rate, channels=1, dtype="float32",
                                       callback=callback, finished_callback=on_finished)
        self._stream = stream
        stream.start()

        def waiter():
            finished.wait()
            with self._lock:
                natural = self._stream is stream and self._pos >= len(self._data)
                cb = self._done if natural else None
                if natural:
                    self._done = None
            if cb:
                cb()
        threading.Thread(target=waiter, daemon=True).start()

    def pause(self) -> None:
        with self._lock:
            self._paused = True

    def resume(self) -> None:
        with self._lock:
            self._paused = False

    def stop(self) -> None:
        s = self._stream
        with self._lock:
            self._stream = None
            self._done = None
        if s is not None:
            try:
                s.abort()
                s.close()
            except Exception:  # noqa: BLE001
                pass

    def set_volume(self, v: float) -> None:
        with self._lock:
            self.volume = max(0.0, min(1.0, v))

    def close(self) -> None:
        self.stop()


def default_output():
    try:
        return SoundDeviceOutput()
    except Exception:  # noqa: BLE001 - no audio device or library: stay silent rather than crash
        return NullOutput()
