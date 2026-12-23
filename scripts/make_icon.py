"""Draws the TekSpeak icon from scratch (no third-party icon assets) and writes every size.

Design: the same rounded-square tile with the warm ember gradient as TekGrab, and a speaker glyph: a filled
speaker cone with two sound-wave arcs to its right, in warm off-white #FFF1E0 -> gold #D9A441.

Outputs (all under packaging/):
  icon/tekspeak-icon.svg, icon/tekspeak-icon-<N>.png, icon.ico, icon/tekspeak-icon-contact-sheet.png

Run:  python scripts/make_icon.py
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "packaging" / "icon"
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256, 512]
SS = 8

BASE = (0x1A, 0x0D, 0x07)
MID = (0x8E, 0x2A, 0x12)
GLOW = (0xB5, 0x48, 0x1B)
GLYPH_TOP = (0xFF, 0xF1, 0xE0)
GLYPH_BOTTOM = (0xD9, 0xA4, 0x41)

TILE_RADIUS = 56
STROKE = 20
STROKE_SMALL = 26

# speaker body on the 256 grid: back box + cone, as one filled outline
SPEAKER = [(44, 100), (76, 100), (122, 58), (122, 198), (76, 156), (44, 156)]
WAVES = [(34, 22), (62, 22)]      # (radius, stroke) arcs centred on the cone mouth


def stroke_for(size: int) -> int:
    return STROKE_SMALL if size <= 16 else STROKE


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(c)


def _lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def glyph_paths(stroke: int):
    return [SPEAKER + [SPEAKER[0]]]


_cache: dict[tuple[int, int], Image.Image] = {}


def render(size: int, stroke: int | None = None, supersample: int | None = None) -> Image.Image:
    stroke = stroke or stroke_for(size)
    SS = supersample or (16 if size <= 40 else 8 if size <= 128 else 4)
    n = size * SS
    k = n / 256.0
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))

    # tile: deep base + radial ember glow from the lower right
    # tile: deep base + radial ember glow from the lower right (computed small, scaled up smoothly)
    g = 96
    small = Image.new("RGB", (g, g), BASE)
    px = small.load()
    gx, gy = 0.80 * g, 0.95 * g
    maxd = (gx ** 2 + gy ** 2) ** 0.5 * 0.95
    for y in range(g):
        for x in range(g):
            d = ((x - gx) ** 2 + (y - gy) ** 2) ** 0.5 / maxd
            t = max(0.0, 1.0 - d)
            col = _lerp(BASE, MID, min(1.0, t * 1.35))
            col = _lerp(col, GLOW, max(0.0, (t - 0.62) / 0.38) ** 1.4)
            px[x, y] = col
    tile = small.resize((n, n), Image.BICUBIC)
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, n - 1, n - 1], radius=TILE_RADIUS * k, fill=255)
    img.paste(tile, (0, 0), mask)
    # thin warm rim so the tile edge reads on dark taskbars
    rim = ImageDraw.Draw(img)
    rim.rounded_rectangle([0.5 * k, 0.5 * k, n - 1 - 0.5 * k, n - 1 - 0.5 * k], radius=TILE_RADIUS * k,
                          outline=(0xE0, 0x8A, 0x2E, 70), width=max(1, round(2.5 * k)))

    gm = Image.new("L", (n, n), 0)
    gd = ImageDraw.Draw(gm)
    gd.polygon([(x * k, y * k) for x, y in SPEAKER], fill=255)
    cx, cy = 118 * k, 128 * k
    for r, w in WAVES:
        ww = stroke * k * (w / STROKE)
        gd.arc([cx - r * k, cy - r * k, cx + r * k, cy + r * k], -52, 52, fill=255, width=round(ww))
        for ang in (-52, 52):   # round caps
            ex, ey = cx + r * k * math.cos(math.radians(ang)), cy + r * k * math.sin(math.radians(ang))
            gd.ellipse([ex - ww / 2, ey - ww / 2, ex + ww / 2, ey + ww / 2], fill=255)

    grad = Image.new("RGB", (n, n))
    gd2 = ImageDraw.Draw(grad)
    top, bot = 58 * k, 198 * k
    for y in range(n):
        c = _lerp(GLYPH_TOP, GLYPH_BOTTOM, min(1.0, max(0.0, (y - top) / (bot - top))))
        gd2.line([(0, y), (n, y)], fill=c)
    img.paste(grad, (0, 0), gm)
    return img.resize((size, size), Image.LANCZOS)


def svg(stroke: int) -> str:
    pts = " L ".join(f"{x} {y}" for x, y in SPEAKER)
    arcs = []
    for r, w in WAVES:
        a1 = math.radians(-52)
        a2 = math.radians(52)
        x1, y1 = 118 + r * math.cos(a1), 128 + r * math.sin(a1)
        x2, y2 = 118 + r * math.cos(a2), 128 + r * math.sin(a2)
        arcs.append(f'    <path d="M {x1:.1f} {y1:.1f} A {r} {r} 0 0 1 {x2:.1f} {y2:.1f}" stroke-width="{stroke * w / STROKE:.1f}"/>')
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- TekSpeak icon, drawn from scratch by scripts/make_icon.py. TekTribe Ember. -->
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">
  <defs>
    <radialGradient id="ember" cx="0.80" cy="0.95" r="1.05">
      <stop offset="0" stop-color="{_hex(GLOW)}"/>
      <stop offset="0.40" stop-color="{_hex(MID)}"/>
      <stop offset="1" stop-color="{_hex(BASE)}"/>
    </radialGradient>
    <linearGradient id="glyph" x1="0" y1="58" x2="0" y2="198" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{_hex(GLYPH_TOP)}"/>
      <stop offset="1" stop-color="{_hex(GLYPH_BOTTOM)}"/>
    </linearGradient>
  </defs>
  <rect x="1.25" y="1.25" width="253.5" height="253.5" rx="{TILE_RADIUS}" fill="url(#ember)"
        stroke="#E08A2E" stroke-opacity="0.27" stroke-width="2.5"/>
  <polygon points="{" ".join(f"{x},{y}" for x, y in SPEAKER)}" fill="url(#glyph)" stroke="url(#glyph)"
           stroke-width="8" stroke-linejoin="round"/>
  <g fill="none" stroke="url(#glyph)" stroke-linecap="round">
{chr(10).join(arcs)}
  </g>
</svg>
"""


