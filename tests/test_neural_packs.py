import io
import tarfile
from pathlib import Path

import numpy as np
import pytest

from tekspeak.tts import packs
from tekspeak.tts.g2p import Lexicon, load_tokens, text_to_tokens
from tekspeak.tts.normalize import normalize

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / ".models" / "kokoro-int8-multi-lang-v1_0"
ARCHIVE = ROOT / ".models" / "kokoro-int8-multi-lang-v1_0.tar.bz2"
needs_model = pytest.mark.skipif(not MODEL.is_dir(), reason="neural voice pack not downloaded on this machine")


def test_normalize_numbers_money_dates():
    n = normalize("On 23 December 2026 he read 42 pages for $3.50.")
    assert "forty-two" in n and "three dollars and fifty cents" in n and "twenty twenty-six" in n
    assert not any(c.isdigit() for c in n)
    assert normalize("Napištu") == "Napistu"
    assert normalize("Visit https://overseer.ae/tools") == "Visit overseer ae tools"
    assert "fifty percent" in normalize("50% off")
    assert "first" in normalize("1st place")


@needs_model
def test_g2p_never_drops_words():
    lex = Lexicon([MODEL / "lexicon-us-en.txt"])
    valid = load_tokens(MODEL / "tokens.txt")
    toks, spelled = text_to_tokens("Napištu opened TekSpeak and read 42 pages.", lex, valid)
    s = "".join(toks)
    assert s.strip() and "tˈɛk" in s            # 'Tek' spoken as 'tech'
    assert spelled == ["Napistu"]               # unknown name spelled out, not dropped
    assert all(t == " " or all(c in valid for c in t) for t in toks)
    toks, spelled = text_to_tokens("opened walked stopping happinesses", lex, valid)
    assert spelled == []


def fake_archive(path: Path):
    with tarfile.open(path, "w:bz2") as tf:
        for name in ["model.int8.onnx", "voices.bin", "tokens.txt", "lexicon-us-en.txt", "LICENSE",
                     "espeak-ng-data/en_dict", "dict/jieba.dict.utf8"]:
            data = b"x" * 10
            info = tarfile.TarInfo(f"kokoro-int8-multi-lang-v1_0/{name}")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))


def test_pack_install_skips_espeak_and_deletes(tmp_path):
    arc = tmp_path / "p.tar.bz2"
    fake_archive(arc)
    d = packs.install_from_archive(arc, verify=False)
    names = sorted(p.name for p in d.iterdir())
    assert "espeak-ng-data" not in names and "dict" not in names
    assert packs.is_installed() and packs.installed_pack_dir() == d
    packs.delete_pack()
    assert not packs.is_installed() and not d.exists()


def test_pack_checksum_rejected(tmp_path):
    arc = tmp_path / "p.tar.bz2"
    fake_archive(arc)
    with pytest.raises(ValueError):
        packs.install_from_archive(arc, verify=True)
    assert not packs.is_installed()


def test_download_with_fake_server(tmp_path):
    arc = tmp_path / "p.tar.bz2"
    fake_archive(arc)
    payload = arc.read_bytes()

    class Resp(io.BytesIO):
        headers = {"Content-Length": str(len(payload))}
        def __enter__(self):
            return self
        def __exit__(self, *a):
            self.close()
    progress = []
    import dataclasses
    pack = dataclasses.replace(packs.KOKORO, sha256=packs.hashlib.sha256(payload).hexdigest())
    packs.download_pack(pack, progress=lambda d, t: progress.append((d, t)), opener=lambda req, timeout: Resp(payload))
    assert packs.is_installed(pack) and progress[-1][0] == len(payload)


@needs_model
def test_neural_engine_real_speech(tmp_path):
    from tekspeak.audio import write_wav
    from tekspeak.tts.engines import NeuralEngine
    e = NeuralEngine(MODEL)
    assert e.available()[0]
    assert len(e.voices()) == 28
    clip = e.synthesize("Hello there, this is TekSpeak reading 42 pages.", "af_heart", 1.0)
    assert clip.sample_rate == 24000 and clip.seconds > 1.5
    assert float(np.abs(clip.samples).max()) > 0.05
    fast = e.synthesize("Hello there, this is TekSpeak reading 42 pages.", "bm_george", 2.0)
    assert fast.seconds < clip.seconds
    out = tmp_path / "n.wav"
    write_wav(out, [clip])
    assert out.read_bytes()[:4] == b"RIFF"
