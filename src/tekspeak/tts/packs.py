"""Offline neural voice packs: download into the user's local app data folder, check, unpack, delete.

The Kokoro archive from the sherpa-onnx project also contains an espeak-ng-data folder (GPL-3.0). TekSpeak
never uses it and never unpacks it: only the files listed in KEEP are written to disk.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tarfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import paths

KOKORO_EN_VOICES = [
    "af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica", "af_kore", "af_nicole", "af_nova", "af_river",
    "af_sarah", "af_sky", "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael", "am_onyx",
    "am_puck", "am_santa", "bf_alice", "bf_emma", "bf_isabella", "bf_lily", "bm_daniel", "bm_fable",
    "bm_george", "bm_lewis",
]


@dataclass(frozen=True)
class Pack:
    id: str
    name: str
    url: str
    sha256: str
    size: int
    folder: str
    keep: tuple[str, ...]
    license: str


KOKORO = Pack(
    id="kokoro-int8-multi-lang-v1_0",
    name="Kokoro neural voices (English, 28 voices, about 132 MB download)",
    url="https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-int8-multi-lang-v1_0.tar.bz2",
    sha256="72c347230107ef8a31098ec4d468a605244beef5f1ed00db97efa13518800653",
    size=132353410,
    folder="kokoro-int8-multi-lang-v1_0",
    keep=("model.int8.onnx", "voices.bin", "tokens.txt", "lexicon-us-en.txt", "lexicon-gb-en.txt", "LICENSE"),
    license="Apache-2.0",
)
PACKS = {KOKORO.id: KOKORO}
REQUIRED = ("model.int8.onnx", "voices.bin", "tokens.txt", "lexicon-us-en.txt")


def pack_path(pack: Pack = KOKORO) -> Path:
    return paths.voices_dir() / pack.folder


def is_installed(pack: Pack = KOKORO) -> bool:
    d = pack_path(pack)
    return all((d / f).is_file() for f in REQUIRED)


def installed_pack_dir() -> Path | None:
    return pack_path() if is_installed() else None


def installed_size(pack: Pack = KOKORO) -> int:
    d = pack_path(pack)
    return sum(p.stat().st_size for p in d.rglob("*") if p.is_file()) if d.is_dir() else 0


def delete_pack(pack: Pack = KOKORO) -> None:
    shutil.rmtree(pack_path(pack), ignore_errors=True)


class DownloadCancelled(Exception):
    pass


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def extract_kept(archive: Path, dest: Path, pack: Pack = KOKORO) -> list[str]:
    """Unpack only pack.keep from the archive into dest (folder pack.folder). Returns the files written."""
    written = []
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:bz2") as tf:
        for m in tf:
            if not m.isfile():
                continue
            parts = Path(m.name).parts
            if len(parts) != 2 or parts[0] != pack.folder or parts[1] not in pack.keep:
                continue
            if ".." in parts:
                continue
            src = tf.extractfile(m)
            if src is None:
                continue
            out = dest / parts[1]
            with open(out, "wb") as fh:
                shutil.copyfileobj(src, fh)
            written.append(parts[1])
    return written


def install_from_archive(archive: Path, pack: Pack = KOKORO, verify: bool = True) -> Path:
    if verify and sha256_of(archive) != pack.sha256:
        raise ValueError("The downloaded voice pack is damaged (checksum does not match). Please try again.")
    final = pack_path(pack)
    staging = final.with_name(final.name + ".part")
    shutil.rmtree(staging, ignore_errors=True)
    written = extract_kept(archive, staging, pack)
    missing = [f for f in REQUIRED if f not in written]
    if missing:
        shutil.rmtree(staging, ignore_errors=True)
        raise ValueError("The voice pack is missing files: " + ", ".join(missing))
    if final.is_symlink() or final.is_file():
        final.unlink()
    else:
        shutil.rmtree(final, ignore_errors=True)
    os.replace(staging, final)
    return final


def download_pack(pack: Pack = KOKORO, progress: Callable[[int, int], None] | None = None,
                  cancelled: Callable[[], bool] | None = None, opener=None) -> Path:
    """Download, verify and install a pack. progress(done_bytes, total_bytes)."""
    tmp = paths.voices_dir() / (pack.id + ".download")
    req = urllib.request.Request(pack.url, headers={"User-Agent": "TekSpeak voice manager"})
    open_url = opener or urllib.request.urlopen
    done = 0
    try:
        with open_url(req, timeout=30) as resp, open(tmp, "wb") as fh:
            total = int(resp.headers.get("Content-Length") or pack.size)
            while True:
                if cancelled and cancelled():
                    raise DownloadCancelled()
                block = resp.read(1 << 18)
                if not block:
                    break
                fh.write(block)
                done += len(block)
                if progress:
                    progress(done, total)
        return install_from_archive(tmp, pack)
    finally:
        tmp.unlink(missing_ok=True)
