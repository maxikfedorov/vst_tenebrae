#!/usr/bin/env python3
"""Iteration 5A validation + numeric mockup renderer (no vision model).

Checks:
  * 7 calibrated Caravaggio codex plates (384x384 RGB, dark edges)
  * About banner (930x255 RGB, 3.647 aspect)
  * assets/ budget <= 4.65 MiB
  * 36/36 registry parity (35 ADV_* + SYS_MIDI_CHANNEL)
  * Advanced drawer / About geometry, air, font floor, contrast
  * spotlight, dimming and dynamic Tab III codex contracts
  * two numeric mockup collages in docs/iterations/iter_5a/plots/

Outputs:
    docs/iterations/iter_5a/plots/validation_iter_5a.json
    docs/iterations/iter_5a/plots/mockup_5a_tabs_1_to_3.png
    docs/iterations/iter_5a/plots/mockup_5a_tabs_4_5_and_about.png

Run:
    .venv/bin/python src/scripts/validate_iter_5a.py
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
OUT = ROOT / "docs" / "iterations" / "iter_5a"
PLOTS = OUT / "plots"
DATA = ROOT / "data" / "iter_5a"
for p in (OUT, PLOTS, DATA):
    p.mkdir(parents=True, exist_ok=True)

FONT_REG = ASSETS / "UISans-Regular.ttf"
FONT_BOLD = ASSETS / "UISans-Bold.ttf"
FONT_DISP = ASSETS / "EBGaramond12-Bold.ttf"

REGISTRY_MD = ROOT / "docs" / "PARAMETER_REGISTRY.md"
LAYOUT = json.loads((ASSETS / "layout.json").read_text(encoding="utf-8"))
ADV = json.loads((ASSETS / "advanced_layout.json").read_text(encoding="utf-8"))

BUDGET_MIB = 4.65
CODEX_NAMES = [
    "codex_tab1_di_sculpt.jpg", "codex_tab2_clank.jpg", "codex_tab3_boil.jpg",
    "codex_tab3_sub.jpg", "codex_tab3_fold.jpg", "codex_tab4_register.jpg",
    "codex_tab5_amp_interface.jpg",
]
TAB_I_IDS = [
    "ADV_INPUT_TRIM", "ADV_GATE_ENABLE", "ADV_GATE_THRESH", "ADV_GATE_RELEASE",
    "ADV_DEHUM_MIX", "ADV_DEHUM_VOICE", "ADV_PICK_ATTACK", "ADV_MUD_CUT",
]
TAB_II_IDS = [
    "ADV_TIGHT_FREQ_LINK", "ADV_HPF_MANUAL", "ADV_CLANK_FREQ", "ADV_CLANK_ASYM",
    "ADV_CLANK_KNEE", "ADV_FIZZ_LPF", "ADV_CLANK_SAG",
]
TAB_III_IDS = [
    "ADV_STARVE_VOLT", "ADV_SPUTTER_GATE", "ADV_SUB_HPF", "ADV_SUB_OCT_UP",
    "ADV_FOLD_SYM", "ADV_CORE_XOVER", "ADV_FUZZ_TONE", "ADV_BOIL_GAIN",
]
TAB_IV_IDS = [
    "ADV_REG_SENS", "ADV_REG_ULTRALOW", "ADV_REG_CHORD_ASSIST",
    "ADV_REG_LEAD_SMOOTH", "ADV_REG_ATTACK_MS", "ADV_REG_RELEASE_MS",
    "ADV_REG_BLANK_MS",
]
TAB_V_IDS = [
    "ADV_AMP_PROFILE", "ADV_STACK_ORDER", "ADV_BOIL_LATCH",
    "ADV_OVERSAMPLING", "ADV_STEREO_MODE", "SYS_MIDI_CHANNEL",
]
EXPECTED_TAB_IDS = [TAB_I_IDS, TAB_II_IDS, TAB_III_IDS, TAB_IV_IDS, TAB_V_IDS]
EXPECTED_SPOTLIGHT = [
    {"CORE_TIGHT"},
    {"CORE_TIGHT", "CORE_CLANK", "CORE_PUSH"},
    {"CORE_BOIL", "CORE_WEIGHT", "CORE_CORE"},
    {"CORE_TIGHT", "CORE_CLANK", "CORE_BOIL", "CORE_CORE"},
    {"CORE_PUSH", "CORE_CORE"},
]
EXPECTED_FUZZ_DIM = {
    "BOIL": {"ADV_SUB_HPF", "ADV_SUB_OCT_UP", "ADV_FOLD_SYM"},
    "SUB": {"ADV_STARVE_VOLT", "ADV_SPUTTER_GATE", "ADV_FOLD_SYM"},
    "FOLD": {"ADV_STARVE_VOLT", "ADV_SPUTTER_GATE", "ADV_SUB_HPF", "ADV_SUB_OCT_UP"},
}
CORE_DEFAULTS = {
    "CORE_TIGHT": (50.0, 0.0, 100.0), "CORE_CLANK": (50.0, 0.0, 100.0),
    "CORE_PUSH": (0.0, 0.0, 20.0), "CORE_BOIL": (50.0, 0.0, 100.0),
    "CORE_WEIGHT": (50.0, 0.0, 100.0), "CORE_CORE": (50.0, 0.0, 100.0),
}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rel_lum(h: str) -> float:
    r, g, b = [c / 255.0 for c in hex_rgb(h)]
    vals = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
            for c in (r, g, b)]
    return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]


def contrast(fg: str, bg: str) -> float:
    a, b = rel_lum(fg), rel_lum(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


FONT_CACHE: dict[tuple[str, float], ImageFont.FreeTypeFont] = {}


def get_font(path: Path, size: float) -> ImageFont.FreeTypeFont:
    key = (str(path), float(size))
    if key not in FONT_CACHE:
        FONT_CACHE[key] = ImageFont.truetype(str(path), float(size))
    return FONT_CACHE[key]


def text_width(text: str, path: Path, size: float) -> float:
    return float(get_font(path, size).getlength(text))


def wrap_lines(text: str, path: Path, size: float, max_w: float) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = w if not cur else cur + " " + w
        if text_width(cand, path, size) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def rects_overlap(a, b, eps: float = 1e-6) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (ax < bx + bw - eps and ax + aw > bx + eps
            and ay < by + bh - eps and ay + ah > by + eps)


def luma(arr: np.ndarray) -> np.ndarray:
    return 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]


def parse_registry() -> dict[str, dict]:
    text = REGISTRY_MD.read_text(encoding="utf-8")
    row_re = re.compile(r"^\|\s*`([^`]+)`\s*\|(.+)\|\s*$")
    choice_re = re.compile(r"(?:^|,\s*)(\d+)=([^,]+)")
    rows: dict[str, dict] = {}
    for line in text.splitlines():
        m = row_re.match(line.strip())
        if not m:
            continue
        pid = m.group(1)
        if not (pid.startswith("ADV_") or pid == "SYS_MIDI_CHANNEL"):
            continue
        cells = [c.strip().strip("`") for c in m.group(2).split("|")]
        if len(cells) < 9:
            continue
        display_name, ptype, rng, taper, default, unit = cells[0:6]
        entry = {"id": pid, "display_name": display_name, "type": ptype,
                 "range_text": rng, "unit": "" if unit in ("—", "-", "") else unit,
                 "role": cells[8]}
        if ptype == "Float":
            lo, hi = rng.split("..")
            entry.update({"min": float(lo), "max": float(hi),
                          "default": float(default), "logarithmic": taper == "log"})
        elif ptype == "Bool":
            entry["default"] = default == "true"
        elif ptype == "Choice":
            if pid == "SYS_MIDI_CHANNEL":
                entry["choices"] = ["Omni"] + [str(i) for i in range(1, 17)]
                entry["default"] = 0
            else:
                pairs = choice_re.findall(rng)
                entry["choices"] = [label.strip() for _, label in pairs]
                entry["default"] = int(default)
        rows[pid] = entry
    return rows


REGISTRY = parse_registry()


# --------------------------------------------------------------------------- #
# gates
# --------------------------------------------------------------------------- #
def check_codex() -> tuple[bool, dict]:
    rows = {}
    ok = True
    for name in CODEX_NAMES:
        path = ASSETS / name
        if not path.exists():
            ok = False
            rows[name] = {"exists": False}
            continue
        with Image.open(path) as im:
            im.load()
            mode, size = im.mode, list(im.size)
            arr = np.asarray(im.convert("RGB"), dtype=np.float64)
        l = luma(arr)
        band = 10
        ring = np.concatenate([l[:band, :].ravel(), l[-band:, :].ravel(),
                               l[:, :band].ravel(), l[:, -band:].ravel()])
        r = {
            "exists": True, "mode": mode, "size": size,
            "bytes": path.stat().st_size,
            "luma_std": round(float(l.std()), 3),
            "edge_ring_luma": round(float(ring.mean()), 3),
            "pass": bool(mode == "RGB" and size == [384, 384]
                         and float(l.std()) > 20.0 and float(ring.mean()) < 45.0),
        }
        ok = ok and r["pass"]
        rows[name] = r
    ok = ok and len(rows) == 7
    return ok, {"count": len(rows), "rows": rows}


def check_about_banner() -> tuple[bool, dict]:
    path = ASSETS / "about_banner.jpg"
    with Image.open(path) as im:
        im.load()
        mode, size = im.mode, list(im.size)
        arr = np.asarray(im.convert("RGB"), dtype=np.float64)
    l = luma(arr)
    aspect = size[0] / float(size[1])
    r = {
        "mode": mode, "size": size, "bytes": path.stat().st_size,
        "aspect": round(aspect, 6), "target_aspect": round(620.0 / 170.0, 6),
        "luma_std": round(float(l.std()), 3),
        "pass": bool(mode == "RGB" and size == [930, 255]
                     and abs(aspect - 620.0 / 170.0) <= 0.01
                     and float(l.std()) > 20.0),
    }
    return r["pass"], r


def check_budget() -> tuple[bool, dict]:
    groups = {"fonts": 0, "json": 0, "codex": 0, "about_banner": 0, "legacy_raster": 0}
    total = 0
    for p in sorted(ASSETS.iterdir()):
        if not p.is_file():
            continue
        sz = p.stat().st_size
        total += sz
        if p.suffix == ".ttf":
            groups["fonts"] += sz
        elif p.suffix == ".json":
            groups["json"] += sz
        elif p.name in CODEX_NAMES:
            groups["codex"] += sz
        elif p.name == "about_banner.jpg":
            groups["about_banner"] += sz
        else:
            groups["legacy_raster"] += sz
    ok = total <= int(BUDGET_MIB * 1024 * 1024)
    return ok, {"groups_bytes": groups, "total_bytes": total,
                "total_mib": round(total / (1024 * 1024), 4),
                "limit_mib": BUDGET_MIB, "pass": ok}


def check_registry_parity() -> tuple[bool, dict]:
    registry_ids = set(REGISTRY.keys())
    controls = []
    tab_counts = []
    for tab in ADV["tabs"]:
        ids = [c["id"] for c in tab["controls"]]
        reg_ids = [i for i in ids if i in registry_ids]
        tab_counts.append(len(reg_ids))
        controls.extend(reg_ids)
    duplicates = sorted({i for i in controls if controls.count(i) > 1})
    missing = sorted(registry_ids - set(controls))
    extra = sorted(set(controls) - registry_ids)
    per_tab_ok = True
    for tab, expected in zip(ADV["tabs"], EXPECTED_TAB_IDS):
        got = [c["id"] for c in tab["controls"] if c["id"] in registry_ids]
        per_tab_ok = per_tab_ok and got == expected
    ok = bool(len(controls) == 36 and len(registry_ids) == 36
              and not duplicates and not missing and not extra
              and per_tab_ok and len(ADV["tabs"]) == 5)
    return ok, {
        "registry_total": len(registry_ids),
        "layout_total": len(controls),
        "tab_counts": tab_counts,
        "duplicates": duplicates,
        "missing": missing,
        "extra": extra,
        "per_tab_ok": per_tab_ok,
        "sys_midi_channel_count": sum(1 for t in ADV["tabs"]
                                      for c in t["controls"]
                                      if c["id"] == "SYS_MIDI_CHANNEL"),
    }


def check_geometry_air() -> tuple[bool, dict]:
    failures: list[str] = []
    typo = ADV["typography"]
    drawer = ADV["drawer"]
    bounds = drawer["bounds"]

    def require(cond: bool, msg: str) -> None:
        if not cond:
            failures.append(msg)

    # Drawer top / air.
    require(bounds == [0.0, 304.0, 960.0, 416.0], "drawer bounds != [0,304,960,416]")
    require(drawer["top_y"] == 304.0 and drawer["bottom_y"] == 720.0, "drawer y mismatch")
    top_bottom = float(LAYOUT["top_row_labels"]["bottom_y"])
    air = 304.0 - top_bottom
    require(air >= 10.0, f"air below top labels {air:.3f} < 10")
    require(abs(ADV["top_row_labels"]["air_to_drawer_px"] - air) < 0.01,
            "air_to_drawer_px mismatch")

    # Typography floor.
    require(typo["floor_tag_px"] >= 10.0, "tag floor < 10")
    require(typo["floor_control_px"] >= 11.5, "control floor < 11.5")
    require(typo["tab_label_px"] >= 11.5, "tab label < 11.5")
    require(typo["card_label_px"] >= 11.5, "card label < 11.5")
    require(typo["card_value_px"] >= 11.5, "card value < 11.5")
    require(typo["card_hint_px"] >= 10.0, "card hint < 10")
    require(typo["caption_title_px"] >= 15.0, "caption title < 15")
    require(typo["caption_body_px"] >= 11.5, "caption body < 11.5")
    require(typo["info_body_px"] >= 10.0, "info body < 10")
    require(typo["about_title_px"] >= 24.0, "about title < 24")
    require(typo["about_body_px"] >= 11.5, "about body < 11.5")

    # Tabs strip and close.
    close = drawer["close"]["bounds"]
    require(close[2] == 28 and close[3] == 28, "close button not 28x28")
    require(close[0] >= 0 and close[0] + close[2] <= 960
            and close[1] >= bounds[1] and close[1] + close[3] <= bounds[1] + bounds[3],
            "close button outside drawer")
    tab_rects = []
    for tab in ADV["tabs"]:
        r = tab["tab_rect"]
        tab_rects.append(r)
        require(r[1] >= 305.0 and r[3] == 36.0, f"tab {tab['id']} strip mismatch")
        require(r[0] >= 0 and r[0] + r[2] <= close[0] - 8.0,
                f"tab {tab['id']} overlaps close area")
        tw = text_width(tab["label"], FONT_BOLD, typo["tab_label_px"])
        require(tw <= r[2] - 12.0, f"tab label overflow {tab['label']} ({tw:.1f}px)")
        require(not rects_overlap(r, close), f"tab {tab['id']} overlaps close")
    for i in range(len(tab_rects)):
        for j in range(i + 1, len(tab_rects)):
            require(not rects_overlap(tab_rects[i], tab_rects[j]),
                    f"tabs {i}/{j} overlap")

    # Cards / info cells.
    left_zone = drawer["left_zone"]
    single_cards = 0
    info_cells = 0
    min_top_air, min_label_air, min_value_air, min_bottom_air = 999.0, 999.0, 999.0, 999.0
    for tab in ADV["tabs"]:
        rects = []
        for c in tab["controls"]:
            r = c["bounds"]
            rects.append(r)
            require(r[0] >= left_zone[0] and r[0] + r[2] <= left_zone[0] + left_zone[2],
                    f"{c['id']} outside left zone x")
            require(r[1] >= left_zone[1] and r[1] + r[3] <= left_zone[1] + left_zone[3],
                    f"{c['id']} outside left zone y")
            require(r[0] + r[2] <= drawer["codex_frame"][0] - 8.0,
                    f"{c['id']} overlaps codex column")
            if c.get("type") in ("info", "brain_monitor", "cc_map"):
                info_cells += 1
                title_w = text_width(c["title"], FONT_BOLD, typo["info_title_px"])
                require(title_w <= r[2] - 24.0, f"info title overflow {c['id']}")
                if c.get("type") == "cc_map":
                    col_w = (r[2] - 28.0 - 10.0) / 2.0
                    for pid, cc in c.get("mock_bindings", []):
                        used = (text_width(pid, FONT_REG, typo["floor_tag_px"])
                                + text_width(f"CC {cc}", FONT_BOLD, typo["floor_tag_px"]) + 10.0)
                        require(used <= col_w, f"cc binding overflow {pid}")
                    hint_w = text_width(c.get("hint", ""), FONT_REG, typo["card_hint_px"])
                    require(hint_w <= r[2] - 28.0, "cc hint overflow")
                if "lines" in c:
                    for ln in c["lines"]:
                        for seg in wrap_lines(ln, FONT_REG, typo["info_body_px"], r[2] - 28.0):
                            require(text_width(seg, FONT_REG, typo["info_body_px"]) <= r[2] - 24.0,
                                    f"info line overflow {c['id']}")
                continue
            single_cards += 1
            x, y, w, h = r
            require(w == 157.5 and h == 174.0, f"{c['id']} card size {w}x{h}")
            lr, cr, vr, hr, br = (c["label_rect"], c["control_rect"], c["value_rect"],
                                  c["hint_rect"], c["bar_rect"])
            for nm, q in (("label", lr), ("control", cr), ("value", vr),
                          ("hint", hr), ("bar", br)):
                require(q[0] >= x - 0.01 and q[0] + q[2] <= x + w + 0.01
                        and q[1] >= y - 0.01 and q[1] + q[3] <= y + h + 0.01,
                        f"{c['id']} {nm} outside card")
            top_air = lr[1] - y
            label_air = cr[1] - (lr[1] + lr[3])
            value_air = vr[1] - (cr[1] + cr[3])
            bottom_air = (y + h) - max(vr[1] + vr[3], hr[1] + hr[3], br[1] + br[3])
            min_top_air = min(min_top_air, top_air)
            min_label_air = min(min_label_air, label_air)
            min_value_air = min(min_value_air, value_air)
            min_bottom_air = min(min_bottom_air, bottom_air)
            require(top_air >= 7.0, f"{c['id']} top air {top_air}")
            require(label_air >= 7.0, f"{c['id']} label->control air {label_air}")
            require(value_air >= 5.0, f"{c['id']} control->value air {value_air}")
            require(bottom_air >= 6.0, f"{c['id']} bottom air {bottom_air}")
            if c.get("widget") == "knob":
                require(54.0 <= c["knob_diameter"] <= 58.0,
                        f"{c['id']} knob diameter {c['knob_diameter']}")
            lw = text_width(c["label"], FONT_BOLD, typo["card_label_px"])
            require(lw <= lr[2] - 4.0, f"{c['id']} label overflow ({lw:.1f}px)")
            hw = text_width(c["hint"], FONT_REG, typo["card_hint_px"])
            require(hw <= hr[2] - 2.0, f"{c['id']} hint overflow ({hw:.1f}px)")
            reg = REGISTRY[c["id"]]
            if reg["type"] == "Float":
                val = format_value(reg, reg["default"])
                vw = text_width(val, FONT_REG, typo["card_value_px"])
                require(vw <= vr[2] - 2.0, f"{c['id']} value overflow ({val} {vw:.1f}px)")
            elif reg["type"] == "Choice":
                for ch in reg["choices"]:
                    vw = text_width(ch, FONT_REG, typo["card_value_px"])
                    require(vw <= vr[2] - 2.0,
                            f"{c['id']} choice overflow ({ch} {vw:.1f}px)")
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                require(not rects_overlap(rects[i], rects[j]),
                        f"tab {tab['id']} cells {i}/{j} overlap")

    # Codex canvas.
    img_r = drawer["codex_image"]
    frame_r = drawer["codex_frame"]
    cap_r = drawer["codex_caption"]
    require(img_r == [694.0, 350.0, 248.0, 248.0], "codex image rect mismatch")
    require(frame_r == [693.0, 349.0, 250.0, 250.0], "codex frame rect mismatch")
    require(not rects_overlap(img_r, left_zone), "codex overlaps left zone")
    require(not rects_overlap(cap_r, img_r), "codex caption overlaps image")
    require(cap_r[1] + cap_r[3] <= 720.0 and cap_r[0] + cap_r[2] <= 960.0,
            "codex caption outside canvas")
    for tab in ADV["tabs"]:
        title = tab["caption_title"]
        require(text_width(title, FONT_DISP, typo["caption_title_px"]) <= cap_r[2] - 8.0,
                f"caption title overflow {tab['id']}")
        require(2 <= len(tab["caption_lines"]) <= 3,
                f"caption lines count {tab['id']}")
        for line in tab["caption_lines"]:
            require(text_width(line, FONT_REG, typo["caption_body_px"]) <= cap_r[2] - 12.0,
                    f"caption line overflow {tab['id']}: {line}")
        require((ASSETS / tab["codex"]["asset"]).exists(),
                f"missing codex asset {tab['codex']['asset']}")
    modes = ADV["tabs"][2]["codex"]["modes"]
    for mode in ("BOIL", "SUB", "FOLD"):
        require(mode in modes and (ASSETS / modes[mode]["asset"]).exists(),
                f"missing Tab III codex mode {mode}")
        if mode in modes:
            for line in modes[mode]["caption_lines"]:
                require(text_width(line, FONT_REG, typo["caption_body_px"]) <= cap_r[2] - 12.0,
                        f"Tab III caption line overflow {mode}")

    # About overlay geometry.
    about = ADV["about"]
    card = about["card_bounds"]
    require(card == [160.0, 145.0, 640.0, 430.0], "about card bounds mismatch")
    require(abs((card[0] + card[2] / 2) - 480.0) < 0.01
            and abs((card[1] + card[3] / 2) - 360.0) < 0.01, "about card not centred")
    ban = about["banner"]["bounds"]
    require(ban == [170.0, 155.0, 620.0, 170.0], "about banner bounds mismatch")
    require(abs(ban[0] - card[0] - 10.0) < 0.01 and abs(ban[1] - card[1] - 10.0) < 0.01,
            "about banner inset != 10px")
    require(about["backdrop_alpha"] == 0.72, "about backdrop alpha != 0.72")
    elems = about["elements"]
    for key, e in elems.items():
        r = e["bounds"]
        require(r[0] >= card[0] and r[0] + r[2] <= card[0] + card[2]
                and r[1] >= card[1] and r[1] + r[3] <= card[1] + card[3],
                f"about {key} outside card")
        require(not rects_overlap(r, ban), f"about {key} overlaps banner")
        if key in ("close", "divider"):
            continue
        font_path = FONT_DISP if e["font"] == "EBGaramond12-Bold" else FONT_BOLD
        size = float(e["size"])
        require(size >= (24.0 if key == "title" else 11.0), f"about {key} font too small")
        tw = text_width(e["text"], font_path, size)
        require(tw <= r[2] - 2.0, f"about {key} text overflow ({tw:.1f}px)")

    # Contrast pairs.
    contrast_rows = []
    contrast_ok = True
    for pair in ADV["contrast_pairs"]:
        ratio = contrast(pair["fg"], pair["bg"])
        passed = ratio >= pair["min"]
        contrast_ok = contrast_ok and passed
        contrast_rows.append({"role": pair["role"], "ratio": round(ratio, 3),
                              "min": pair["min"], "pass": passed})
    require(contrast_ok, "contrast pair below threshold")

    require(single_cards == 36 and info_cells == 3,
            f"controls classified {single_cards} cards / {info_cells} info")
    metrics = {
        "drawer_bounds": bounds,
        "top_y": drawer["top_y"],
        "air_below_labels_px": round(air, 3),
        "tab_rects": tab_rects,
        "close_rect": close,
        "single_cards": single_cards,
        "info_cells": info_cells,
        "min_top_air_px": round(min_top_air, 3),
        "min_label_to_control_air_px": round(min_label_air, 3),
        "min_control_to_value_air_px": round(min_value_air, 3),
        "min_bottom_air_px": round(min_bottom_air, 3),
        "knob_diameter": 56.0,
        "codex_image": img_r,
        "codex_caption": cap_r,
        "about_card": card,
        "about_banner": ban,
        "contrast": contrast_rows,
        "failures": failures,
    }
    return len(failures) == 0, metrics


def check_contract() -> tuple[bool, dict]:
    failures: list[str] = []
    sp = ADV["spotlight"]
    if abs(sp["alpha"] - 0.42) > 0.01:
        failures.append("spotlight alpha != 0.42")
    if sp["hole_radius"] < 38.0 or sp["hole_radius"] > 48.0:
        failures.append("spotlight hole radius outside 38..48")
    if sp["veil_bounds"] != [0.0, 48.0, 960.0, 256.0]:
        failures.append("spotlight veil bounds mismatch")
    cut = sp["label_band_cutout"]
    lbl_top = ADV["top_row_labels"]["top_y"]
    lbl_bot = ADV["top_row_labels"]["bottom_y"]
    if not (cut[1] <= lbl_top and cut[1] + cut[3] >= lbl_bot):
        failures.append("spotlight label cutout does not cover baked labels")
    knob_centers = {k["id"]: k["center"] for k in LAYOUT["knobs"]}
    for i, tab in enumerate(ADV["tabs"]):
        got = set(tab["spotlight"])
        if got != EXPECTED_SPOTLIGHT[i]:
            failures.append(f"tab {i} spotlight {sorted(got)} != expected")
        for kid in got:
            if kid not in knob_centers:
                failures.append(f"spotlight knob {kid} not in layout.json")

    # Dimming rules.
    for tab in ADV["tabs"]:
        for c in tab["controls"]:
            if c.get("id") in ("ADV_GATE_THRESH", "ADV_GATE_RELEASE"):
                dw = c.get("dim_when")
                if not (dw and dw["param"] == "ADV_GATE_ENABLE" and dw["value"] is False):
                    failures.append(f"{c['id']} missing GATE_ENABLE dim rule")
            if c.get("id") == "ADV_DEHUM_VOICE":
                dw = c.get("dim_when")
                if not (dw and dw["param"] == "ADV_DEHUM_MIX" and dw["op"] == "le"
                        and dw["value"] == 0.0):
                    failures.append("ADV_DEHUM_VOICE missing DEHUM_MIX=0 dim rule")
            if c.get("id") == "ADV_HPF_MANUAL":
                dw = c.get("dim_when")
                if not (dw and dw["param"] == "ADV_TIGHT_FREQ_LINK" and dw["value"] is True):
                    failures.append("ADV_HPF_MANUAL missing LINK dim rule")
            if c.get("id") == "info_brain_monitor":
                dw = c.get("dim_when")
                if not (dw and dw["param"] == "CORE_REGISTER" and dw["value"] == 0):
                    failures.append("brain monitor missing RAW dim rule")
    dims = ADV["tabs"][2].get("dim_by_fuzz_mode", {})
    for mode, expected in EXPECTED_FUZZ_DIM.items():
        if set(dims.get(mode, [])) != expected:
            failures.append(f"Tab III dim modes {mode} mismatch")
    modes = ADV["tabs"][2]["codex"]["modes"]
    expected_assets = {"BOIL": "codex_tab3_boil.jpg", "SUB": "codex_tab3_sub.jpg",
                       "FOLD": "codex_tab3_fold.jpg"}
    for mode, asset in expected_assets.items():
        if modes.get(mode, {}).get("asset") != asset:
            failures.append(f"Tab III dynamic codex {mode} != {asset}")

    # About fields required by the brief.
    about_text = " ".join(e.get("text", "") for e in ADV["about"]["elements"].values())
    for needle in ("TENEBRAE", "Pre-Amp DI Sculptor & Synth Fuzz", "v0.5.0",
                   "Maxim Fedorov", "GNU GPLv3", "RegisterBrain", "Close"):
        if needle not in about_text:
            failures.append(f"about missing text {needle}")
    return len(failures) == 0, {
        "failures": failures,
        "spotlight_tabs": [t["spotlight"] for t in ADV["tabs"]],
        "fuzz_dim_sets": {k: sorted(v) for k, v in dims.items()},
        "tab3_codex_modes": {k: v["asset"] for k, v in modes.items()},
    }


def check_phase_a_scope() -> tuple[bool, dict]:
    cmd = ["git", "status", "--porcelain", "--",
           "src/dsp", "src/processor", "src/ui", "src/cli", "CMakeLists.txt"]
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
    return len(lines) == 0, {"changed_cpp_or_cmake": lines}


# --------------------------------------------------------------------------- #
# value formatting + mockup rendering
# --------------------------------------------------------------------------- #
def format_value(reg: dict, value) -> str:
    if reg["type"] == "Bool":
        return "ON" if bool(value) else "OFF"
    if reg["type"] == "Choice":
        idx = max(0, min(len(reg["choices"]) - 1, int(round(float(value)))))
        return reg["choices"][idx]
    v = float(value)
    unit = reg["unit"]
    if unit == "dB":
        return f"{v:+.1f} dB"
    if unit == "dBFS":
        return f"{v:.0f} dBFS"
    if unit == "%":
        return f"{v:.0f} %"
    if unit == "ms":
        return f"{v:.1f} ms" if v < 10.0 else f"{v:.0f} ms"
    if unit == "Hz":
        return f"{v / 1000.0:.2f} kHz" if v >= 1000.0 else f"{v:.0f} Hz"
    return f"{v:.1f}"


def normalized_value(reg: dict, value) -> float:
    if reg["type"] == "Bool":
        return 1.0 if value else 0.0
    if reg["type"] == "Choice":
        n = max(1, len(reg["choices"]) - 1)
        return max(0.0, min(1.0, float(value) / n))
    lo, hi = float(reg["min"]), float(reg["max"])
    return max(0.0, min(1.0, (float(value) - lo) / max(1e-9, hi - lo)))


def evaluate_dim(dw: dict, values: dict) -> bool:
    if not dw:
        return False
    v = values.get(dw["param"])
    op = dw.get("op", "eq")
    if op == "eq":
        return v == dw["value"]
    if op == "le":
        return float(v) <= float(dw["value"])
    if op == "ge":
        return float(v) >= float(dw["value"])
    return False


class MockupRenderer:
    def __init__(self) -> None:
        self.bg = Image.open(ASSETS / "bg_tenebrae.jpg").convert("RGB").resize((960, 720), Image.LANCZOS)
        body_src = Image.open(ASSETS / "pedal_body.png").convert("RGBA")
        self.body = body_src.resize((645, 595), Image.LANCZOS)
        plate = Image.open(ASSETS / "pedal_boil.jpg").convert("RGB").resize((645, 595), Image.LANCZOS)
        self.plate = plate.convert("RGBA")
        self.plate.putalpha(self.body.getchannel("A"))
        self.knob_big = Image.open(ASSETS / "knob_tenebrae.png").convert("RGBA").resize((76, 76), Image.LANCZOS)
        self.knob_card = Image.open(ASSETS / "knob_tenebrae.png").convert("RGBA").resize((56, 56), Image.LANCZOS)
        self.icon_undo = Image.open(ASSETS / "icon_undo.png").convert("RGBA").resize((16, 16), Image.LANCZOS)
        self.icon_redo = Image.open(ASSETS / "icon_redo.png").convert("RGBA").resize((16, 16), Image.LANCZOS)
        self.icon_lock = Image.open(ASSETS / "icon_lock_closed.png").convert("RGBA").resize((14, 14), Image.LANCZOS)

    # -------------------------------------------------------------- base --
    def base_screen(self) -> Image.Image:
        canvas = Image.new("RGBA", (960, 720), (20, 17, 13, 255))
        canvas.paste(self.bg, (0, 0))
        canvas.alpha_composite(self.body, (158, 87))
        canvas.alpha_composite(self.plate, (158, 87))
        for k in LAYOUT["knobs"]:
            v, lo, hi = CORE_DEFAULTS[k["id"]]
            norm = (v - lo) / (hi - lo)
            ang = -135.0 + norm * 270.0
            rot = self.knob_big.rotate(-ang, resample=Image.BICUBIC)
            cx, cy = k["center"]
            canvas.alpha_composite(rot, (int(round(cx - 38)), int(round(cy - 38))))
        self._draw_top_bar(canvas)
        return canvas

    def _draw_top_bar(self, canvas: Image.Image) -> None:
        d = ImageDraw.Draw(canvas)
        d.rectangle([0, 0, 959, 47], fill=(0x15, 0x13, 0x11, 255))
        d.line([0, 47, 959, 47], fill=(0x8A, 0x6D, 0x3B, 255))
        tb = LAYOUT["top_bar"]["elements"]
        reg = get_font(FONT_REG, 11.5)
        bold = get_font(FONT_BOLD, 11.5)
        disp = get_font(FONT_DISP, 12.0)

        def text_rect(val: str, key: str, font, fill=(0xE8, 0xDC, 0xC8, 255),
                      fill_box=False):
            x, y, w, h = tb[key]["rect"]
            if fill_box:
                d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=3,
                                    fill=(0x1E, 0x1B, 0x17, 255),
                                    outline=(0x4E, 0x40, 0x29, 255), width=1)
            d.text((x + w / 2, y + h / 2), val, font=font, fill=fill, anchor="mm")

        d.text((12, 24), "FEDOROV / TENEBRAE", font=disp, fill=(0xE8, 0xDC, 0xC8, 255), anchor="lm")
        d.line([102, 14, 102, 33], fill=(0x8A, 0x6D, 0x3B, 255))
        canvas.alpha_composite(self.icon_undo, (118, 16))
        canvas.alpha_composite(self.icon_redo, (154, 16))
        text_rect("A > B", "ab", bold, fill_box=True)
        d.line([254, 14, 254, 33], fill=(0x8A, 0x6D, 0x3B, 255))
        text_rect("<", "prev", bold)
        px, py, pw, ph = tb["preset"]["rect"]
        d.rounded_rectangle([px, py, px + pw - 1, py + ph - 1], radius=3,
                            fill=(0x11, 0x0F, 0x0D, 255),
                            outline=(0x4E, 0x40, 0x29, 255), width=1)
        d.text((px + 8, py + ph / 2 - 3), "A1 Loathe Clank", font=reg,
               fill=(0xE8, 0xDC, 0xC8, 255), anchor="lm")
        d.text((px + pw - 13, py + ph / 2 - 3), "v", font=bold,
               fill=(0xE8, 0xDC, 0xC8, 255), anchor="mm")
        text_rect(">", "next", bold)
        sx, sy, sw, sh = tb["save"]["rect"]
        d.rounded_rectangle([sx, sy, sx + sw - 1, sy + sh - 1], radius=3,
                            outline=(0x4E, 0x40, 0x29, 255), width=1)
        d.rectangle([sx + 8, sy + 7, sx + 20, sy + 21], outline=(0xE8, 0xDC, 0xC8, 255), width=1)
        d.line([sx + 10, sy + 13, sx + 18, sy + 13], fill=(0xE8, 0xDC, 0xC8, 255))
        d.line([556, 14, 556, 33], fill=(0x8A, 0x6D, 0x3B, 255))
        text_rect("ADVANCED", "advanced", bold, fill=(0xF0, 0xC7, 0x6E, 255), fill_box=True)
        d.line([652, 14, 652, 33], fill=(0x8A, 0x6D, 0x3B, 255))
        d.text((662, 24), "MIX", font=bold, fill=(0xA9, 0x97, 0x77, 255), anchor="lm")
        mx, my, mw, mh = tb["mix_knob"]["rect"]
        d.ellipse([mx + 3, my + 3, mx + mw - 4, my + mh - 4], fill=(0x26, 0x22, 0x1C, 255),
                  outline=(0x6E, 0x58, 0x34, 255), width=1)
        d.line([mx + mw / 2, my + mh / 2, mx + mw / 2, my + 8], fill=(0xE8, 0xDC, 0xC8, 255))
        lx, ly, lw, lh = tb["mix_lock"]["rect"]
        canvas.alpha_composite(self.icon_lock, (lx + 4, ly + 7))
        d.text((760, 24), "OUT", font=bold, fill=(0xA9, 0x97, 0x77, 255), anchor="lm")
        ox, oy, ow, oh = tb["out_knob"]["rect"]
        d.ellipse([ox + 3, oy + 3, ox + ow - 4, oy + oh - 4], fill=(0x26, 0x22, 0x1C, 255),
                  outline=(0x6E, 0x58, 0x34, 255), width=1)
        d.line([ox + ow / 2, oy + oh / 2, ox + ow / 2 + 4, oy + 9], fill=(0xE8, 0xDC, 0xC8, 255))
        mrx, mry, mrw, mrh = tb["meter"]["rect"]
        for i, (lab, frac) in enumerate((("IN", 0.55), ("OUT", 0.42))):
            yy = mry + 3 + i * 12
            d.text((mrx, yy + 4), lab, font=get_font(FONT_REG, 10.0),
                   fill=(0xA9, 0x97, 0x77, 255), anchor="lm")
            bx0, bx1 = mrx + 22, mrx + mrw - 2
            d.rectangle([bx0, yy + 1, bx1, yy + 8], fill=(0x11, 0x0F, 0x0D, 255),
                        outline=(0x2E, 0x27, 0x1C, 255))
            d.rectangle([bx0 + 1, yy + 2, bx0 + 1 + int((bx1 - bx0 - 2) * frac), yy + 7],
                        fill=(0xD8, 0xB8, 0x78, 255))
        text_rect("...", "menu", bold, fill_box=True)

    # -------------------------------------------------------- spotlight --
    def apply_spotlight(self, canvas: Image.Image, tab: dict) -> None:
        sp = ADV["spotlight"]
        mask = Image.new("L", (960, 720), 0)
        md = ImageDraw.Draw(mask)
        vx, vy, vw, vh = sp["veil_bounds"]
        md.rectangle([vx, vy, vx + vw - 1, vy + vh - 1], fill=int(round(sp["alpha"] * 255)))
        cx0, cy0, cw, ch = sp["label_band_cutout"]
        md.rectangle([cx0, cy0, cx0 + cw - 1, cy0 + ch - 1], fill=0)
        centers = {k["id"]: k["center"] for k in LAYOUT["knobs"]}
        r = sp["hole_radius"]
        for kid in tab["spotlight"]:
            cx, cy = centers[kid]
            md.ellipse([cx - r, cy - r, cx + r, cy + r], fill=0)
        veil = Image.new("RGBA", (960, 720), hex_rgb(sp["colour"]) + (255,))
        veil.putalpha(mask)
        canvas.alpha_composite(veil)
        overlay = Image.new("RGBA", (960, 720), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        gr, gg, gb = hex_rgb(sp["glow_colour"])
        for kid in tab["spotlight"]:
            cx, cy = centers[kid]
            rr = 41.0
            od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                       outline=(gr, gg, gb, 210), width=2)
        canvas.alpha_composite(overlay)

    # ----------------------------------------------------------- drawer --
    def render_screen(self, tab_index: int, fuzz_mode: int = 0,
                      about: bool = False) -> Image.Image:
        canvas = self.base_screen()
        if about:
            self._draw_about(canvas)
            return canvas.convert("RGB")
        tab = ADV["tabs"][tab_index]
        self.apply_spotlight(canvas, tab)
        self._draw_drawer(canvas, tab, tab_index, fuzz_mode)
        return canvas.convert("RGB")

    def _draw_drawer(self, canvas: Image.Image, tab: dict, tab_index: int,
                     fuzz_mode: int) -> None:
        d = ImageDraw.Draw(canvas)
        typo = ADV["typography"]
        drawer = ADV["drawer"]
        # upward top shadow (10 px, strictly above y=304)
        for i in range(10):
            alpha = int(round(0.45 * ((10 - i) / 10.0) ** 1.5 * 255))
            if alpha > 0:
                d.line([0, 294 + i, 959, 294 + i], fill=(13, 11, 10, alpha))
        d.rectangle([0, 304, 959, 719], fill=hex_rgb(drawer["bg_colour"]) + (255,))
        d.rectangle([0, 304, 959, 304], fill=hex_rgb(drawer["top_line"]["colour"]) + (255,))
        # tabs strip
        d.rectangle([0, 305, 959, 341], fill=(0x16, 0x13, 0x0F, 255))
        d.line([0, 341, 959, 341], fill=(0x3A, 0x30, 0x20, 255))
        tab_bold = get_font(FONT_BOLD, typo["tab_label_px"])
        for i, t in enumerate(ADV["tabs"]):
            x, y, w, h = t["tab_rect"]
            active = i == tab_index
            if active:
                d.rounded_rectangle([x, y + 1, x + w - 1, y + h - 1], radius=3,
                                    fill=(0x2B, 0x1F, 0x13, 255),
                                    outline=(0x8A, 0x6D, 0x3B, 255), width=1)
                d.line([x + 6, y + h - 2, x + w - 7, y + h - 2],
                       fill=(0xD8, 0xB8, 0x78, 255), width=1)
                fill = (0xF0, 0xC7, 0x6E, 255)
            else:
                d.rounded_rectangle([x, y + 1, x + w - 1, y + h - 1], radius=3,
                                    fill=(0x16, 0x13, 0x0F, 255),
                                    outline=(0x2E, 0x27, 0x1C, 255), width=1)
                fill = (0xC4, 0xB4, 0x98, 255)
            d.text((x + w / 2, y + h / 2), t["label"], font=tab_bold,
                   fill=fill, anchor="mm")
        cx, cy, cw, ch = drawer["close"]["bounds"]
        d.rounded_rectangle([cx, cy, cx + cw - 1, cy + ch - 1], radius=3,
                            fill=(0x1E, 0x1B, 0x17, 255),
                            outline=(0x4E, 0x40, 0x29, 255), width=1)
        d.line([cx + 8, cy + 9, cx + 19, cy + 19], fill=(0xE8, 0xDC, 0xC8, 255), width=1)
        d.line([cx + 19, cy + 9, cx + 8, cy + 19], fill=(0xE8, 0xDC, 0xC8, 255), width=1)

        # values map for dimming / display
        values = {pid: reg["default"] for pid, reg in REGISTRY.items()}
        values.update({k: v[0] for k, v in CORE_DEFAULTS.items()})
        values.update({"CORE_REGISTER": 1.0, "CORE_FUZZ_MODE": float(fuzz_mode)})

        dim_ids = set()
        if "dim_by_fuzz_mode" in tab:
            mode_name = ("BOIL", "SUB", "FOLD")[fuzz_mode]
            dim_ids = set(tab["dim_by_fuzz_mode"].get(mode_name, []))

        for c in tab["controls"]:
            ctype = c.get("type")
            if ctype == "info":
                self._draw_info(canvas, c, typo, dim_active=evaluate_dim(c.get("dim_when"), values))
            elif ctype == "brain_monitor":
                self._draw_brain_monitor(canvas, c, typo, dim_active=evaluate_dim(c.get("dim_when"), values))
            elif ctype == "cc_map":
                self._draw_cc_map(canvas, c, typo)
            else:
                dim = c["id"] in dim_ids or evaluate_dim(c.get("dim_when"), values)
                self._draw_card(canvas, c, typo, values[c["id"]], dim)
        self._draw_codex(canvas, tab, tab_index, fuzz_mode, typo)

    def _draw_card(self, canvas: Image.Image, card: dict, typo: dict,
                   value, dim: bool) -> None:
        d = ImageDraw.Draw(canvas)
        x, y, w, h = card["bounds"]
        fill = (0x17, 0x15, 0x12, 255) if dim else hex_rgb(ADV["drawer"]["panel_colour"]) + (255,)
        outline = (0x2E, 0x27, 0x1C, 255) if dim else (0x3A, 0x30, 0x20, 255)
        d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=6,
                            fill=fill, outline=outline, width=1)
        col_label = (0x9D, 0x8E, 0x75, 255) if dim else (0xE8, 0xDC, 0xC8, 255)
        col_value = (0x9D, 0x8E, 0x75, 255) if dim else (0xF4, 0xD5, 0x8D, 255)
        col_hint = (0x9D, 0x8E, 0x75, 255)
        lr = card["label_rect"]
        d.text((lr[0] + lr[2] / 2, lr[1] + lr[3] / 2), card["label"],
               font=get_font(FONT_BOLD, typo["card_label_px"]),
               fill=col_label, anchor="mm")
        reg = REGISTRY[card["id"]]
        cr = card["control_rect"]
        cx, cy = cr[0] + cr[2] / 2, cr[1] + cr[3] / 2
        widget = card.get("widget", "knob")
        if widget == "knob":
            knob = self.knob_card.copy()
            if dim:
                arr = np.asarray(knob, dtype=np.float64)
                arr[..., :3] *= 0.55
                knob = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
            ang = -135.0 + normalized_value(reg, value) * 270.0
            rot = knob.rotate(-ang, resample=Image.BICUBIC)
            canvas.alpha_composite(rot, (int(round(cx - 28)), int(round(cy - 28))))
            ring = (0x42, 0x37, 0x25, 255) if dim else (0x6E, 0x58, 0x34, 255)
            d.ellipse([cx - 29, cy - 29, cx + 29, cy + 29], outline=ring, width=1)
        elif widget == "toggle" or widget == "segmented":
            self._draw_segments(d, reg, value, cr, dim, typo, full=True)
        elif widget == "grid":
            self._draw_grid(d, reg, value, cr, dim, typo, card["seg_labels"])
        else:  # dropdown
            d.rounded_rectangle([cr[0], cy - 17, cr[0] + cr[2], cy + 17], radius=4,
                                fill=(0x12, 0x0F, 0x0B, 255),
                                outline=(0x4E, 0x40, 0x29, 255), width=1)
            txt = format_value(reg, value)
            d.text((cr[0] + 10, cy), txt, font=get_font(FONT_REG, typo["card_value_px"]),
                   fill=(0xF0, 0xC7, 0x6E, 255) if not dim else (0x9D, 0x8E, 0x75, 255),
                   anchor="lm")
            d.text((cr[0] + cr[2] - 12, cy), "v", font=get_font(FONT_BOLD, typo["card_label_px"]),
                   fill=(0xC4, 0xB4, 0x98, 255), anchor="mm")
        vr = card["value_rect"]
        d.text((vr[0] + vr[2] / 2, vr[1] + vr[3] / 2), format_value(reg, value),
               font=get_font(FONT_REG, typo["card_value_px"]),
               fill=col_value, anchor="mm")
        hr = card["hint_rect"]
        d.text((hr[0] + hr[2] / 2, hr[1] + hr[3] / 2), card["hint"],
               font=get_font(FONT_REG, typo["card_hint_px"]),
               fill=col_hint, anchor="mm")
        br = card["bar_rect"]
        d.rounded_rectangle([br[0], br[1], br[0] + br[2], br[1] + br[3]],
                            radius=2, fill=(0x2E, 0x27, 0x1C, 255))
        frac = normalized_value(reg, value)
        if frac > 0.01:
            fillc = (0x6B, 0x62, 0x53, 255) if dim else (0xD8, 0xB8, 0x78, 255)
            d.rounded_rectangle([br[0], br[1], br[0] + max(3, int(br[2] * frac)),
                                 br[1] + br[3]], radius=2, fill=fillc)

    def _draw_segments(self, d: ImageDraw.ImageDraw, reg: dict, value,
                       cr, dim: bool, typo: dict, full: bool) -> None:
        labels = reg.get("seg_labels", [])
        if not labels:
            labels = reg["choices"] if reg["type"] == "Choice" else ["ON", "OFF"]
        n = 2 if reg["type"] == "Bool" else len(labels)
        if reg["type"] == "Bool":
            labels = ["OFF", "ON"]
            active = 1 if value else 0
        else:
            active = int(round(float(value)))
        x, y, w, h = cr
        gap = 4.0
        seg_w = (w - gap * (n - 1)) / n
        seg_h = 30.0
        y0 = y + (h - seg_h) / 2
        for i, lab in enumerate(labels):
            sx = x + i * (seg_w + gap)
            is_active = i == active
            if is_active and not dim:
                bg, border, fg = (0x2B, 0x1F, 0x13, 255), (0xD8, 0xB8, 0x78, 255), (0xF0, 0xC7, 0x6E, 255)
            elif dim:
                bg, border, fg = (0x15, 0x13, 0x11, 255), (0x2E, 0x27, 0x1C, 255), (0x9D, 0x8E, 0x75, 255)
            else:
                bg, border, fg = (0x12, 0x0F, 0x0B, 255), (0x2E, 0x27, 0x1C, 255), (0xC4, 0xB4, 0x98, 255)
            d.rounded_rectangle([sx, y0, sx + seg_w, y0 + seg_h], radius=4,
                                fill=bg, outline=border, width=1)
            d.text((sx + seg_w / 2, y0 + seg_h / 2), lab,
                   font=get_font(FONT_BOLD, typo["card_label_px"]), fill=fg, anchor="mm")

    def _draw_grid(self, d: ImageDraw.ImageDraw, reg: dict, value,
                   cr, dim: bool, typo: dict, seg_labels: list[str]) -> None:
        labels = seg_labels or reg["choices"]
        active = int(round(float(value)))
        x, y, w, h = cr
        gap = 4.0
        n = len(labels)
        cell_h = 26.0
        row_y = [y, y + cell_h + gap]
        for i, lab in enumerate(labels):
            if n == 3 and i == 2:
                sx, cw = x, w
                sy = row_y[1]
            else:
                col = i % 2 if n > 3 else i
                row = i // 2 if n > 3 else 0
                cw = (w - gap) / 2
                sx = x + col * (cw + gap)
                sy = row_y[row]
            is_active = i == active
            if is_active and not dim:
                bg, border, fg = (0x2B, 0x1F, 0x13, 255), (0xD8, 0xB8, 0x78, 255), (0xF0, 0xC7, 0x6E, 255)
            elif dim:
                bg, border, fg = (0x15, 0x13, 0x11, 255), (0x2E, 0x27, 0x1C, 255), (0x9D, 0x8E, 0x75, 255)
            else:
                bg, border, fg = (0x12, 0x0F, 0x0B, 255), (0x2E, 0x27, 0x1C, 255), (0xC4, 0xB4, 0x98, 255)
            d.rounded_rectangle([sx, sy, sx + cw, sy + cell_h], radius=4,
                                fill=bg, outline=border, width=1)
            d.text((sx + cw / 2, sy + cell_h / 2), lab,
                   font=get_font(FONT_BOLD, typo["card_label_px"]), fill=fg, anchor="mm")

    def _draw_info(self, canvas: Image.Image, c: dict, typo: dict, dim_active: bool) -> None:
        d = ImageDraw.Draw(canvas)
        x, y, w, h = c["bounds"]
        d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=6,
                            fill=(0x16, 0x13, 0x0F, 255), outline=(0x4E, 0x40, 0x29, 255), width=1)
        d.rectangle([x + 6, y + 12, x + 8, y + 30], fill=(0x8A, 0x6D, 0x3B, 255))
        d.text((x + 14, y + 12), c["title"], font=get_font(FONT_BOLD, typo["info_title_px"]),
               fill=(0xD8, 0xB8, 0x78, 255), anchor="la")
        yy = y + 42.0
        for i, line in enumerate(c.get("lines", [])):
            for seg in wrap_lines(line, FONT_REG, typo["info_body_px"], w - 28.0):
                col = (0xF0, 0xC7, 0x6E, 255) if i == 1 else (0xC8, 0xBC, 0xAA, 255)
                if i == 2:
                    col = (0x9D, 0x8E, 0x75, 255)
                fs = typo["card_hint_px"] if i == 2 else typo["info_body_px"]
                d.text((x + 14, yy), seg, font=get_font(FONT_REG, fs), fill=col, anchor="la")
                yy += fs + 4.0
            yy += 4.0

    def _draw_brain_monitor(self, canvas: Image.Image, c: dict, typo: dict,
                            dim_active: bool) -> None:
        d = ImageDraw.Draw(canvas)
        x, y, w, h = c["bounds"]
        d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=6,
                            fill=(0x16, 0x13, 0x0F, 255), outline=(0x4E, 0x40, 0x29, 255), width=1)
        d.rectangle([x + 6, y + 12, x + 8, y + 30],
                    fill=(0x6B, 0x62, 0x53, 255) if dim_active else (0x8A, 0x6D, 0x3B, 255))
        d.text((x + 14, y + 12), c["title"], font=get_font(FONT_BOLD, typo["info_title_px"]),
               fill=(0x9D, 0x8E, 0x75, 255) if dim_active else (0xD8, 0xB8, 0x78, 255), anchor="la")
        if dim_active:
            d.text((x + w / 2, y + h / 2), c.get("dim_label", "BYPASSED (RAW)"),
                   font=get_font(FONT_BOLD, typo["info_title_px"]),
                   fill=(0x9D, 0x8E, 0x75, 255), anchor="mm")
            return
        d.text((x + 14, y + 36), f"f0 {c['mock_f0_hz']:.2f} Hz  ·  RIFF",
               font=get_font(FONT_BOLD, typo["info_body_px"]),
               fill=(0xF0, 0xC7, 0x6E, 255), anchor="la")
        weights = c.get("mock_weights", [0.25, 0.25, 0.25, 0.25])
        bars = c.get("bars", ["SUB", "RIFF", "CHORD", "LEAD"])
        row_y = y + 60.0
        for name, wt in zip(bars, weights):
            d.text((x + 14, row_y + 7), name, font=get_font(FONT_BOLD, typo["card_hint_px"]),
                   fill=(0xC8, 0xBC, 0xAA, 255), anchor="lm")
            bx0, bx1 = x + 60.0, x + w - 14.0
            d.rounded_rectangle([bx0, row_y + 2, bx1, row_y + 11], radius=2,
                                fill=(0x2E, 0x27, 0x1C, 255))
            fw = int((bx1 - bx0) * max(0.02, min(1.0, wt * 1.4)))
            col = (0xF0, 0xC7, 0x6E, 255) if wt == max(weights) else (0xD8, 0xB8, 0x78, 255)
            d.rounded_rectangle([bx0, row_y + 2, bx0 + max(4, fw), row_y + 11], radius=2, fill=col)
            row_y += 19.0
        d.text((x + 14, y + h - 22), "lock-free atomic telemetry",
               font=get_font(FONT_REG, typo["card_hint_px"]),
               fill=(0x9D, 0x8E, 0x75, 255), anchor="la")

    def _draw_cc_map(self, canvas: Image.Image, c: dict, typo: dict) -> None:
        d = ImageDraw.Draw(canvas)
        x, y, w, h = c["bounds"]
        d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=6,
                            fill=(0x16, 0x13, 0x0F, 255), outline=(0x4E, 0x40, 0x29, 255), width=1)
        d.text((x + 14, y + 12), c["title"], font=get_font(FONT_BOLD, typo["info_title_px"]),
               fill=(0xD8, 0xB8, 0x78, 255), anchor="la")
        # Clear / Clear All buttons
        buttons = c.get("buttons", ["Clear", "Clear All"])
        bw, bh = 62.0, 22.0
        bx = x + w - 12.0 - (bw * 2 + 6.0)
        for i, lab in enumerate(buttons):
            rx = bx + i * (bw + 6.0)
            d.rounded_rectangle([rx, y + 8, rx + bw, y + 8 + bh], radius=3,
                                fill=(0x1E, 0x1B, 0x17, 255), outline=(0x4E, 0x40, 0x29, 255), width=1)
            d.text((rx + bw / 2, y + 8 + bh / 2), lab,
                   font=get_font(FONT_BOLD, 10.5), fill=(0xE8, 0xDC, 0xC8, 255), anchor="mm")
        bindings = c.get("mock_bindings", [])
        col_w = (w - 28.0 - 10.0) / 2.0
        start_y = y + 42.0
        row_h = 26.0
        for i, (pid, cc) in enumerate(bindings):
            col = i // 3
            row = i % 3
            rx = x + 14.0 + col * (col_w + 10.0)
            ry = start_y + row * row_h
            d.rounded_rectangle([rx, ry, rx + col_w, ry + 20], radius=3,
                                fill=(0x14, 0x11, 0x0D, 255), outline=(0x2E, 0x27, 0x1C, 255), width=1)
            d.text((rx + 5, ry + 10), pid, font=get_font(FONT_REG, 10.0),
                   fill=(0xC8, 0xBC, 0xAA, 255), anchor="lm")
            d.text((rx + col_w - 5, ry + 10), f"CC {cc}",
                   font=get_font(FONT_BOLD, 10.0), fill=(0xF0, 0xC7, 0x6E, 255), anchor="rm")
        d.text((x + 14, y + h - 22), c.get("hint", "Right-click any control to Learn CC"),
               font=get_font(FONT_REG, typo["card_hint_px"]),
               fill=(0x9D, 0x8E, 0x75, 255), anchor="la")

    def _draw_codex(self, canvas: Image.Image, tab: dict, tab_index: int,
                    fuzz_mode: int, typo: dict) -> None:
        drawer = ADV["drawer"]
        img_r = [int(round(v)) for v in drawer["codex_image"]]
        frame_r = [int(round(v)) for v in drawer["codex_frame"]]
        cap_r = drawer["codex_caption"]
        asset = tab["codex"]["asset"]
        cap_title = tab["caption_title"]
        cap_lines = tab["caption_lines"]
        if tab_index == 2 and tab["codex"].get("modes"):
            mode_name = ("BOIL", "SUB", "FOLD")[fuzz_mode]
            m = tab["codex"]["modes"][mode_name]
            asset, cap_title, cap_lines = m["asset"], m["caption_title"], m["caption_lines"]
        im = Image.open(ASSETS / asset).convert("RGB").resize((248, 248), Image.LANCZOS)
        canvas.paste(im, (img_r[0], img_r[1]))
        d = ImageDraw.Draw(canvas)
        d.rectangle([frame_r[0], frame_r[1], frame_r[0] + frame_r[2] - 1,
                     frame_r[1] + frame_r[3] - 1],
                    outline=hex_rgb(drawer["codex_frame_colour"]) + (255,), width=1)
        cx = cap_r[0] + cap_r[2] / 2
        d.text((cx, cap_r[1] + 10), cap_title, font=get_font(FONT_DISP, typo["caption_title_px"]),
               fill=(0xD8, 0xB8, 0x78, 255), anchor="ma")
        yy = cap_r[1] + 32.0
        body_font = get_font(FONT_REG, typo["caption_body_px"])
        for line in cap_lines:
            for seg in wrap_lines(line, FONT_REG, typo["caption_body_px"], cap_r[2] - 12.0):
                d.text((cx, yy), seg, font=body_font, fill=(0xC8, 0xBC, 0xAA, 255), anchor="ma")
                yy += 15.5

    # ------------------------------------------------------------- about --
    def _draw_about(self, canvas: Image.Image) -> None:
        about = ADV["about"]
        alpha = int(round(about["backdrop_alpha"] * 255))
        overlay = Image.new("RGBA", (960, 720), hex_rgb(about["backdrop_colour"]) + (alpha,))
        canvas.alpha_composite(overlay)
        d = ImageDraw.Draw(canvas)
        x, y, w, h = about["card_bounds"]
        d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=8,
                            fill=hex_rgb(about["bg_colour"]) + (255,),
                            outline=hex_rgb(about["frame_outer"]["colour"]) + (255,), width=2)
        fo = about["frame_inner"]["inset"]
        d.rounded_rectangle([x + fo, y + fo, x + w - 1 - fo, y + h - 1 - fo], radius=5,
                            outline=(0x4E, 0x40, 0x29, 255), width=1)
        bx, by, bw, bh = [int(round(v)) for v in about["banner"]["bounds"]]
        banner = Image.open(ASSETS / about["banner"]["asset"]).convert("RGB").resize(
            (bw, bh), Image.LANCZOS)
        canvas.paste(banner, (bx, by))
        d.rectangle([bx, by, bx + bw - 1, by + bh - 1],
                    outline=hex_rgb(about["frame_outer"]["colour"]) + (255,), width=1)
        elems = about["elements"]
        for key, e in elems.items():
            r = e["bounds"]
            if key == "divider":
                d.line([r[0], r[1], r[0] + r[2], r[1]],
                       fill=hex_rgb(e["colour"]) + (255,), width=1)
                continue
            if key == "close":
                d.rounded_rectangle([r[0], r[1], r[0] + r[2], r[1] + r[3]], radius=3,
                                    fill=(0x1E, 0x1B, 0x17, 255),
                                    outline=(0x4E, 0x40, 0x29, 255), width=1)
            font_path = FONT_DISP if e["font"] == "EBGaramond12-Bold" else (
                FONT_BOLD if e["font"] == "UISans-Bold" else FONT_REG)
            font = get_font(font_path, float(e["size"]))
            d.text((r[0] + r[2] / 2, r[1] + r[3] / 2), e["text"], font=font,
                   fill=hex_rgb(e["colour"]) + (255,), anchor="mm")


def check_mockups() -> tuple[bool, dict, list[Path]]:
    renderer = MockupRenderer()
    tiles = [
        ("tab1", renderer.render_screen(0, 0), "Tab I - DI SCULPT & GATE (CORE_TIGHT spotlight)"),
        ("tab2", renderer.render_screen(1, 0), "Tab II - CLANK CIRCUIT (TIGHT/CLANK/PUSH; Manual HPF dimmed)"),
        ("tab3_boil", renderer.render_screen(2, 0), "Tab III - BOIL & FUZZ / BOIL (context dimming, boil codex)"),
        ("tab3_fold", renderer.render_screen(2, 2), "Tab III - BOIL & FUZZ / FOLD (dynamic codex + dimming)"),
        ("tab4", renderer.render_screen(3, 0), "Tab IV - REGISTER BRAIN (live SUB/RIFF/CHORD/LEAD monitor)"),
        ("tab5", renderer.render_screen(4, 0), "Tab V - AMP INTERFACE & MIDI (CC Learn map)"),
        ("about", renderer.render_screen(0, 0, about=True), "AboutOverlay - banner, version, author, license"),
    ]
    for name, img, _ in tiles:
        img.save(DATA / f"mockup_{name}.png")

    sheet1_path = make_collage(
        PLOTS / "mockup_5a_tabs_1_to_3.png",
        "TENEBRAE 5A - Advanced drawer mockups: Tabs I-III (960x720, spotlight + context dimming + Codex)",
        [tiles[0], tiles[1], tiles[2], tiles[3]],
    )
    mini = make_codex_grid()
    sheet2_path = make_collage(
        PLOTS / "mockup_5a_tabs_4_5_and_about.png",
        "TENEBRAE 5A - Advanced drawer mockups: Tabs IV-V, AboutOverlay and 7 calibrated codex plates",
        [tiles[4], tiles[5], tiles[6], ("codex_grid", mini, "7 calibrated Caravaggio plates (384x384 RGB)")],
    )

    rows = {}
    ok = True
    for p in (sheet1_path, sheet2_path):
        with Image.open(p) as im:
            arr = np.asarray(im.convert("RGB"), dtype=np.float64)
            uniq = len(np.unique(arr.reshape(-1, 3).astype(np.uint8), axis=0))
            r = {"size": list(im.size), "bytes": p.stat().st_size,
                 "pixel_std": round(float(arr.std()), 3), "unique_colours": uniq,
                 "pass": bool(float(arr.std()) > 10.0 and uniq > 5000)}
        ok = ok and r["pass"]
        rows[p.name] = r
    # Distinct screens: compare tile means.
    diffs = []
    for i in range(len(tiles) - 1):
        a = np.asarray(tiles[i][1], dtype=np.float64)
        b = np.asarray(tiles[i + 1][1], dtype=np.float64)
        diffs.append(round(float(np.abs(a - b).mean()), 3))
    ok = ok and min(diffs) > 0.2
    return ok, {"collages": rows, "tile_mean_diffs": diffs,
                "tiles": [t[0] for t in tiles]}, [sheet1_path, sheet2_path]


def make_collage(path: Path, title: str, panels: list) -> Path:
    W, H = 960, 720
    pad, gutter, label_h = 20, 16, 28
    sheet_w = 2 * W + 2 * pad + gutter
    sheet_h = 34 + 2 * (H + label_h) + 2 * pad + gutter
    sheet = Image.new("RGB", (sheet_w, sheet_h), (17, 15, 13))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 10), title, font=get_font(FONT_BOLD, 16.0), fill=(232, 220, 200))
    for i, (name, img, label) in enumerate(panels):
        col, row = i % 2, i // 2
        x = pad + col * (W + gutter)
        y = 34 + row * (H + label_h + pad)
        sheet.paste(img.convert("RGB"), (x, y))
        d.rectangle([x, y, x + W - 1, y + H - 1], outline=(74, 61, 43))
        d.text((x + 6, y + H + 4), label, font=get_font(FONT_REG, 12.5),
               fill=(196, 182, 155))
    sheet.save(path, optimize=True)
    return path


def make_codex_grid() -> Image.Image:
    panel = Image.new("RGB", (960, 720), (20, 17, 13))
    d = ImageDraw.Draw(panel)
    d.text((22, 16), "7 calibrated Caravaggio codex plates - 384x384 RGB JPEG, dark edge ring",
           font=get_font(FONT_BOLD, 14.0), fill=(232, 220, 200))
    labels = [n.replace("codex_", "").replace(".jpg", "") for n in CODEX_NAMES]
    tile, gap = 220, 16
    for i, (name, lab) in enumerate(zip(CODEX_NAMES, labels)):
        col, row = i % 4, i // 4
        x = 20 + col * (tile + gap)
        y = 64 + row * (tile + 44)
        im = Image.open(ASSETS / name).convert("RGB").resize((tile, tile), Image.LANCZOS)
        panel.paste(im, (x, y))
        d.rectangle([x, y, x + tile - 1, y + tile - 1], outline=(0x6E, 0x58, 0x34))
        d.text((x + tile / 2, y + tile + 12), lab, font=get_font(FONT_REG, 11.0),
               fill=(196, 182, 155), anchor="ma")
    return panel


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> None:
    gates = {}
    metrics = {}

    ok, m = check_codex()
    gates["codex_7_assets_audit"] = ok
    metrics["codex_7_assets_audit"] = m

    ok, m = check_about_banner()
    gates["about_banner_audit"] = ok
    metrics["about_banner_audit"] = m

    ok, m = check_budget()
    gates["assets_budget_5a"] = ok
    metrics["assets_budget_5a"] = m

    ok, m = check_registry_parity()
    gates["registry_36_parity"] = ok
    metrics["registry_36_parity"] = m

    ok, m = check_geometry_air()
    gates["drawer_geometry_and_air"] = ok
    metrics["drawer_geometry_and_air"] = m

    ok, m = check_contract()
    gates["advanced_contract_completeness"] = ok
    metrics["advanced_contract_completeness"] = m

    ok, m, _ = check_mockups()
    gates["mockup_collages_numeric"] = ok
    metrics["mockup_collages_numeric"] = m

    ok, m = check_phase_a_scope()
    gates["phase_a_no_cpp_changes"] = ok
    metrics["phase_a_no_cpp_changes"] = m

    passed = sum(1 for v in gates.values() if v)
    report = {
        "schema": "tenebrae.iter5a.validation/1",
        "phase": "A",
        "gates": gates,
        "gate_count": len(gates),
        "gates_passed": passed,
        "pass": passed == len(gates),
        "metrics": metrics,
    }
    out = PLOTS / "validation_iter_5a.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for name, value in gates.items():
        print(f"[{'PASS' if value else 'FAIL'}] {name}")
        if not value:
            m = metrics[name]
            for key in ("failures", "missing", "duplicates", "extra",
                        "changed_cpp_or_cmake"):
                if m.get(key):
                    print("   ", key, ":", m[key][:5] if isinstance(m[key], list) else m[key])
    print(f"gates {passed}/{len(gates)}, assets "
          f"{metrics['assets_budget_5a']['total_mib']} MiB")
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