def write_ico(path: Path, images: dict[int, Image.Image]) -> None:
    """Multi-size ICO with PNG-compressed entries (supported by Windows Vista and later)."""
    import io
    blobs = []
    for s in sorted(images):
        b = io.BytesIO()
        images[s].save(b, "PNG", optimize=True)
        blobs.append((s, b.getvalue()))
    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries, data = b"", b""
    for s, blob in blobs:
        dim = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
        data += blob
    path.write_bytes(header + entries + data)


def contact_sheet(images: dict[int, Image.Image], path: Path) -> None:
    pad, label_h = 24, 28
    shown = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    zoom = [16, 24, 32]
    width = pad + sum(s + pad for s in shown) + sum(s * 4 + pad for s in zoom)
    height = pad + 256 + label_h + pad
    sheet = Image.new("RGB", (width, height), (0x14, 0x14, 0x14))
    d = ImageDraw.Draw(sheet)
    x = pad
    base_y = pad + 256
    for s in shown:
        sheet.paste(images[s], (x, base_y - s), images[s])
        d.text((x, base_y + 8), f"{s}px", fill=(220, 200, 180))
        x += s + pad
    for s in zoom:
        big = images[s].resize((s * 4, s * 4), Image.NEAREST)
        sheet.paste(big, (x, base_y - s * 4), big)
        d.text((x, base_y + 8), f"{s}px x4 (pixels)", fill=(220, 200, 180))
        x += s * 4 + pad
    sheet.save(path)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    images = {s: render(s) for s in SIZES}
    for s, im in images.items():
        im.save(OUT / f"tekspeak-icon-{s}.png", optimize=True)
    (OUT / "tekspeak-icon.svg").write_text(svg(STROKE), encoding="utf-8")
    (OUT / "tekspeak-icon-16.svg").write_text(svg(STROKE_SMALL), encoding="utf-8")
    write_ico(ROOT / "packaging" / "icon.ico", {s: im for s, im in images.items() if s <= 256})
    contact_sheet(images, OUT / "tekspeak-icon-contact-sheet.png")
    print("wrote", OUT, "and", ROOT / "packaging" / "icon.ico")


if __name__ == "__main__":
    main()
