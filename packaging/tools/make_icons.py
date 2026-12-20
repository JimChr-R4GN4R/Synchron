#!/usr/bin/env python3
"""Make every icon of Synchron from one vector design.

The icon: two white waves on a blue rounded square. The faded wave is the dub before it is synced, the
white one after: shifted on the left, one wave on the right. Every size is drawn from the vector, not
scaled down from one picture, so it stays sharp from 16 px (Windows) to 1024 px (Mac Dock).

Writes:  logo.svg (the vector) · logo.png (1024 px, the icon the app shows
         while it runs) · logo.ico (16-256 px) · packaging/windows/logo.ico (the .exe)
         · packaging/mac/Synchron.icns (the .app)
Needs:   rsvg-convert (apt: librsvg2-bin / brew: librsvg), Pillow.
Usage:   python3 packaging/tools/make_icons.py
"""
from __future__ import annotations

import io
import math
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]
ICNS_SIZES = [16, 32, 64, 128, 256, 512, 1024]
BLUE = ("#0A84FF", "#30D5C8")          # gradient, top left -> bottom right


def _wave(phase: float, amp=150.0, cycles=1.5, x0=240.0, x1=784.0, n=160) -> list[tuple[float, float]]:
    """A sine that loses its phase shift from left to right (two waves that become one)."""
    pts = []
    for i in range(n + 1):
        t = i / n
        a = amp * (1 - 0.15 * t)
        pts.append((x0 + (x1 - x0) * t, a * math.sin(t * cycles * 2 * math.pi + phase * (1 - t) ** 1.5)))
    return pts


def icon_svg(size: int = 1024, mac: bool = False) -> str:
    """The icon as SVG. Mac: Apple's grid (824 px square in 1024, soft shadow). Otherwise the square fills
    the canvas (small Windows sizes need every pixel), with slightly thicker waves below 64 px."""
    before, after = _wave(1.5), _wave(0.0)
    ys = [y for _, y in before + after]
    xs = [x for x, _ in before + after]
    dx, dy = 512 - (max(xs) + min(xs)) / 2, 512 - (max(ys) + min(ys)) / 2

    def path(pts):
        return "M " + " L ".join(f"{x + dx:.1f},{y + dy:.1f}" for x, y in pts)

    t0, ts, r = (100, 824, 185) if mac else (0, 1024, 184)
    width = 60 if size >= 64 else 75
    shadow = ('<filter id="s" x="-10%" y="-10%" width="120%" height="125%"><feDropShadow dx="0" dy="10" '
              'stdDeviation="14" flood-opacity="0.28"/></filter>') if mac else ""
    filt = ' filter="url(#s)"' if mac else ""
    line = f'fill="none" stroke="#FFFFFF" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 1024 1024">'
            f'<title>Synchron</title><defs>{shadow}<linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{BLUE[0]}"/><stop offset="1" stop-color="{BLUE[1]}"/></linearGradient>'
            f'</defs><rect x="{t0}" y="{t0}" width="{ts}" height="{ts}" rx="{r}" fill="url(#g)"{filt}/>'
            f'<path d="{path(before)}" {line} stroke-opacity="0.45"/><path d="{path(after)}" {line}/></svg>\n')


def render(size: int, mac: bool) -> Image.Image:
    png = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size)], input=icon_svg(size, mac).encode(),
                         capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def save_ico(path: Path) -> None:
    imgs = [render(s, mac=False) for s in ICO_SIZES]
    imgs[-1].save(path, format="ICO", sizes=[(s, s) for s in ICO_SIZES], append_images=imgs[:-1])


def main() -> int:
    if not shutil.which("rsvg-convert"):
        print("rsvg-convert not found (apt install librsvg2-bin / brew install librsvg)", file=sys.stderr)
        return 1
    (ROOT / "logo.svg").write_text(icon_svg(), encoding="utf-8")
    render(1024, mac=True).save(ROOT / "logo.png", optimize=True)
    save_ico(ROOT / "logo.ico")
    save_ico(ROOT / "packaging" / "windows" / "logo.ico")
    imgs = [render(s, mac=True) for s in ICNS_SIZES]
    imgs[-1].save(ROOT / "packaging" / "mac" / "Synchron.icns", format="ICNS", append_images=imgs[:-1])
    print("icons written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
