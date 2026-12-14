#!/usr/bin/env python3
"""Render the knob hover-outline approval sheet (4 radii x 3 thicknesses).

Strictly numeric: drives `tenebrae_ui_snapshot` and composes a labelled PNG.
No vision model is used.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "build_linux" / "tenebrae_ui_snapshot"
LAYOUT = json.loads((ROOT / "assets" / "layout.json").read_text())
OUT = ROOT / "docs" / "iterations" / "iter_4b" / "plots"
DATA = ROOT / "data" / "iter_4b" / "outline_variants"
FONT = ROOT / "assets" / "UISans-Regular.ttf"
FONT_BOLD = ROOT / "assets" / "UISans-Bold.ttf"


def load(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8)


def render(radius: float, thickness: float) -> Image.Image:
    DATA.mkdir(parents=True, exist_ok=True)
    tag = f"r{radius:.2f}_t{thickness:.1f}".replace(".", "p")
    png = DATA / f"outline_{tag}.png"
    subprocess.run([str(UI), "--state", "v1", "--reactive", "0",
                    "--outline-knob", "CORE_TIGHT",
                    "--outline-radius", f"{radius:.2f}",
                    "--outline-thickness", f"{thickness:.1f}",
                    "--preset-name", "Outline",
                    "--out", str(png)], check=True, capture_output=True, text=True)
    knob = LAYOUT["knobs"][0]
    cx, cy = knob["center"]
    d = knob["visible_diameter"]
    half = int(round(d * 0.5 + 52))
    arr = load(png)
    x0, y0 = int(round(cx)) - half, int(round(cy)) - half
    crop = Image.fromarray(arr[y0:y0 + half * 2, x0:x0 + half * 2])
    return crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)


def main() -> int:
    radii = (1.03, 1.05, 1.10, 1.15)
    thicknesses = (1.0, 1.5, 2.0)
    tiles: dict[tuple[float, float], Image.Image] = {}
    for t in thicknesses:
        for r in radii:
            tiles[(r, t)] = render(r, t)

    cell_w, cell_h = 560, 570
    pad = 16
    sheet = Image.new("RGB", (4 * cell_w + 5 * pad, 3 * cell_h + 4 * pad + 44),
                      (17, 15, 13))
    d = ImageDraw.Draw(sheet)
    title = ImageFont.truetype(str(FONT_BOLD), 18)
    label = ImageFont.truetype(str(FONT), 13)
    d.text((pad, 12), "TENEBRAE 4B-fix2 - TIGHT hover outline variants (radius x thickness)",
           font=title, fill=(232, 220, 200))
    for row, t in enumerate(thicknesses):
        for col, r in enumerate(radii):
            x = pad + col * (cell_w + pad)
            y = 44 + pad + row * (cell_h + pad)
            d.rectangle([x, y, x + cell_w, y + cell_h], fill=(27, 24, 21),
                        outline=(58, 49, 37))
            im = tiles[(r, t)]
            im.thumbnail((cell_w - 12, cell_h - 44), Image.LANCZOS)
            sheet.paste(im, (x + (cell_w - im.width) // 2,
                             y + (cell_h - 32 - im.height) // 2))
            d.text((x + 8, y + cell_h - 26),
                   f"radius +{(r - 1.0) * 100:.0f}%  |  thickness {t:.1f} px",
                   font=label, fill=(196, 182, 155))
    path = OUT / "knob_outline_variants.png"
    sheet.save(path, optimize=True)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
