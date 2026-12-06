#!/usr/bin/env python3
"""Slice a Hermes petdex spritesheet into a per-character folder for the Windows pet.

Usage: slice_pet.py <slug>
Reads ~/.hermes/pets/<slug>/spritesheet.webp and writes, under
C:\\Users\\dmytr\\hermes-pet\\pets\\<slug>\\ :
    original.webp / original.png   the source sheet, unmodified (before conversion)
    frames/<state>_<i>.png         the converted frames the pet animates with
    compare.png                    per-state ORIGINAL (top) over CONVERTED (bottom) for visual diff
Supports 9-row Codex atlases (8 cols) and legacy 8-row atlases (9 cols).
"""
import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

SCALE = 0.625

PET_ROOT = os.environ.get("HERMES_PET_WIN_DIR", "/mnt/c/Users/dmytr/hermes-pet")

# state -> row index per atlas taxonomy (order = compare.png row order)
CODEX_ROWS = {"idle": 0, "rright": 1, "rleft": 2, "waving": 3, "jumping": 4, "failed": 5, "waiting": 6, "running": 7, "review": 8}
LEGACY_ROWS = {"idle": 0, "rright": 2, "rleft": 2, "waving": 1, "jumping": 5, "failed": 3, "waiting": 0, "running": 2, "review": 4, "extra1": 6, "extra2": 7}

MAGENTA = (255, 0, 255, 255)  # marks transparent so black-fringe/bars are obvious


def resize_frame(fr, tw, th):
    """Pixel-art-safe resize. LANCZOS smears the (often black) RGB of transparent
    source pixels into a dark halo/bars around the sprite — so use NEAREST to keep
    hard edges, then binarize alpha so no semi-transparent fringe survives."""
    out = fr.resize((tw, th), Image.NEAREST)
    out.putalpha(out.getchannel("A").point(lambda x: 255 if x > 100 else 0))
    return out


def _font():
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def build_compare(sheet, rows_map, fw, fh, tw, th, cols, path):
    """Stack, per state: ORIGINAL frames row (native size) over CONVERTED frames row."""
    states = list(rows_map.items())
    label_h = 18
    gap = 8
    orig_w, orig_h = fw, fh
    conv_w, conv_h = tw, th
    n = cols
    row_w = n * (orig_w + gap)
    block_h = 2 * label_h + orig_h + gap + conv_h + gap
    canvas = Image.new("RGBA", (row_w + gap, len(states) * block_h + gap), MAGENTA)
    draw = ImageDraw.Draw(canvas)
    fnt = _font()
    y = gap
    for name, row in states:
        draw.text((gap, y), f"{name} — ORIGINAL (native)", fill=(0, 0, 0, 255), font=fnt)
        y += label_h
        for i in range(n):
            cell = sheet.crop((i * fw, row * fh, (i + 1) * fw, (row + 1) * fh))
            canvas.alpha_composite(cell.convert("RGBA"), (gap + i * (orig_w + gap), y))
        y += orig_h + gap
        draw.text((gap, y), "CONVERTED", fill=(0, 0, 0, 255), font=fnt)
        y += label_h
        for i in range(n):
            cell = sheet.crop((i * fw, row * fh, (i + 1) * fw, (row + 1) * fh))
            cf = resize_frame(cell, tw, th)
            canvas.alpha_composite(cf, (gap + i * (orig_w + gap) + (orig_w - conv_w) // 2, y))
        y += conv_h + gap
    canvas.convert("RGB").save(path)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: slice_pet.py <slug>")
    slug = sys.argv[1]
    sheet_path = os.path.expanduser(f"~/.hermes/pets/{slug}/spritesheet.webp")
    if not os.path.isfile(sheet_path):
        sys.exit(f"missing {sheet_path} — run: hermes pets install {slug}")
    sheet = Image.open(sheet_path).convert("RGBA")
    W, H = sheet.size
    fw, fh = 192, 208
    cols, rows = W // fw, H // fh
    rows_map = CODEX_ROWS if rows >= 9 else LEGACY_ROWS
    tw, th = int(fw * SCALE), int(fh * SCALE)

    char_dir = os.path.join(PET_ROOT, "pets", slug)
    frames_dir = os.path.join(char_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    # keep the untouched original for visual comparison
    shutil.copyfile(sheet_path, os.path.join(char_dir, "original.webp"))
    sheet.save(os.path.join(char_dir, "original.png"))

    for name in rows_map:
        for i in range(cols):
            path = os.path.join(frames_dir, f"{name}_{i}.png")
            if os.path.isfile(path):
                os.unlink(path)

    n = 0
    for name, row in rows_map.items():
        for i in range(cols):
            fr = sheet.crop((i * fw, row * fh, (i + 1) * fw, (row + 1) * fh))
            if not fr.getchannel("A").getbbox():
                continue
            resize_frame(fr, tw, th).save(os.path.join(frames_dir, f"{name}_{i}.png"))
            n += 1

    try:
        build_compare(sheet, rows_map, fw, fh, tw, th, cols, os.path.join(char_dir, "compare.png"))
        compare = "compare.png"
    except Exception as e:  # never let the preview break the actual slicing
        print(f"  (compare.png skipped: {e})")
        compare = "-"

    print(f"{slug}: {W}x{H} {cols}x{rows} {'codex' if rows >= 9 else 'legacy'}")
    print(f"  frames : {n} ({tw}x{th}) -> {frames_dir}")
    print(f"  original.webp / original.png / {compare} -> {char_dir}")


if __name__ == "__main__":
    main()
