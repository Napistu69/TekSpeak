import pytest
from gui_helpers import get_app, make_window, pump

from tekspeak.gui.theme import DEFAULT_THEME, JUNGLE, THEMES, band
from tekspeak.gui.theme.band import needs_band


@pytest.fixture(scope="module")
def app():
    return get_app()


def test_ember_is_default():
    assert DEFAULT_THEME == "ember"
    assert THEMES["ember"].label == "Ember"
    assert not any(t.label == "TekTribe Ember" for t in THEMES.values())


def test_jungle_preset_values():
    assert (JUNGLE.text, JUNGLE.accent, JUNGLE.base_top, JUNGLE.action) == ("#FFFFFF", "#55FF00", "#00AA00", "#00FF7F")
    assert needs_band(JUNGLE)
    assert [k for k, t in THEMES.items() if needs_band(t)] == ["jungle"]


def _grabs(w, app):
    out = {}
    for page in ("reader", "voices", "about"):
        w.navigate(page)
        pump(app, 0.3)
        out[page] = w.grab().toImage()
    return out


def test_ember_not_changed_by_band(app, monkeypatch):
    w = make_window(app, "ember")
    with_band = _grabs(w, app)
    monkeypatch.setattr(band, "paint_band", lambda *a, **k: None)
    w.rebuild()
    pump(app, 0.3)
    without = _grabs(w, app)
    w.close()
    assert [p for p in with_band if with_band[p] != without[p]] == []


def test_jungle_band_is_painted(app, monkeypatch):
    w = make_window(app, "jungle")
    with_band = _grabs(w, app)
    monkeypatch.setattr(band, "paint_band", lambda *a, **k: None)
    w.rebuild()
    pump(app, 0.3)
    without = _grabs(w, app)
    w.close()
    assert any(with_band[p] != without[p] for p in with_band), "Jungle should show the soft band"


def test_split_title(app):
    w = make_window(app)
    assert w.split_prefix == "Tek" and w.app_name == "TekSpeak"
    from tekspeak.gui.theme.brand import split_name
    assert split_name("TekSpeak") == ("Tek", "Speak")
    w.close()


def _check_large(app, theme):
    w = make_window(app, theme, font_size=28, ui_scale=200)
    w.resize(1500, 1000)
    pump(app, 0.5)
    long_path = "C:\\Users\\napistu\\Documents\\TekTribe\\Library\\Books\\Collected\\Volume 12\\" + "very-long-file-name-" * 8 + ".pdf"
    w.doc_name = long_path
    w.status(f"Opened {long_path} (120 sentences). " + "More detail about the file. " * 12)
    w.status_strip.set_left(long_path)
    pump(app, 0.4)
    r = w.reader
    strip = w.status_strip
    ok = {
        "reader_height": r.edit.height(),
        "reader_min": r.edit.minimumHeight(),
        "strip_height": strip.height(),
        "strip_cap": strip.maximumHeight(),
        "lines": strip.shown_lines(),
        "window": w.height(),
    }
    tip = strip.status.toolTip()
    shown = strip.status.text()
    w.close()
    return ok, tip, shown, long_path


TOTAL = 0


@pytest.mark.parametrize("theme", ["ember", "jungle"])
def test_large_text_layout(app, theme):
    ok, tip, shown, path = _check_large(app, theme)
    assert ok["lines"] <= 3, ok
    assert ok["strip_height"] <= ok["strip_cap"], ok
    assert ok["reader_height"] >= ok["reader_min"], ok
    assert ok["reader_height"] > ok["window"] * 0.35, ok
    assert tip == "" or path in tip
    assert "\u2026" in shown or tip == ""
