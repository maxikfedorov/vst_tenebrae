#!/usr/bin/env python3
"""Iteration 5A media calibration + canonical Advanced/About geometry contract.

Strictly numeric, no vision model. Inputs are read-only under ``user/media/``.
Formats are detected by PIL container sniffing, never by the ``.jpeg`` suffix
(the customer sources are PNG RGBA containers).

Outputs:
    assets/codex_tab{1..5}_*.jpg   7 paintings, 384x384 RGB JPEG
    assets/about_banner.jpg        930x255 RGB JPEG (150% of 620x170)
    assets/advanced_layout.json    960x720 Advanced drawer + About geometry
    docs/iterations/iter_5a/plots/calibration_iter_5a.json

Run:
    .venv/bin/python src/scripts/calibrate_media_5a.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / "user" / "media"
CODEX_SRC = MEDIA / "codex"
ABOUT_SRC = MEDIA / "05_about_banner.jpeg"
ASSETS = ROOT / "assets"
OUT = ROOT / "docs" / "iterations" / "iter_5a" / "plots"
OUT.mkdir(parents=True, exist_ok=True)

MEDIA_BG = (0x0D, 0x0B, 0x0A)
CODEX_SIZE = (384, 384)
CODEX_Q = 84
ABOUT_SIZE = (930, 255)
ABOUT_Q = 86
ABOUT_ASPECT = 620.0 / 170.0
BUDGET_MIB = 5.0

CODEX_SOURCES = [
    ("10_codex_tab1_di_sculpt.jpeg", "codex_tab1_di_sculpt.jpg"),
    ("11_codex_tab2_clank.jpeg", "codex_tab2_clank.jpg"),
    ("12_codex_tab3_boil.jpeg", "codex_tab3_boil.jpg"),
    ("13_codex_tab3_sub.jpeg", "codex_tab3_sub.jpg"),
    ("14_codex_tab3_fold.jpeg", "codex_tab3_fold.jpg"),
    ("15_codex_tab4_register.jpeg", "codex_tab4_register.jpg"),
    ("16_codex_tab5_amp_interface.jpeg", "codex_tab5_amp_interface.jpg"),
]


def save_json(path: Path, data: dict, compact: bool = False) -> None:
    if compact:
        path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n",
                        encoding="utf-8")
    else:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_composited(path: Path) -> Image.Image:
    """Open by container sniffing, composite alpha on obsidian, return RGB."""
    with Image.open(path) as im:
        im.load()
        fmt = im.format
        src_mode = im.mode
        rgba = np.asarray(im.convert("RGBA"), dtype=np.float64)
    alpha = rgba[..., 3:4] / 255.0
    bg = np.array(MEDIA_BG, dtype=np.float64)[None, None, :]
    rgb = rgba[..., :3] * alpha + bg * (1.0 - alpha)
    return Image.fromarray(np.clip(rgb + 0.5, 0, 255).astype(np.uint8)), fmt, src_mode


def center_square(im: Image.Image) -> Image.Image:
    w, h = im.size
    side = min(w, h)
    x0 = (w - side) // 2
    y0 = (h - side) // 2
    return im.crop((x0, y0, x0 + side, y0 + side))


def center_aspect(im: Image.Image, aspect: float) -> Image.Image:
    """Central crop with exact target aspect, preserving the full shorter axis."""
    w, h = im.size
    if w / float(h) > aspect:
        new_w = int(round(h * aspect))
        x0 = (w - new_w) // 2
        return im.crop((x0, 0, x0 + new_w, h))
    new_h = int(round(w / aspect))
    y0 = (h - new_h) // 2
    return im.crop((0, y0, w, y0 + new_h))


def luma(arr: np.ndarray) -> np.ndarray:
    return 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]


def edge_ring_luma(arr: np.ndarray, band: int = 10) -> float:
    l = luma(arr)
    ring = np.concatenate([
        l[:band, :].ravel(), l[-band:, :].ravel(),
        l[:, :band].ravel(), l[:, -band:].ravel(),
    ])
    return float(ring.mean())


def audit_rgb_jpeg(path: Path, expected_size: tuple[int, int]) -> dict:
    with Image.open(path) as im:
        im.load()
        mode = im.mode
        size = list(im.size)
        arr = np.asarray(im.convert("RGB"), dtype=np.float64)
    l = luma(arr)
    return {
        "path": str(path.relative_to(ROOT)),
        "format": "JPEG",
        "mode": mode,
        "size": size,
        "bytes": path.stat().st_size,
        "luma_mean": round(float(l.mean()), 3),
        "luma_std": round(float(l.std()), 3),
        "edge_ring_10px_luma": round(edge_ring_luma(arr, 10), 3),
        "aspect": round(size[0] / float(size[1]), 6),
        "size_ok": size == list(expected_size),
        "nonblank": float(l.std()) > 20.0,
    }


def calibrate_codex() -> dict:
    rows = {}
    gates = {}
    for src_name, dst_name in CODEX_SOURCES:
        src = CODEX_SRC / src_name
        dst = ASSETS / dst_name
        im, fmt, src_mode = load_composited(src)
        src_size = list(im.size)
        sq = center_square(im)
        resized = sq.resize(CODEX_SIZE, Image.LANCZOS)
        resized.save(dst, format="JPEG", quality=CODEX_Q, subsampling=0, optimize=True)
        audit = audit_rgb_jpeg(dst, CODEX_SIZE)
        audit.update({
            "source": str(src.relative_to(ROOT)),
            "source_format": fmt,
            "source_mode": src_mode,
            "source_size": src_size,
            "crop_size": list(sq.size),
        })
        audit["pass"] = bool(
            audit["mode"] == "RGB"
            and audit["size_ok"]
            and audit["nonblank"]
            and audit["edge_ring_10px_luma"] < 45.0
        )
        rows[dst_name] = audit
        gates[f"codex_{dst.stem}"] = audit["pass"]
    return {"rows": rows, "gates": gates,
            "pass": all(gates.values()) and len(gates) == 7}


def calibrate_about() -> dict:
    src = ABOUT_SRC
    dst = ASSETS / "about_banner.jpg"
    im, fmt, src_mode = load_composited(src)
    src_size = list(im.size)
    cropped = center_aspect(im, ABOUT_ASPECT)
    resized = cropped.resize(ABOUT_SIZE, Image.LANCZOS)
    resized.save(dst, format="JPEG", quality=ABOUT_Q, subsampling=0, optimize=True)
    audit = audit_rgb_jpeg(dst, ABOUT_SIZE)
    audit.update({
        "source": str(src.relative_to(ROOT)),
        "source_format": fmt,
        "source_mode": src_mode,
        "source_size": src_size,
        "crop_size": list(cropped.size),
        "crop_rect": [0, (src_size[1] - cropped.size[1]) // 2,
                      cropped.size[0], cropped.size[1]],
    })
    audit["aspect_ok"] = abs(audit["aspect"] - ABOUT_ASPECT) <= 0.01
    audit["pass"] = bool(
        audit["mode"] == "RGB"
        and audit["size_ok"]
        and audit["aspect_ok"]
        and audit["nonblank"]
    )
    return audit


# --------------------------------------------------------------------------- #
# Parameter registry parsing (source of truth for the 36 controls)
# --------------------------------------------------------------------------- #
ROW_RE = re.compile(r"^\|\s*`([^`]+)`\s*\|(.+)\|\s*$")
CHOICE_RE = re.compile(r"(?:^|,\s*)(\d+)=([^,]+)")


def parse_registry() -> dict[str, dict]:
    text = (ROOT / "docs" / "PARAMETER_REGISTRY.md").read_text(encoding="utf-8")
    rows: dict[str, dict] = {}
    for line in text.splitlines():
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        pid = m.group(1)
        if not (pid.startswith("ADV_") or pid == "SYS_MIDI_CHANNEL"):
            continue
        cells = [c.strip().strip("`") for c in m.group(2).split("|")]
        if len(cells) < 9:
            continue
        display_name, ptype, rng, taper, default, unit = cells[0:6]
        role = cells[8]
        entry = {
            "id": pid,
            "display_name": display_name,
            "type": ptype,
            "range_text": rng,
            "taper": taper,
            "unit": "" if unit in ("—", "-", "") else unit,
            "smoothing": cells[6],
            "ui_location": cells[7],
            "role": role,
        }
        if ptype == "Float":
            lo, hi = rng.split("..")
            entry["min"] = float(lo)
            entry["max"] = float(hi)
            entry["default"] = float(default)
            entry["logarithmic"] = taper == "log"
        elif ptype == "Bool":
            entry["default"] = default == "true"
        elif ptype == "Choice":
            if pid == "SYS_MIDI_CHANNEL":
                entry["choices"] = ["Omni"] + [str(i) for i in range(1, 17)]
                entry["default"] = 0
            else:
                pairs = CHOICE_RE.findall(rng)
                entry["choices"] = [label.strip() for _, label in pairs]
                entry["choice_values"] = [int(idx) for idx, _ in pairs]
                entry["default"] = int(default)
        rows[pid] = entry
    return rows


# --------------------------------------------------------------------------- #
# Advanced drawer + AboutOverlay canonical geometry
# --------------------------------------------------------------------------- #
HEADER_H = 48
DRAWER = {"x": 0.0, "y": 304.0, "w": 960.0, "h": 416.0, "bottom_y": 720.0}
TOP_LABELS = {"top_y": 280.426, "bottom_y": 293.648}
CARD_W, CARD_H, GAP = 157.5, 162.0, 10.0
GRID_X, GRID_Y = 16.0, 358.0
TAB_X, TAB_Y, TAB_W, TAB_H, TAB_GAP = 16.0, 305.0, 170.0, 36.0, 2.0
CODEX_CARD = [692.0, 358.0, 252.0, 334.0]
CODEX_IMG = [700.0, 366.0, 236.0, 236.0]
CODEX_FRAME = [699.0, 365.0, 238.0, 238.0]
CODEX_CAPTION = [700.0, 606.0, 236.0, 80.0]

CARD_LABEL_OFFSETS = {"dx": 8.0, "dy": 12.0, "w": CARD_W - 16.0, "h": 16.0}
KNOB_D = 56.0
CONTROL_TOP = 40.0
VALUE_TOP = 104.0
HINT_TOP = 134.0
BAR_TOP = 138.0

SHORT_LABELS = {
    "ADV_INPUT_TRIM": "INPUT TRIM",
    "ADV_GATE_ENABLE": "GATE ENABLE",
    "ADV_GATE_THRESH": "GATE THRESH",
    "ADV_GATE_RELEASE": "GATE RELEASE",
    "ADV_DEHUM_MIX": "DE-HUM MIX",
    "ADV_DEHUM_VOICE": "DE-HUM VOICE",
    "ADV_PICK_ATTACK": "PICK ATTACK",
    "ADV_MUD_CUT": "MUD CUT",
    "ADV_TIGHT_FREQ_LINK": "TIGHT FREQ LINK",
    "ADV_HPF_MANUAL": "MANUAL HPF",
    "ADV_CLANK_FREQ": "CLANK FOCUS",
    "ADV_CLANK_ASYM": "CLANK ASYM",
    "ADV_CLANK_KNEE": "CLANK KNEE",
    "ADV_FIZZ_LPF": "FIZZ LPF",
    "ADV_CLANK_SAG": "CLANK SAG",
    "ADV_STARVE_VOLT": "STARVE VOLT",
    "ADV_SPUTTER_GATE": "SPUTTER GATE",
    "ADV_SUB_HPF": "SUB HPF",
    "ADV_SUB_OCT_UP": "SUB +1 OCT",
    "ADV_FOLD_SYM": "FOLD SYMMETRY",
    "ADV_CORE_XOVER": "CORE XOVER",
    "ADV_FUZZ_TONE": "FUZZ TONE",
    "ADV_BOIL_GAIN": "BOIL GAIN",
    "ADV_REG_SENS": "BRAIN SENS",
    "ADV_REG_ULTRALOW": "ULTRA-LOW GUARD",
    "ADV_REG_CHORD_ASSIST": "CHORD ASSIST",
    "ADV_REG_LEAD_SMOOTH": "LEAD SMOOTH",
    "ADV_REG_ATTACK_MS": "BRAIN ATTACK",
    "ADV_REG_RELEASE_MS": "BRAIN RELEASE",
    "ADV_REG_BLANK_MS": "PICK BLANK",
    "ADV_AMP_PROFILE": "AMP PROFILE",
    "ADV_STACK_ORDER": "STACK ORDER",
    "ADV_BOIL_LATCH": "BOIL LATCH",
    "ADV_OVERSAMPLING": "OVERSAMPLING",
    "ADV_STEREO_MODE": "STEREO MODE",
    "SYS_MIDI_CHANNEL": "MIDI CHANNEL",
}

SEG_LABELS = {
    "ADV_DEHUM_VOICE": ["P90", "Single", "Bass VI"],
    "ADV_AMP_PROFILE": ["5150", "Diezel", "Marshall", "Flat"],
    "ADV_STACK_ORDER": ["Clank → Boil", "Boil → Clank", "Parallel"],
    "ADV_BOIL_LATCH": ["Momentary", "Latch"],
    "ADV_OVERSAMPLING": ["2x", "4x"],
    "ADV_STEREO_MODE": ["Mono Sum", "Dual Mono"],
    "SYS_MIDI_CHANNEL": ["Omni"] + [str(i) for i in range(1, 17)],
}

WIDGETS = {
    "ADV_DEHUM_VOICE": "grid",
    "ADV_AMP_PROFILE": "grid",
    "ADV_STACK_ORDER": "segmented",
    "ADV_OVERSAMPLING": "segmented",
    "ADV_STEREO_MODE": "segmented",
    "SYS_MIDI_CHANNEL": "dropdown",
}

CARD_HINTS = {
    "ADV_INPUT_TRIM": "-12..+12 dB",
    "ADV_GATE_ENABLE": "true / false",
    "ADV_GATE_THRESH": "-72..-18 dBFS",
    "ADV_GATE_RELEASE": "5..250 ms",
    "ADV_DEHUM_MIX": "0..100 %",
    "ADV_DEHUM_VOICE": "P90 / Single / Bass VI",
    "ADV_PICK_ATTACK": "0..100 %",
    "ADV_MUD_CUT": "0..100 %",
    "ADV_TIGHT_FREQ_LINK": "true / false",
    "ADV_HPF_MANUAL": "60..650 Hz",
    "ADV_CLANK_FREQ": "900..2800 Hz",
    "ADV_CLANK_ASYM": "0..100 %",
    "ADV_CLANK_KNEE": "0..100 %",
    "ADV_FIZZ_LPF": "3.5..10 kHz",
    "ADV_CLANK_SAG": "0..100 %",
    "ADV_STARVE_VOLT": "25..100 %",
    "ADV_SPUTTER_GATE": "0..100 %",
    "ADV_SUB_HPF": "32..80 Hz",
    "ADV_SUB_OCT_UP": "0..100 %",
    "ADV_FOLD_SYM": "-100..+100 %",
    "ADV_CORE_XOVER": "250..1400 Hz",
    "ADV_FUZZ_TONE": "1.5..8 kHz",
    "ADV_BOIL_GAIN": "-12..+12 dB",
    "ADV_REG_SENS": "0..100 %",
    "ADV_REG_ULTRALOW": "0..100 %",
    "ADV_REG_CHORD_ASSIST": "0..100 %",
    "ADV_REG_LEAD_SMOOTH": "0..100 %",
    "ADV_REG_ATTACK_MS": "4..30 ms",
    "ADV_REG_RELEASE_MS": "50..250 ms",
    "ADV_REG_BLANK_MS": "2..12 ms",
    "ADV_AMP_PROFILE": "5150 / Diezel / Marshall / Flat",
    "ADV_STACK_ORDER": "C>B / B>C / Parallel",
    "ADV_BOIL_LATCH": "Momentary / Latch",
    "ADV_OVERSAMPLING": "2x / 4x",
    "ADV_STEREO_MODE": "Mono Sum / Dual Mono",
    "SYS_MIDI_CHANNEL": "Omni / 1..16",
}

SHORT_HINTS = {
    "ADV_GATE_ENABLE": "noise gate",
    "ADV_DEHUM_VOICE": "RLC voicing",
    "ADV_TIGHT_FREQ_LINK": "follow TIGHT",
    "ADV_AMP_PROFILE": "amp voicing",
    "ADV_STACK_ORDER": "channel route",
    "ADV_BOIL_LATCH": "footswitch mode",
    "ADV_OVERSAMPLING": "HIIR domain",
    "ADV_STEREO_MODE": "output bus",
    "SYS_MIDI_CHANNEL": "incoming CC",
}

DISPLAY_NAMES_CORE = {
    "CORE_TIGHT": "TIGHT", "CORE_CLANK": "CLANK", "CORE_PUSH": "PUSH",
    "CORE_BOIL": "BOIL", "CORE_WEIGHT": "WEIGHT", "CORE_CORE": "CORE",
    "CORE_REGISTER": "REGISTER", "CORE_FUZZ_MODE": "FUZZ MODE",
    "CORE_CLANK_ON": "CLANK ON", "CORE_BOIL_ON": "BOIL ON",
    "SYS_MIX": "SYS MIX", "SYS_OUTPUT": "OUT", "SYS_MIDI_CHANNEL": "MIDI CHANNEL",
}

DIM_WHEN = {
    "ADV_GATE_THRESH": {"param": "ADV_GATE_ENABLE", "op": "eq", "value": False},
    "ADV_GATE_RELEASE": {"param": "ADV_GATE_ENABLE", "op": "eq", "value": False},
    "ADV_DEHUM_VOICE": {"param": "ADV_DEHUM_MIX", "op": "le", "value": 0.0},
    "ADV_HPF_MANUAL": {"param": "ADV_TIGHT_FREQ_LINK", "op": "eq", "value": True},
}

TABS = [
    {
        "id": "di_sculpt", "number": "I", "label": "I. DI SCULPT",
        "title": "I. DI SCULPT & GATE",
        "spotlight": ["CORE_TIGHT"],
        "codex": {"asset": "codex_tab1_di_sculpt.jpg", "varies_by": None, "modes": None},
        "caption_title": "DI SCULPT & GATE",
        "caption_lines": [
            "Input trim, gate and De-Humbucker RLC",
            "sculpt the raw DI before Clank and Boil.",
        ],
        "cards": [
            "ADV_INPUT_TRIM", "ADV_GATE_ENABLE", "ADV_GATE_THRESH", "ADV_GATE_RELEASE",
            "ADV_DEHUM_MIX", "ADV_DEHUM_VOICE", "ADV_PICK_ATTACK", "ADV_MUD_CUT",
        ],
        "info": [],
    },
    {
        "id": "clank", "number": "II", "label": "II. CLANK",
        "title": "II. CLANK CIRCUIT",
        "spotlight": ["CORE_TIGHT", "CORE_CLANK", "CORE_PUSH"],
        "codex": {"asset": "codex_tab2_clank.jpg", "varies_by": None, "modes": None},
        "caption_title": "CLANK CIRCUIT",
        "caption_lines": [
            "Asymmetric clipper, bias recovery and",
            "Anti-Fizz LPF define the metallic clank.",
        ],
        "cards": [
            "ADV_TIGHT_FREQ_LINK", "ADV_HPF_MANUAL", "ADV_CLANK_FREQ", "ADV_CLANK_ASYM",
            "ADV_CLANK_KNEE", "ADV_FIZZ_LPF", "ADV_CLANK_SAG",
        ],
        "info": [{
            "id": "info_clank_readout", "type": "info", "title": "CLANK READOUT",
            "cell": 7, "span": 1,
            "lines": ["Pre-HPF: 237 Hz", "Mode: LINKED (TIGHT 50%)", "Slope: 6 dB/oct · TPT"],
            "line_sizes": [12.0, 10.5, 10.5],
            "line_colours": ["#F0C76E", "#E8DCC8", "#C8BCAA"],
            "line_wrap": [False, False, False],
        }],
    },
    {
        "id": "boil_fuzz", "number": "III", "label": "III. BOIL & FUZZ",
        "title": "III. BOIL & FUZZ",
        "spotlight": ["CORE_BOIL", "CORE_WEIGHT", "CORE_CORE"],
        "codex": {
            "asset": "codex_tab3_boil.jpg",
            "varies_by": "CORE_FUZZ_MODE",
            "modes": {
                "BOIL": {
                    "asset": "codex_tab3_boil.jpg",
                    "caption_title": "BOIL · STARVED SYNTH-FUZZ",
                    "caption_lines": [
                        "Starved rail sags under drive for",
                        "bubbling synth-percussion decay.",
                    ],
                },
                "SUB": {
                    "asset": "codex_tab3_sub.jpg",
                    "caption_title": "SUB · ANALOG SUB-OCTAVE",
                    "caption_lines": [
                        "Adaptive Schmitt sub-octave adds",
                        "low weight without low-end mud.",
                    ],
                },
                "FOLD": {
                    "asset": "codex_tab3_fold.jpg",
                    "caption_title": "FOLD · WAVEFOLDER",
                    "caption_lines": [
                        "Conditioned sine wavefolder yields",
                        "controlled metallic harmonics.",
                    ],
                },
            },
        },
        "caption_title": "BOIL · STARVED SYNTH-FUZZ",
        "caption_lines": [
            "Starved rail sags under drive for",
            "bubbling synth-percussion decay.",
        ],
        "dim_by_fuzz_mode": {
            "BOIL": ["ADV_SUB_HPF", "ADV_SUB_OCT_UP", "ADV_FOLD_SYM"],
            "SUB": ["ADV_STARVE_VOLT", "ADV_SPUTTER_GATE", "ADV_FOLD_SYM"],
            "FOLD": ["ADV_STARVE_VOLT", "ADV_SPUTTER_GATE", "ADV_SUB_HPF", "ADV_SUB_OCT_UP"],
        },
        "cards": [
            "ADV_STARVE_VOLT", "ADV_SPUTTER_GATE", "ADV_SUB_HPF", "ADV_SUB_OCT_UP",
            "ADV_FOLD_SYM", "ADV_CORE_XOVER", "ADV_FUZZ_TONE", "ADV_BOIL_GAIN",
        ],
        "info": [],
    },
    {
        "id": "register", "number": "IV", "label": "IV. REGISTER",
        "title": "IV. REGISTER BRAIN",
        "spotlight": ["CORE_TIGHT", "CORE_CLANK", "CORE_BOIL", "CORE_CORE"],
        "codex": {"asset": "codex_tab4_register.jpg", "varies_by": None, "modes": None},
        "caption_title": "REGISTER BRAIN",
        "caption_lines": [
            "Four-band detector with YIN f0 tracks",
            "SUB / RIFF / CHORD / LEAD in real time.",
        ],
        "cards": [
            "ADV_REG_SENS", "ADV_REG_ULTRALOW", "ADV_REG_CHORD_ASSIST",
            "ADV_REG_LEAD_SMOOTH", "ADV_REG_ATTACK_MS", "ADV_REG_RELEASE_MS",
            "ADV_REG_BLANK_MS",
        ],
        "info": [{
            "id": "info_brain_monitor", "type": "brain_monitor",
            "title": "LIVE BRAIN MONITOR", "cell": 7, "span": 1,
            "bars": ["SUB", "RIFF", "CHORD", "LEAD"],
            "mock_weights": [0.25, 0.62, 0.10, 0.03],
            "mock_f0_hz": 82.41,
            "dim_when": {"param": "CORE_REGISTER", "op": "eq", "value": 0},
            "dim_label": "BYPASSED (RAW)",
        }],
    },
    {
        "id": "amp_midi", "number": "V", "label": "V. AMP & MIDI",
        "title": "V. AMP INTERFACE & ROUTING",
        "spotlight": ["CORE_PUSH", "CORE_CORE"],
        "codex": {"asset": "codex_tab5_amp_interface.jpg", "varies_by": None, "modes": None},
        "caption_title": "AMP INTERFACE & MIDI",
        "caption_lines": [
            "Amp profiles, stack routing, oversampling",
            "and MIDI CC Learn map for 5150, Diezel",
            "and Marshall rigs.",
        ],
        "cards": [
            "ADV_AMP_PROFILE", "ADV_STACK_ORDER", "ADV_BOIL_LATCH",
            "ADV_OVERSAMPLING", "ADV_STEREO_MODE", "SYS_MIDI_CHANNEL",
        ],
        "info": [{
            "id": "info_midi_cc_map", "type": "cc_map", "title": "MIDI CC LEARN MAP",
            "cell": 6, "span": 2,
            "hint": "Right-click any control to Learn CC",
            "buttons": ["Clear", "Clear All"],
            "mock_bindings": [
                ["TIGHT", 1], ["CLANK", 2], ["PUSH", 11],
                ["BOIL", 20], ["FUZZ MODE", 22], ["SYS MIX", 7],
            ],
        }],
    },
]


def cell_bounds(cell: int, span: int = 1) -> list[float]:
    col = cell % 4
    row = cell // 4
    x = GRID_X + col * (CARD_W + GAP)
    y = GRID_Y + row * (CARD_H + GAP)
    w = CARD_W * span + GAP * (span - 1)
    return [x, y, w, CARD_H]


def build_advanced_layout(registry: dict[str, dict]) -> dict:
    tabs_out = []
    for t_index, tab in enumerate(TABS):
        x0 = TAB_X + t_index * (TAB_W + TAB_GAP)
        controls = []
        cell_index = 0
        for pid in tab["cards"]:
            reg = registry[pid]
            bounds = cell_bounds(cell_index, 1)
            x, y, w, h = bounds
            if reg["type"] == "Float":
                widget = "knob"
            elif reg["type"] == "Bool":
                widget = "toggle"
            else:
                widget = WIDGETS.get(pid, "segmented")
            is_float = reg["type"] == "Float"
            # 5C: STACK ORDER is a 3-row stack (3 x 22 px, 4 px gaps); its
            # control rect is taller than a standard 56 px row. BOIL LATCH
            # needs wider Momentary/Latch buttons (>= 6 px horizontal pad).
            if pid == "ADV_STACK_ORDER":
                control_rect = [x + 14.0, y + CONTROL_TOP, w - 28.0, 74.0]
            elif pid == "ADV_BOIL_LATCH":
                control_rect = [x + 3.0, y + CONTROL_TOP, w - 6.0, 56.0]
            else:
                control_rect = [x + 14.0, y + CONTROL_TOP, w - 28.0, 56.0]
            card = {
                "id": pid,
                "type": reg["type"],
                "widget": widget,
                "display_name": reg["display_name"],
                "label": SHORT_LABELS[pid],
                "unit": reg["unit"],
                "role": reg["role"],
                "bounds": bounds,
                "label_rect": [x + CARD_LABEL_OFFSETS["dx"], y + CARD_LABEL_OFFSETS["dy"],
                               CARD_LABEL_OFFSETS["w"], CARD_LABEL_OFFSETS["h"]],
                "control_rect": control_rect,
                "knob_diameter": KNOB_D if is_float else 0.0,
                "value_rect": [x + 4.0, y + VALUE_TOP, w - 8.0, 18.0] if is_float else None,
                "hint_rect": None if is_float else [x + 8.0, y + HINT_TOP, w - 16.0, 14.0],
                "bar_rect": [x + 20.0, y + BAR_TOP, w - 40.0, 4.0] if is_float else None,
                "hint": None if is_float else SHORT_HINTS[pid],
                "button_padding_min": 10.0 if pid == "ADV_STACK_ORDER" else (
                    6.0 if pid == "ADV_BOIL_LATCH" else 8.0),
                "default": reg["default"],
                "dim_when": DIM_WHEN.get(pid),
            }
            if is_float:
                card["range"] = [reg["min"], reg["max"]]
                card["logarithmic"] = reg["logarithmic"]
            elif reg["type"] == "Choice":
                card["choices"] = reg["choices"]
                card["seg_labels"] = SEG_LABELS.get(pid, reg["choices"])
                if pid in ("ADV_STEREO_MODE", "ADV_STACK_ORDER"):
                    card["layout"] = "stack"
            elif reg["type"] == "Bool" and pid in SEG_LABELS:
                card["seg_labels"] = SEG_LABELS[pid]
            controls.append(card)
            cell_index += 1

        for info in tab["info"]:
            bounds = cell_bounds(info["cell"], info["span"])
            entry = dict(info)
            entry["bounds"] = bounds
            controls.append(entry)

        tab_out = {
            "index": t_index,
            "id": tab["id"],
            "number": tab["number"],
            "label": tab["label"],
            "title": tab["title"],
            "tab_rect": [x0, TAB_Y, TAB_W, TAB_H],
            "spotlight": tab["spotlight"],
            "codex": tab["codex"],
            "caption_title": tab["caption_title"],
            "caption_lines": tab["caption_lines"],
            "controls": controls,
        }
        if "dim_by_fuzz_mode" in tab:
            tab_out["dim_by_fuzz_mode"] = tab["dim_by_fuzz_mode"]
        tabs_out.append(tab_out)

    contrast_pairs = [
        {"role": "card label active", "fg": "#E8DCC8", "bg": "#191613", "min": 5.5},
        {"role": "card label dimmed", "fg": "#9D8E75", "bg": "#191613", "min": 4.5},
        {"role": "card value active", "fg": "#F4D58D", "bg": "#191613", "min": 5.5},
        {"role": "card value dimmed", "fg": "#9D8E75", "bg": "#191613", "min": 4.5},
        {"role": "card hint dimmed", "fg": "#9D8E75", "bg": "#191613", "min": 4.5},
        {"role": "info body", "fg": "#C8BCAA", "bg": "#191613", "min": 5.5},
        {"role": "caption title", "fg": "#D8B878", "bg": "#14110D", "min": 5.5},
        {"role": "caption body", "fg": "#C8BCAA", "bg": "#14110D", "min": 5.5},
        {"role": "tab active", "fg": "#F0C76E", "bg": "#2B1F13", "min": 5.5},
        {"role": "tab inactive", "fg": "#C4B498", "bg": "#16130F", "min": 4.5},
        {"role": "about title", "fg": "#E8D5AA", "bg": "#151311", "min": 5.5},
        {"role": "about body", "fg": "#C8BCAA", "bg": "#151311", "min": 5.5},
        {"role": "about gold", "fg": "#D8B878", "bg": "#151311", "min": 5.5},
    ]

    about = {
        "card_bounds": [160.0, 158.0, 640.0, 404.0],
        "backdrop_alpha": 0.72,
        "backdrop_colour": "#0D0B0A",
        "bg_colour": "#151311",
        "frame_outer": {"colour": "#8A6D3B", "width": 1.2, "inset": 0.0},
        "frame_inner": {"colour": "#8A6D3B", "alpha": 0.40, "width": 0.8, "inset": 6.0},
        "banner": {"asset": "about_banner.jpg", "bounds": [170.0, 168.0, 620.0, 170.0]},
        "elements": {
            "title": {
                "text": "TENEBRAE", "font": "EBGaramond12-Bold", "size": 24.0,
                "colour": "#E8D5AA", "bounds": [170.0, 352.0, 620.0, 28.0],
                "align": "center",
            },
            "subtitle": {
                "text": "Pre-Amp DI Sculptor & Synth Fuzz",
                "font": "UISans-Regular", "size": 12.5, "colour": "#C4B498",
                "bounds": [170.0, 385.0, 620.0, 16.0], "align": "center",
            },
            "divider": {"bounds": [170.0, 411.0, 620.0, 1.0], "colour": "#3A3020"},
            "version": {
                "text": "Version v0.5.5  ·  Maxim Fedorov (FEDOROV Audio)",
                "font": "UISans-Regular", "size": 11.5, "colour": "#C8BCAA",
                "bounds": [170.0, 421.0, 620.0, 16.0], "align": "center",
            },
            "stack": {
                "text": "4x HIIR SSE2 · ADAA1 · PolyBLEP · RegisterBrain",
                "font": "UISans-Regular", "size": 11.5, "colour": "#C8BCAA",
                "bounds": [170.0, 442.0, 620.0, 16.0], "align": "center",
            },
            "license": {
                "text": "GNU GPLv3  ·  github.com/fedorov/tenebrae",
                "font": "UISans-Regular", "size": 11.5, "colour": "#D8B878",
                "bounds": [170.0, 463.0, 620.0, 16.0], "align": "center",
            },
            "close": {
                "text": "Close", "font": "UISans-Bold", "size": 11.5,
                "colour": "#E8DCC8", "bounds": [434.0, 505.0, 92.0, 26.0],
                "align": "center",
            },
        },
    }

    return {
        "schema": "tenebrae.advanced_layout/1",
        "iteration": "5A",
        "canvas": [960, 720],
        "drawer": {
            "bounds": [0.0, 304.0, 960.0, 416.0],
            "top_y": 304.0,
            "bottom_y": 720.0,
            "top_line": {"y": 304.0, "height": 1.0, "colour": "#8A6D3B"},
            "top_shadow": {"y": 294.0, "height": 10.0, "alpha_start": 0.55,
                           "alpha_end": 0.0, "colour": "#0D0B0A"},
            "bg_colour": "#14110D",
            "panel_colour": "#191613",
            "tabs_bounds": [16.0, 305.0, 858.0, 36.0],
            "tab_style": {
                "underline_colour": "#D8B878",
                "underline_h": 2.0,
                "glow_colour": "#D8B878",
                "glow_alpha": 0.18,
                "glow_height": 28.0,
                "active_text": "#F0C76E",
                "inactive_text": "#C4B498",
                "divider": "#2E271C",
            },
            "close": {"bounds": [916.0, 309.0, 28.0, 28.0], "glyph": "×"},
            "work": [16.0, 342.0, 928.0, 378.0],
            "left_zone": [16.0, 358.0, 660.0, 334.0],
            "right_zone": [692.0, 358.0, 252.0, 334.0],
            "air_top_px": 17.0,
            "air_bottom_px": 28.0,
            "grid": {
                "origin": [16.0, 358.0], "cols": 4, "rows": 2,
                "card_w": CARD_W, "card_h": CARD_H, "gap_x": GAP, "gap_y": GAP,
                "grid_h": 334.0, "cards": 8,
            },
            "codex_card": CODEX_CARD,
            "codex_card_colour": "#191613",
            "codex_card_border": "#3A3020",
            "codex_frame": CODEX_FRAME,
            "codex_image": CODEX_IMG,
            "codex_caption": CODEX_CAPTION,
            "codex_frame_colour": "#6E5834",
        },
        "top_row_labels": {
            "top_y": TOP_LABELS["top_y"],
            "bottom_y": TOP_LABELS["bottom_y"],
            "air_to_drawer_px": round(DRAWER["y"] - TOP_LABELS["bottom_y"], 3),
        },
        "spotlight": {
            "alpha": 0.42,
            "colour": "#0D0B09",
            "veil_bounds": [0.0, 48.0, 960.0, 256.0],
            "hole_radius": 44.0,
            "glow_radius": 40.0,
            "glow_colour": "#D8B878",
            "glow_width_px": 1.5,
            "glow_alpha": 0.85,
            "feather": {
                "quarter_size": [240, 64],
                "box_radius_qpx": 5,
                "blur_passes": 3,
                "ellipse_rx_px": 46.0,
                "ellipse_ry_px": 66.0,
                "ellipse_center_y_offset_px": 12.0,
            },
        },
        "typography": {
            "floor_tag_px": 10.0,
            "floor_control_px": 11.5,
            "tab_label_px": 11.5,
            "card_label_px": 11.5,
            "card_value_px": 12.0,
            "control_button_px": 11.5,
            "card_hint_px": 10.5,
            "info_title_px": 12.0,
            "info_body_px": 10.5,
            "caption_title_px": 15.5,
            "caption_body_px": 12.0,
            "caption_line_height_px": 15.5,
            "about_title_px": 24.0,
            "about_body_px": 11.5,
        },
        "tabs": tabs_out,
        "about": about,
        "contrast_pairs": contrast_pairs,
        "param_display_names": {**DISPLAY_NAMES_CORE, **SHORT_LABELS},
        "assets": {
            "codex": [dst for _, dst in CODEX_SOURCES],
            "about_banner": "about_banner.jpg",
            "budget_mib": BUDGET_MIB,
        },
    }


def main() -> None:
    codex = calibrate_codex()
    about = calibrate_about()

    groups = {"fonts": 0, "json": 0, "codex": 0, "about_banner": 0, "legacy_raster": 0}
    codex_names = {dst for _, dst in CODEX_SOURCES}
    for p in sorted(ASSETS.iterdir()):
        if not p.is_file():
            continue
        size = p.stat().st_size
        if p.suffix == ".ttf":
            groups["fonts"] += size
        elif p.suffix == ".json":
            groups["json"] += size
        elif p.name in codex_names:
            groups["codex"] += size
        elif p.name == "about_banner.jpg":
            groups["about_banner"] += size
        else:
            groups["legacy_raster"] += size
    total = sum(groups.values())

    # Generate the canonical layout contract after measuring assets.
    registry = parse_registry()
    layout = build_advanced_layout(registry)
    layout["assets"]["weights_bytes"] = {
        "codex_7": groups["codex"],
        "about_banner": groups["about_banner"],
    }
    save_json(ASSETS / "advanced_layout.json", layout, compact=True)

    # Recalculate json group after writing the layout file for a stable total.
    groups["json"] = sum(p.stat().st_size for p in ASSETS.iterdir()
                         if p.is_file() and p.suffix == ".json")
    total = sum(groups.values())
    budget_gate = total <= int(BUDGET_MIB * 1024 * 1024)

    calib = {
        "schema": "tenebrae.iter5a.calibration/1",
        "phase": "A",
        "codex": codex,
        "about_banner": about,
        "advanced_layout": {
            "path": "assets/advanced_layout.json",
            "schema": layout["schema"],
            "tabs": len(layout["tabs"]),
            "controls": sum(1 for t in layout["tabs"] for c in t["controls"]
                            if c["id"].startswith("ADV_") or c["id"] == "SYS_MIDI_CHANNEL"),
        },
        "assets_budget": {
            "groups_bytes": groups,
            "total_bytes": total,
            "total_mib": round(total / (1024 * 1024), 4),
            "limit_mib": BUDGET_MIB,
            "pass": budget_gate,
        },
        "gates": {
            **codex["gates"],
            "about_banner_audit": about["pass"],
            "assets_budget_5a": budget_gate,
        },
    }
    calib["pass"] = all(calib["gates"].values())
    save_json(OUT / "calibration_iter_5a.json", calib)

    print(json.dumps({
        "pass": calib["pass"],
        "gates": len(calib["gates"]),
        "codex_bytes": groups["codex"],
        "about_bytes": groups["about_banner"],
        "total_mib": calib["assets_budget"]["total_mib"],
        "limit_mib": BUDGET_MIB,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
