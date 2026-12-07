#!/usr/bin/env python3
"""Regenerate src/orbitron.ico (Windows tray icon) from the character icon art.

Renders src/webpet/characters/orbitron/icon.svg natively at every standard
icon size (no resampling from a single master) and packs the frames into a
multi-size ICO. Run after changing the icon art:

    python3 scripts/make-tray-icon.py

Requires: rsvg-convert, Pillow.
"""
from __future__ import annotations

import io
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SVG = ROOT / "src" / "webpet" / "characters" / "orbitron" / "icon.svg"
OUT = ROOT / "src" / "orbitron.ico"
SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]


def render(size: int) -> Image.Image:
    png = subprocess.run(
        ["rsvg-convert", "-w", str(size), "-h", str(size), str(SVG)],
        check=True, capture_output=True,
    ).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def main() -> None:
    frames = {s: render(s) for s in SIZES}
    master = frames[max(SIZES)]
    rest = [frames[s] for s in SIZES if s != max(SIZES)]
    master.save(OUT, format="ICO", sizes=[(s, s) for s in SIZES], append_images=rest)
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, sizes {SIZES})")


if __name__ == "__main__":
    main()