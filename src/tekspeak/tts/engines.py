"""Speech engines. Every engine turns one sentence into an AudioClip, so playback, highlighting and
WAV export work the same way for all of them.

  neural   offline Kokoro-82M (Apache-2.0) through sherpa-onnx (Apache-2.0), no espeak-ng
  windows  the voices built into Windows (SAPI 5), through comtypes (MIT)
  test     a silent test voice for automated checks (no sound hardware or downloads needed)
"""
from __future__ import annotations

import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..audio import AudioClip, read_wav


class EngineError(Exception):
    """Message is safe to show to the user."""


@dataclass(frozen=True)
class Voice:
    id: str
    name: str


class Engine:
    id = ""
    name = ""

    def available(self) -> tuple[bool, str]:
        return True, ""

    def voices(self) -> list[Voice]:
        return []

    def synthesize(self, text: str, voice: str, speed: float) -> AudioClip:
        raise NotImplementedError


class TestEngine(Engine):
    """Silent 'speech': a soft tone whose length follows the text and speed. Deterministic."""
    id = "test"
    name = "Test voice (silent tone)"
    RATE = 22050

    def voices(self) -> list[Voice]:
        return [Voice("test-a", "Test voice A"), Voice("test-b", "Test voice B")]

    def synthesize(self, text: str, voice: str, speed: float) -> AudioClip:
        words = max(1, len(text.split()))
        secs = 0.06 * words / max(0.1, speed)
        t = np.arange(int(secs * self.RATE)) / self.RATE
        freq = 330.0 if voice != "test-b" else 440.0
        return AudioClip((0.2 * np.sin(2 * np.pi * freq * t)).astype(np.float32), self.RATE)


class NeuralEngine(Engine):
    id = "neural"
    name = "Offline neural voice (Kokoro)"

    def __init__(self, pack_dir: Path | None = None, threads: int = 2):
        self._pack_dir = pack_dir
        self._threads = threads
        self._tts = None
        self._lex = None
        self._valid: set[str] | None = None
        self._lock = threading.Lock()

    def pack_dir(self) -> Path | None:
        if self._pack_dir is not None:
            return self._pack_dir if (self._pack_dir / "model.int8.onnx").is_file() else None
        from .packs import installed_pack_dir
        return installed_pack_dir()

    def available(self) -> tuple[bool, str]:
        try:
            import sherpa_onnx  # noqa: F401
        except Exception:  # noqa: BLE001
            return False, "The offline neural engine is not installed."
        if self.pack_dir() is None:
            return False, "No neural voice pack yet. Download one in Settings, under Voices."
        return True, ""

    def voices(self) -> list[Voice]:
        from .packs import KOKORO_EN_VOICES
        return [Voice(v, describe_voice(v)) for v in KOKORO_EN_VOICES]

    def _load(self):
        if self._tts is not None:
            return
        ok, why = self.available()
        if not ok:
            raise EngineError(why)
        import sherpa_onnx
        from .g2p import Lexicon, load_tokens
        d = self.pack_dir()
        lex_files = [p for p in (d / "lexicon-us-en.txt",) if p.is_file()]
        kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=str(d / "model.int8.onnx"), voices=str(d / "voices.bin"), tokens=str(d / "tokens.txt"),
            lexicon=",".join(str(p) for p in lex_files), data_dir="")
        cfg = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(kokoro=kokoro, num_threads=self._threads))
        self._tts = sherpa_onnx.OfflineTts(cfg)
        self._lex = Lexicon(lex_files)
        self._valid = load_tokens(d / "tokens.txt")
        self._sherpa = sherpa_onnx

    def synthesize(self, text: str, voice: str, speed: float) -> AudioClip:
        from .g2p import text_to_tokens
        from .packs import KOKORO_EN_VOICES
        with self._lock:
            self._load()
            tokens, _ = text_to_tokens(text, self._lex, self._valid)
            rate = 24000
            if not any(t.strip() and t not in ",.!?;:" for t in tokens):
                return AudioClip(np.zeros(int(0.05 * rate), dtype=np.float32), rate)
            sid = KOKORO_SPEAKER_IDS.get(voice, KOKORO_SPEAKER_IDS["af_heart"])
            gen = self._sherpa.GenerationConfig()
            gen.sid = sid
            gen.speed = float(speed)
            gen.tokens = [tokens]
            audio = self._tts.generate("", gen)
            samples = np.asarray(audio.samples, dtype=np.float32)
            if len(samples) == 0:
                samples = np.zeros(int(0.05 * audio.sample_rate), dtype=np.float32)
            return AudioClip(samples, int(audio.sample_rate))


