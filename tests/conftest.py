import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKSPEAK_CONFIG_DIR", str(tmp_path / "config"))
    data = tmp_path / "data"
    monkeypatch.setenv("TEKSPEAK_DATA_DIR", str(data))
    yield tmp_path
