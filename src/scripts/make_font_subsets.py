#!/usr/bin/env python3
"""Deterministic EB Garamond subsets for TENEBRAE (migrated from Glitch Knight).

Produces two small, embeddable OFL TTFs in ``assets/``:

  * ``EBGaramond12-Regular.ttf``
  * ``EBGaramond12-Bold.ttf``

The subsets cover Latin-1, the punctuation the UI needs and the handful of
math / typographic symbols used in readouts (``— · * ± ° µ ∞ ×``).

Everything is derived from the system ``EB Garamond 12`` family
(``/usr/share/fonts/truetype/ebgaramond``) with fontTools' ``pyftsubset`` so
the Linux snapshot and the Windows VST3 share byte-identical typography.
Run: ``python src/scripts/make_font_subsets.py``.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"

SYSTEM_DIRS = [
    Path("/usr/share/fonts/truetype/ebgaramond"),
    Path("/usr/share/fonts/opentype/ebgaramond"),
    Path("/usr/share/fonts/truetype/eb-garamond"),
]
FAMILIES = {
    "Regular": ["EBGaramond12-Regular.ttf", "EBGaramond12-Regular.otf",
                "EBGaramond-Regular.ttf"],
    "Bold": ["EBGaramond12-Bold.ttf", "EBGaramond12-Bold.otf",
             "EBGaramond-Bold.ttf"],
}
OUT_NAMES = {
    "Regular": "EBGaramond12-Regular.ttf",
    "Bold": "EBGaramond12-Bold.ttf",
}

# Clean, razor-sharp UI sans with tabular digits (Liberation Sans = OFL,
# Arial metrics). Used for all small chrome/readouts/presets.
UI_DIRS = [Path("/usr/share/fonts/truetype/liberation"),
           Path("/usr/share/fonts/truetype/liberation2")]
UI_FAMILIES = {
    "Regular": "LiberationSans-Regular.ttf",
    "Bold": "LiberationSans-Bold.ttf",
}
UI_OUT = {
    "Regular": "UISans-Regular.ttf",
    "Bold": "UISans-Bold.ttf",
}

# Latin-1 + typographic punctuation + symbols used by the UI.
UNICODES = ",".join([
    "U+0020-007E",     # basic Latin
    "U+00A0-00FF",     # Latin-1 supplement (× ± ° µ)
    "U+0100-017F",     # Latin extended-A (safety for accents)
    "U+2010-2015",     # hyphens, en/em dash
    "U+2018-201E",     # curly quotes
    "U+2020-2022",     # dagger, bullet
    "U+2026",          # ellipsis
    "U+2030",          # per mille
    "U+2032-2033",     # prime, double prime
    "U+2039-203A",     # single guillemets
    "U+2044",          # fraction slash
    "U+20AC",          # euro
    "U+2113",          # script l
    "U+2116",          # numero
    "U+2122",          # trade mark
    "U+2190-2193",     # arrows
    "U+2212",          # minus sign
    "U+221E",          # infinity
    "U+2248",          # approx
    "U+2260",          # not equal
    "U+2264-2265",     # <= >=
    "U+25CA",          # lozenge
])


def find_source(family: str) -> Path | None:
    for d in SYSTEM_DIRS:
        for name in FAMILIES[family]:
            p = d / name
            if p.exists():
                return p
    return None


def subset(src: Path, dst: Path) -> None:
    cmd = [
        sys.executable, "-m", "fontTools.subset", str(src),
        f"--output-file={dst}",
        f"--unicodes={UNICODES}",
        "--layout-features=kern,liga,onum,lnum,pnum,tnum,frac",
        "--no-hinting",
        "--desubroutinize",
        "--drop-tables+=DSIG",
        "--name-IDs=*",
        "--recalc-bounds",
        "--notdef-outline",
        "--name-IDs=*",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def find_ui_source(family: str) -> Path | None:
    for d in UI_DIRS:
        p = d / UI_FAMILIES[family]
        if p.exists():
            return p
    return None


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    report = []
    for family in ("Regular", "Bold"):
        src = find_source(family)
        if src is None:
            print(f"ERROR: EB Garamond {family} not found on this system")
            return 1
        dst = ASSETS / OUT_NAMES[family]
        subset(src, dst)
        report.append((src.name, dst.name, dst.stat().st_size))
    for family in ("Regular", "Bold"):
        src = find_ui_source(family)
        if src is None:
            print(f"ERROR: Liberation Sans {family} not found on this system")
            return 1
        dst = ASSETS / UI_OUT[family]
        subset(src, dst)
        report.append((src.name, dst.name, dst.stat().st_size))

    total = sum(r[2] for r in report)
    for s, d, b in report:
        print(f"{s} -> assets/{d}: {b} bytes")
    print(f"font subsets total: {total} bytes ({total / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
