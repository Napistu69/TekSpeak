import wave

import pytest

from tekspeak.clipboard import ClipboardWatch
from tekspeak.export import ExportCancelled, export_wav
from tekspeak.tts.engines import TestEngine


def test_watch_off_ignores():
    w = ClipboardWatch(enabled=False)
    assert not w.consider("some copied text").accept


def test_watch_accepts_new_text():
    w = ClipboardWatch(enabled=True)
    d = w.consider("  some copied text ")
    assert d.accept and d.text == "some copied text"


def test_duplicates_suppressed_when_enabled():
    w = ClipboardWatch(enabled=True, ignore_duplicates=True)
    assert w.consider("repeat me").accept
    assert not w.consider("repeat me").accept
    assert w.consider("something else").accept
    assert w.consider("repeat me").accept
    w2 = ClipboardWatch(enabled=True, ignore_duplicates=False)
    assert w2.consider("again").accept and w2.consider("again").accept


def test_min_length_and_empty():
    w = ClipboardWatch(enabled=True, min_chars=3)
    assert not w.consider("ab").accept
    assert not w.consider("  ").accept
    assert not w.consider(None).accept
    assert not w.consider("!?").accept
    assert w.consider("abc").accept


def test_own_copy_ignored():
    w = ClipboardWatch(enabled=True)
    w.own_copies.add("copied from reader")
    assert not w.consider("copied from reader").accept


def test_export_wav_valid(tmp_path):
    out = tmp_path / "speech.wav"
    seen = []
    secs = export_wav("One sentence. Two sentences! Three?", out, TestEngine(), "test-a", 1.0,
                      progress=lambda d, t: seen.append((d, t)))
    data = out.read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    with wave.open(str(out), "rb") as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2
        assert w.getnframes() > 0 and w.getframerate() == 22050
        assert abs(w.getnframes() / w.getframerate() - secs) < 0.01
    assert seen == [(1, 3), (2, 3), (3, 3)]
    assert not (tmp_path / "speech.wav.part").exists()


def test_export_speed_changes_length(tmp_path):
    a = export_wav("A fairly long sentence for the speed check.", tmp_path / "a.wav", TestEngine(), "", 0.5)
    b = export_wav("A fairly long sentence for the speed check.", tmp_path / "b.wav", TestEngine(), "", 2.0)
    assert a > b * 2      # speech scales with speed; fixed gaps between sentences do not


def test_export_cancel_and_empty(tmp_path):
    with pytest.raises(ExportCancelled):
        export_wav("One. Two.", tmp_path / "c.wav", TestEngine(), "", 1.0, cancelled=lambda: True)
    assert not (tmp_path / "c.wav").exists()
    with pytest.raises(ValueError):
        export_wav("   ", tmp_path / "d.wav", TestEngine(), "", 1.0)