KOKORO_SPEAKER_IDS = {
    "af_alloy": 0, "af_aoede": 1, "af_bella": 2, "af_heart": 3, "af_jessica": 4, "af_kore": 5, "af_nicole": 6,
    "af_nova": 7, "af_river": 8, "af_sarah": 9, "af_sky": 10, "am_adam": 11, "am_echo": 12, "am_eric": 13,
    "am_fenrir": 14, "am_liam": 15, "am_michael": 16, "am_onyx": 17, "am_puck": 18, "am_santa": 19,
    "bf_alice": 20, "bf_emma": 21, "bf_isabella": 22, "bf_lily": 23, "bm_daniel": 24, "bm_fable": 25,
    "bm_george": 26, "bm_lewis": 27,
}


def describe_voice(v: str) -> str:
    accent = {"a": "American", "b": "British"}.get(v[:1], "")
    gender = {"f": "female", "m": "male"}.get(v[1:2], "")
    return f"{v.split('_', 1)[-1].capitalize()} ({accent} {gender})".replace("  ", " ")


class WindowsEngine(Engine):
    """Windows built-in SAPI 5 voices. Each sentence is written to a temporary WAV with SpFileStream, then
    played by TekSpeak's own player, so pause, resume, highlighting and export behave like the neural voice."""
    id = "windows"
    name = "Windows built-in voices"

    def __init__(self):
        self._lock = threading.Lock()

    def available(self) -> tuple[bool, str]:
        if sys.platform != "win32":
            return False, "Windows voices are only available on Windows."
        try:
            import comtypes.client  # noqa: F401
        except Exception:  # noqa: BLE001
            return False, "The Windows voice helper (comtypes) is missing."
        return True, ""

    @staticmethod
    def _voice():
        import comtypes
        import comtypes.client
        try:
            comtypes.CoInitialize()
        except OSError:
            pass
        return comtypes.client.CreateObject("SAPI.SpVoice")

    def voices(self) -> list[Voice]:
        if not self.available()[0]:
            return []
        try:
            toks = self._voice().GetVoices()
            return [Voice(toks.Item(i).Id, toks.Item(i).GetDescription()) for i in range(toks.Count)]
        except Exception:  # noqa: BLE001
            return []

    @staticmethod
    def sapi_rate(speed: float) -> int:
        import math
        return max(-10, min(10, int(round(10 * math.log2(max(0.1, speed))))))

    def synthesize(self, text: str, voice: str, speed: float) -> AudioClip:
        ok, why = self.available()
        if not ok:
            raise EngineError(why)
        import comtypes.client
        with self._lock:
            sp = self._voice()
            if voice:
                toks = sp.GetVoices()
                for i in range(toks.Count):
                    if toks.Item(i).Id == voice:
                        sp.Voice = toks.Item(i)
                        break
            sp.Rate = self.sapi_rate(speed)
            sp.Volume = 100
            tmp = Path(tempfile.mkdtemp(prefix="tekspeak-sapi-")) / "s.wav"
            stream = comtypes.client.CreateObject("SAPI.SpFileStream")
            try:
                stream.Open(str(tmp), 3, False)       # SSFMCreateForWrite
                sp.AudioOutputStream = stream
                sp.Speak(text, 0)
            finally:
                stream.Close()
            try:
                clip = read_wav(tmp)
            finally:
                try:
                    tmp.unlink()
                    tmp.parent.rmdir()
                except OSError:
                    pass
            return clip


def make_engine(engine_id: str) -> Engine:
    if engine_id == "windows":
        return WindowsEngine()
    if engine_id == "test":
        return TestEngine()
    return NeuralEngine()
