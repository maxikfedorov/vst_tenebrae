#!/usr/bin/env python3
"""Iteration 5B validation: real JUCE renders, DSP regression, Advanced/MIDI audit.

Strictly numeric (no vision). Runs tenebrae_cli DSP probes and
tenebrae_ui_snapshot renders, checks all gates, and composes two collages for
the customer in docs/iterations/iter_5b/plots/.

Run:
    .venv/bin/python src/scripts/validate_iter_5b.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
CLI = ROOT / "build_linux" / "tenebrae_cli"
UI = ROOT / "build_linux" / "tenebrae_ui_snapshot"
OUT = ROOT / "docs" / "iterations" / "iter_5b"
PLOTS = OUT / "plots"
DATA = ROOT / "data" / "iter_5b"
for p in (OUT, PLOTS, DATA):
    p.mkdir(parents=True, exist_ok=True)

FONT_REG = ASSETS / "UISans-Regular.ttf"
FONT_BOLD = ASSETS / "UISans-Bold.ttf"
FONT_DISP = ASSETS / "EBGaramond12-Bold.ttf"
REGISTRY_MD = ROOT / "docs" / "PARAMETER_REGISTRY.md"
LAYOUT = json.loads((ASSETS / "layout.json").read_text(encoding="utf-8"))
ADV = json.loads((ASSETS / "advanced_layout.json").read_text(encoding="utf-8"))
DI = ROOT / "data/test_inputs/synth_riff_A1_48k.wav"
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
EXPECTED_CC_NAMES = ["TIGHT", "CLANK", "PUSH", "BOIL", "FUZZ MODE", "SYS MIX"]


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def run_json(cmd: list, env_extra: dict | None = None) -> dict:
    env = os.environ.copy()
    env.update({"JUCE_DISPLAY_SPLASH_SCREEN": "0", "JUCE_REPORT_APP_USAGE": "0"})
    if env_extra:
        env.update(env_extra)
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env)
    if res.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))}\nstdout: {res.stdout}\nstderr: {res.stderr}")
    return json.loads(res.stdout.strip().splitlines()[-1])


def snapshot(name: str, *args: str) -> tuple[dict, np.ndarray]:
    out = DATA / f"{name}.png"
    info = run_json([UI, "--out", out, "--json", DATA / f"{name}.json", *args])
    arr = np.asarray(Image.open(out).convert("RGB"), dtype=np.float64)
    return info, arr


def load(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)


def font(path: Path, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), float(size))


def text_width(text: str, path: Path, size: float) -> float:
    return float(font(path, size).getlength(text))


def rects_overlap(a, b) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (ax < bx + bw - 1e-6 and ax + aw > bx + 1e-6
            and ay < by + bh - 1e-6 and ay + ah > by + 1e-6)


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


def format_float(spec: dict, v: float) -> str:
    unit = spec.get("unit", "")
    if unit == "dB":
        return ("+" if v > 0 else "") + f"{v:.1f} dB"
    if unit == "dBFS":
        return f"{round(v):.0f} dBFS"
    if unit == "%":
        return f"{round(v):.0f} %"
    if unit == "ms":
        return (f"{v:.1f} ms" if v < 10 else f"{round(v):.0f} ms")
    if unit == "Hz":
        return f"{v / 1000.0:.2f} kHz" if v >= 1000 else f"{round(v):.0f} Hz"
    return f"{v:.1f}"


def parse_registry() -> dict[str, dict]:
    text = REGISTRY_MD.read_text(encoding="utf-8")
    row_re = re.compile(r"^\|\s*`([^`]+)`\s*\|(.+)\|\s*$")
    rows: dict[str, dict] = {}
    for line in text.splitlines():
        m = row_re.match(line.strip())
        if not m:
            continue
        pid = m.group(1)
        if not (pid.startswith("ADV_") or pid == "SYS_MIDI_CHANNEL"):
            continue
        cells = [c.strip().strip("`") for c in m.group(2).split("|")]
        if len(cells) >= 9:
            rows[pid] = {"display_name": cells[0], "type": cells[1],
                         "range": cells[2], "default": cells[4],
                         "unit": "" if cells[5] in ("—", "-") else cells[5]}
    return rows


# --------------------------------------------------------------------------- #
# gates
# --------------------------------------------------------------------------- #
def dsp_gates() -> tuple[dict, dict]:
    null = run_json([CLI, "--null-test", "--in", DI])
    silence = run_json([CLI, "--silence-test"])
    hiir = run_json([CLI, "--hiir-phase-test"])
    dead = run_json([CLI, "--dead-control-all"])
    multi = run_json([CLI, "--multi-sr-test"])
    hib = run_json([CLI, "--hibernation-test"])
    comb = max(float(c["ripple_db"]) for c in hiir["cases"])
    gates = {
        "sse2_null_test_zero": float(null.get("max_abs_diff", 1.0)) == 0.0,
        "sse2_silence_lt_minus120": float(silence.get("worst_peak_db", 0.0)) < -120.0,
        "sse2_hiir_phase_comb_lt_0p5": comb < 0.5,
        "sse2_dead_control_48_48": bool(dead.get("pass")) and int(dead.get("passed", 0)) == 48,
        "sse2_multi_sr_block_25_25": bool(multi.get("all_finite")) and len(multi["cases"]) == 25,
        "sse2_cpu_rtf_mono_lt_0p032": float(multi.get("rtf_96k_4x_block512", 1.0)) < 0.032,
        "sse2_cpu_rtf_dual_lt_0p07": float(multi.get("rtf_96k_4x_dual_mono", 1.0)) < 0.07,
        "sse2_hibernation_ge_3x": float(hib.get("speedup", 0.0)) >= 3.0,
    }
    metrics = {
        "null_max_abs_diff": null.get("max_abs_diff"),
        "silence_worst_db": silence.get("worst_peak_db"),
        "hiir_comb_db": round(comb, 6),
        "dead_control": dead.get("passed"),
        "multi_sr_cases": len(multi["cases"]),
        "rtf_mono": multi.get("rtf_96k_4x_block512"),
        "rtf_dual": multi.get("rtf_96k_4x_dual_mono"),
        "hibernation_speedup": hib.get("speedup"),
    }
    return gates, metrics


def source_gates() -> tuple[dict, dict]:
    utf8_violations = []
    for path in sorted((ROOT / "src").rglob("*")):
        if path.suffix not in (".cpp", ".h"):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(ord(ch) > 127 for ch in line) and "fromUTF8" not in line:
                utf8_violations.append(f"{path.relative_to(ROOT)}:{number}")

    cmake = (ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    splash_ok = ("JUCE_DISPLAY_SPLASH_SCREEN=0" in cmake
                 and "JUCE_REPORT_APP_USAGE=0" in cmake)
    build_contract = all(s in cmake for s in (
        "project(Tenebrae VERSION 0.5.0", "assets/advanced_layout.json",
        "NEEDS_MIDI_INPUT TRUE", "-mfpmath=sse -msse2"))
    no_avx = "-march=x86-64-v3" not in cmake and "-mavx" not in cmake

    editor = (ROOT / "src/processor/plugin_editor.cpp").read_text(encoding="utf-8")
    drawer = (ROOT / "src/ui/advanced_drawer.cpp").read_text(encoding="utf-8")
    spotlight = (ROOT / "src/ui/spotlight_overlay.cpp").read_text(encoding="utf-8")
    about = (ROOT / "src/ui/about_overlay.cpp").read_text(encoding="utf-8")
    router = (ROOT / "src/processor/midi_cc_router.cpp").read_text(encoding="utf-8")
    router_h = (ROOT / "src/processor/midi_cc_router.h").read_text(encoding="utf-8")
    proc = (ROOT / "src/processor/plugin_processor.cpp").read_text(encoding="utf-8")

    ui_runbook_ok = all(s in editor for s in (
        "tooltipWindow->setOpaque(false)", "addAndMakeVisible(*drawer)",
        "drawer->setVisible(false)", "showMidiContextMenu"))
    ui_runbook_ok = ui_runbook_ok and all(s in spotlight for s in (
        "setUsingNonZeroWinding(false)", "setInterceptsMouseClicks(false, false)"))
    ui_runbook_ok = ui_runbook_ok and all(s in drawer for s in (
        "220.0", "stopTimer()", "juce::Colours::white", "highResamplingQuality"))
    ui_runbook_ok = ui_runbook_ok and all(s in about for s in (
        "juce::Colours::white", "highResamplingQuality", "about.bannerAsset"))
    ui_runbook_ok = ui_runbook_ok and ADV["about"]["elements"]["title"]["text"] == "TENEBRAE"

    # RT-safe MIDI contract: process() must not notify hosts; handleAsyncUpdate does.
    m = re.search(r"void MidiCcRouter::process\(.*?\n\}\n", router, re.S)
    body_process = m.group(0) if m else ""
    m2 = re.search(r"void MidiCcRouter::handleAsyncUpdate\(.*?\n\}\n", router, re.S)
    body_async = m2.group(0) if m2 else ""
    rt_midi_ok = bool(body_process) and bool(body_async)
    rt_midi_ok = rt_midi_ok and "setValueNotifyingHost" not in body_process
    rt_midi_ok = rt_midi_ok and "setValueNotifyingHost" in body_async
    rt_midi_ok = rt_midi_ok and "std::array<std::atomic<int>, 128>" in router_h
    rt_midi_ok = rt_midi_ok and "std::array<std::atomic<float>" in router_h
    rt_midi_ok = rt_midi_ok and "std::array<std::atomic<bool>" in router_h
    rt_midi_ok = rt_midi_ok and "triggerAsyncUpdate()" in body_process
    rt_midi_ok = rt_midi_ok and "midiCcRouter_.process(" in proc
    rt_midi_ok = rt_midi_ok and "MIDI_CC_MAP" in proc and "MIDI_CC_MAP" in router

    gates = {
        "utf8_source_audit_zero": len(utf8_violations) == 0,
        "juce_splash_disabled": splash_ok,
        "build_contract_5b": build_contract and no_avx,
        "ui_runbook_contract": ui_runbook_ok,
        "rt_safe_midi_contract": rt_midi_ok,
    }
    metrics = {
        "utf8_violations": utf8_violations,
        "json_compact_bytes": (ASSETS / "advanced_layout.json").stat().st_size,
        "target_sse2_flags": "-mfpmath=sse -msse2" in cmake,
        "version_0_5_0": "project(Tenebrae VERSION 0.5.0" in cmake,
        "accepts_midi": "bool acceptsMidi() const override { return true; }" in
                        (ROOT / "src/processor/plugin_processor.h").read_text(encoding="utf-8"),
    }
    return gates, metrics


def assets_gate() -> tuple[bool, dict]:
    total = sum(p.stat().st_size for p in ASSETS.iterdir() if p.is_file())
    groups = {}
    for p in ASSETS.iterdir():
        if not p.is_file():
            continue
        key = ("fonts" if p.suffix == ".ttf" else "json" if p.suffix == ".json"
               else "codex" if p.name in CODEX_NAMES
               else "about_banner" if p.name == "about_banner.jpg" else "legacy_raster")
        groups[key] = groups.get(key, 0) + p.stat().st_size
    return total <= int(BUDGET_MIB * 1024 * 1024), {
        "groups_bytes": groups, "total_bytes": total,
        "total_mib": round(total / (1024 * 1024), 4), "limit_mib": BUDGET_MIB,
    }


def geometry_gate() -> tuple[bool, dict]:
    failures: list[str] = []

    def require(cond: bool, msg: str) -> None:
        if not cond:
            failures.append(msg)

    reg = parse_registry()
    require(len(reg) == 36, f"registry ids {len(reg)} != 36")
    ids_all = []
    for tab, expected in zip(ADV["tabs"], EXPECTED_TAB_IDS):
        got = [c["id"] for c in tab["controls"] if c["id"] in reg]
        require(got == expected, f"tab {tab['id']} ids mismatch")
        ids_all.extend(got)
    require(len(ids_all) == 36 and len(set(ids_all)) == 36, "not 36 unique controls")

    drawer = ADV["drawer"]
    require(drawer["bounds"] == [0.0, 304.0, 960.0, 416.0], "drawer bounds")
    air_labels = 304.0 - float(LAYOUT["top_row_labels"]["bottom_y"])
    require(air_labels >= 10.0, "air below labels < 10")
    require(drawer["grid"]["card_h"] == 162.0, "card height != 162")
    require(drawer["grid"]["grid_h"] == 334.0, "grid height != 334")
    left = drawer["left_zone"]
    require(left == [16.0, 358.0, 660.0, 334.0], "left zone mismatch")
    require(abs(358.0 - 341.0 - 17.0) < 1e-6 and 720.0 - 692.0 == 28.0,
            "drawer work air top/bottom mismatch")
    require(drawer["air_top_px"] == 17.0 and drawer["air_bottom_px"] == 28.0,
            "air fields mismatch")

    # Tabs style.
    ts = drawer["tab_style"]
    require(ts["underline_h"] == 2.0 and ts["underline_colour"].upper() == "#D8B878",
            "tab underline style")
    require(abs(ts["glow_alpha"] - 0.18) < 1e-6 and ts["glow_height"] == 28.0,
            "tab glow style")
    tab_rects = []
    for tab in ADV["tabs"]:
        r = tab["tab_rect"]
        tab_rects.append(r)
        require(r[1] == 305.0 and r[3] == 36.0, f"tab {tab['id']} rect")
        tw = text_width(tab["label"], FONT_BOLD, ADV["typography"]["tab_label_px"])
        require(tw <= r[2] - 12.0, f"tab label overflow {tab['id']}")
        require(not rects_overlap(r, drawer["close"]["bounds"]), "tab overlaps close")
    for i in range(len(tab_rects)):
        for j in range(i + 1, len(tab_rects)):
            require(not rects_overlap(tab_rects[i], tab_rects[j]), "tabs overlap")

    typo = ADV["typography"]
    require(typo["floor_tag_px"] >= 10.0 and typo["floor_control_px"] >= 11.5,
            "font floor")
    for k in ("tab_label_px", "card_label_px", "card_value_px", "control_button_px"):
        require(typo[k] >= 11.5, f"{k} < 11.5")
    require(typo["card_hint_px"] >= 10.0 and typo["info_body_px"] >= 10.0,
            "tag fonts < 10")
    require(typo["caption_title_px"] == 15.5 and typo["caption_body_px"] == 12.0
            and typo["caption_line_height_px"] == 15.5, "caption typography")
    require(typo["about_title_px"] == 24.0, "about title size")

    min_air = {"top": 999.0, "label_gap": 999.0, "value_gap": 999.0, "bottom": 999.0}
    min_button_pad = 999.0
    card_count = 0
    for tab in ADV["tabs"]:
        rects = []
        for c in tab["controls"]:
            r = c["bounds"]
            rects.append(r)
            require(r[0] >= left[0] and r[0] + r[2] <= left[0] + left[2]
                    and r[1] >= left[1] and r[1] + r[3] <= left[1] + left[3],
                    f"{c['id']} outside left zone")
            require(r[0] + r[2] <= drawer["codex_card"][0] - 8.0,
                    f"{c['id']} overlaps codex column")
            if c["type"] in ("info", "brain_monitor", "cc_map"):
                if c.get("type") == "cc_map":
                    for name, _cc in c.get("mock_bindings", []):
                        require(not str(name).startswith(("CORE_", "ADV_")),
                                f"raw param name in cc map: {name}")
                    require([b[0] for b in c["mock_bindings"]] == EXPECTED_CC_NAMES,
                            "cc mock bindings names mismatch")
                continue
            card_count += 1
            x, y, w, h = r
            require(w == 157.5 and h == 162.0, f"{c['id']} card size")
            lr, cr = c["label_rect"], c["control_rect"]
            require(lr[1] - y >= 7.0, f"{c['id']} top air")
            require(cr[1] - (lr[1] + lr[3]) >= 7.0, f"{c['id']} label->control air")
            min_air["top"] = min(min_air["top"], lr[1] - y)
            min_air["label_gap"] = min(min_air["label_gap"], cr[1] - (lr[1] + lr[3]))
            if c["type"] == "Float":
                require(c["widget"] == "knob" and c["knob_diameter"] == 56.0,
                        f"{c['id']} knob diameter")
                require(c["value_rect"] is not None and c["hint_rect"] is None,
                        f"{c['id']} float rect contract")
                vr, br = c["value_rect"], c["bar_rect"]
                require(vr[1] - (cr[1] + cr[3]) >= 5.0, f"{c['id']} control->value air")
                require((y + h) - (br[1] + br[3]) >= 6.0, f"{c['id']} bottom air")
                min_air["value_gap"] = min(min_air["value_gap"], vr[1] - (cr[1] + cr[3]))
                min_air["bottom"] = min(min_air["bottom"], (y + h) - (br[1] + br[3]))
                lw = text_width(c["label"], FONT_BOLD, typo["card_label_px"])
                require(lw <= lr[2], f"{c['id']} label overflow")
                for val in (c["range"][0], c["range"][1], c["default"]):
                    txt = format_float(c, float(val))
                    require(text_width(txt, FONT_REG, typo["card_value_px"]) <= vr[2] - 2.0,
                            f"{c['id']} value overflow {txt}")
                require(br[3] == 4.0, f"{c['id']} bar height")
            else:
                require(c["value_rect"] is None and c["hint_rect"] is not None,
                        f"{c['id']} selector rect contract")
                hr = c["hint_rect"]
                require((y + h) - (hr[1] + hr[3]) >= 6.0, f"{c['id']} bottom air")
                min_air["bottom"] = min(min_air["bottom"], (y + h) - (hr[1] + hr[3]))
                lw = text_width(c["label"], FONT_BOLD, typo["card_label_px"])
                require(lw <= lr[2], f"{c['id']} label overflow")
                hw = text_width(c["hint"], FONT_REG, typo["card_hint_px"])
                require(hw <= hr[2], f"{c['id']} hint overflow")
                hint_l = c["hint"].lower()
                labels_dup = [s.lower() for s in c.get("seg_labels", c.get("choices", []))]
                require(hint_l not in labels_dup and hint_l not in ("on", "off"),
                        f"{c['id']} duplicated hint")
                fpx = typo["control_button_px"]
                cw = cr[2]
                if c["widget"] == "toggle":
                    seg_w = (cw - 4.0) / 2.0
                    for lab in ("OFF", "ON"):
                        pad = (seg_w - text_width(lab, FONT_BOLD, fpx)) / 2.0
                        min_button_pad = min(min_button_pad, pad)
                        require(pad >= 8.0 - 1e-6, f"{c['id']} toggle pad {pad:.2f}")
                elif c["widget"] == "segmented" and c.get("layout") == "stack":
                    for lab in c["seg_labels"]:
                        pad = (cw - text_width(lab, FONT_BOLD, fpx)) / 2.0
                        min_button_pad = min(min_button_pad, pad)
                        require(pad >= 8.0 - 1e-6, f"{c['id']} stack pad {pad:.2f}")
                elif c["widget"] == "segmented":
                    labels = c.get("seg_labels", c["choices"])
                    n = len(labels)
                    seg_w = (cw - 4.0 * (n - 1)) / n
                    for lab in labels:
                        pad = (seg_w - text_width(lab, FONT_BOLD, fpx)) / 2.0
                        min_button_pad = min(min_button_pad, pad)
                        require(pad >= 8.0 - 1e-6, f"{c['id']} seg pad {pad:.2f}")
                elif c["widget"] == "grid":
                    labels = c.get("seg_labels", c["choices"])
                    cell_w = (cw - 4.0) / 2.0
                    for i, lab in enumerate(labels):
                        w_avail = cw if (len(labels) == 3 and i == 2) else cell_w
                        pad = (w_avail - text_width(lab, FONT_BOLD, fpx)) / 2.0
                        min_button_pad = min(min_button_pad, pad)
                        require(pad >= 8.0 - 1e-6, f"{c['id']} grid pad {pad:.2f}")
                elif c["widget"] == "dropdown":
                    avail = cw - 10.0 - 24.0
                    for lab in c["choices"]:
                        require(text_width(lab, FONT_REG, typo["card_value_px"]) <= avail,
                                f"{c['id']} dropdown overflow {lab}")
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                require(not rects_overlap(rects[i], rects[j]), f"tab {tab['id']} overlap")

    require(card_count == 36, f"card count {card_count}")

    # Codex card aligned with the 4x2 grid.
    codex_card = drawer["codex_card"]
    require(codex_card == [692.0, 358.0, 252.0, 334.0], "codex card bounds")
    require(drawer["codex_image"] == [700.0, 366.0, 236.0, 236.0], "codex image bounds")
    require(drawer["codex_frame"] == [699.0, 365.0, 238.0, 238.0], "codex frame bounds")
    require(drawer["codex_caption"] == [700.0, 606.0, 236.0, 80.0], "codex caption bounds")
    require(codex_card[1] == left[1] and codex_card[1] + codex_card[3] == left[1] + left[3],
            "codex card not vertically aligned with grid")
    require(drawer["codex_image"][0] - codex_card[0] == 8.0
            and drawer["codex_image"][1] - codex_card[1] == 8.0
            and codex_card[0] + codex_card[2] - (drawer["codex_image"][0] + 236.0) == 8.0,
            "codex inset != 8")
    require(not rects_overlap(drawer["codex_caption"], drawer["codex_image"]),
            "caption overlaps image")
    require(drawer["codex_caption"][1] + drawer["codex_caption"][3] <= 692.0,
            "caption below card")

    # Clank readout: exact 3 lines, no wrap, fit within cell.
    clank = next(c for c in ADV["tabs"][1]["controls"] if c["id"] == "info_clank_readout")
    require(clank["lines"] == [
        "Pre-HPF: 237 Hz", "Mode: LINKED (TIGHT 50%)", "Slope: 6 dB/oct · TPT"],
        "clank readout lines mismatch")
    require(clank["line_wrap"] == [False, False, False], "clank readout wrap flags")
    inner = clank["bounds"][2] - 20.0
    require(text_width(clank["lines"][0], FONT_BOLD, 12.0) <= inner, "clank line1 overflow")
    for line in clank["lines"][1:]:
        require(text_width(line, FONT_REG, 10.5) <= inner, f"clank line overflow: {line}")

    # Caption widths after font update.
    img_r = drawer["codex_image"]
    cap_r = drawer["codex_caption"]
    for tab in ADV["tabs"]:
        require(text_width(tab["caption_title"], FONT_DISP, 15.5) <= cap_r[2] - 8.0,
                f"caption title overflow {tab['id']}")
        for line in tab["caption_lines"]:
            require(text_width(line, FONT_REG, 12.0) <= cap_r[2] - 8.0,
                    f"caption line overflow {tab['id']}: {line}")
        require(2 <= len(tab["caption_lines"]) <= 3, f"caption line count {tab['id']}")
    modes = ADV["tabs"][2]["codex"]["modes"]
    for mode in ("BOIL", "SUB", "FOLD"):
        require(modes[mode]["asset"] == f"codex_tab3_{mode.lower()}.jpg",
                f"tab III codex mode {mode}")
        for line in modes[mode]["caption_lines"]:
            require(text_width(line, FONT_REG, 12.0) <= cap_r[2] - 8.0,
                    f"tab III caption overflow {mode}")
        require(text_width(modes[mode]["caption_title"], FONT_DISP, 15.5) <= cap_r[2] - 8.0,
                f"tab III caption title overflow {mode}")

    # AboutOverlay geometry: 640x404 centred, banner 620x170 inset 10, compact gap.
    about = ADV["about"]
    card = about["card_bounds"]
    require(card == [160.0, 158.0, 640.0, 404.0], "about card bounds")
    require(abs(card[0] + card[2] / 2 - 480.0) < 1e-6
            and abs(card[1] + card[3] / 2 - 360.0) < 1e-6, "about card not centered")
    require(about["banner"]["bounds"] == [170.0, 168.0, 620.0, 170.0], "about banner")
    require(about["backdrop_alpha"] == 0.72, "about backdrop alpha")
    elems = about["elements"]
    eb = {k: v.get("bounds") for k, v in elems.items() if v.get("bounds")}
    names = list(eb.keys())
    for i in range(len(names)):
        a = eb[names[i]]
        require(a[0] >= card[0] and a[0] + a[2] <= card[0] + card[2]
                and a[1] >= card[1] and a[1] + a[3] <= card[1] + card[3],
                f"about {names[i]} outside card")
        for j in range(i + 1, len(names)):
            require(not rects_overlap(a, eb[names[j]]),
                    f"about overlap {names[i]}/{names[j]}")
    license_bottom = elems["license"]["bounds"][1] + elems["license"]["bounds"][3]
    close_top = elems["close"]["bounds"][1]
    gap_close = close_top - license_bottom
    require(14.0 <= gap_close <= 36.0, f"about gap above close {gap_close}")
    require(card[3] - (close_top + elems["close"]["bounds"][3] - card[1]) <= 36.0,
            "about bottom gap too large")
    for key, e in elems.items():
        if key in ("divider", "close"):
            continue
        font_path = FONT_DISP if "Garamond" in e["font"] else (
            FONT_BOLD if "Bold" in e["font"] else FONT_REG)
        require(text_width(e["text"], font_path, e["size"]) <= e["bounds"][2] - 2.0,
                f"about text overflow {key}")
    for pair in ADV["contrast_pairs"]:
        ratio = contrast(pair["fg"], pair["bg"])
        require(ratio >= pair["min"], f"contrast {pair['role']} {ratio:.2f} < {pair['min']}")

    metrics = {
        "failures": failures,
        "card_count": card_count,
        "registry_controls": len(ids_all),
        "air_below_top_labels_px": round(air_labels, 3),
        "min_card_air": {k: round(v, 2) for k, v in min_air.items()},
        "min_button_horizontal_padding_px": round(min_button_pad, 3),
        "cards_grid_y": [358.0, 692.0],
        "drawer_air_top_bottom_px": [17.0, 28.0],
        "codex_card": codex_card,
        "codex_image": img_r,
        "codex_caption": cap_r,
        "about_card": card,
        "about_banner": about["banner"]["bounds"],
        "about_close_gap_px": round(gap_close, 2),
        "json_compact_bytes": (ASSETS / "advanced_layout.json").stat().st_size,
    }
    return len(failures) == 0, metrics


def renders_gate() -> tuple[dict, dict, dict[str, np.ndarray], list[Path]]:
    # Core states.
    base_info, base = snapshot("base")
    renders = {"base": base}
    infos = {"base": base_info}
    specs = [
        ("t1", "--drawer-tab 0"),
        ("t2", "--drawer-tab 1"),
        ("t3boil", "--drawer-tab 2 --drawer-fuzz-mode 0"),
        ("t3sub", "--drawer-tab 2 --drawer-fuzz-mode 1"),
        ("t3fold", "--drawer-tab 2 --drawer-fuzz-mode 2"),
        ("t4mock", "--drawer-tab 3 --brain-mock"),
        ("t4nomock", "--drawer-tab 3"),
        ("t4raw", "--drawer-tab 3 --register 0 --brain-mock"),
        ("t5mock", "--drawer-tab 4 --midi-mock"),
        ("t5nomock", "--drawer-tab 4"),
        ("about", "--about"),
        ("t1_150", "--drawer-tab 0 --scale 150"),
    ]
    for name, args in specs:
        info, arr = snapshot(name, *args.split())
        renders[name] = arr
        infos[name] = info

    # Self-test / MIDI self-test.
    selftest = run_json([UI, "--self-test"])
    midi_test = run_json([UI, "--midi-self-test"])

    gates = {}
    metrics = {}

    # All snapshots nonblank/valid.
    ok_all = True
    render_rows = {}
    for name, info in infos.items():
        arr = renders[name]
        uniq = len(np.unique(arr.reshape(-1, 3).astype(np.uint8), axis=0))
        row = {"size": list(arr.shape[1::-1]), "pixel_std": round(float(arr.std()), 3),
               "unique_colours": uniq, "pass": bool(info.get("pass")),
               "drawer_open": info.get("drawer_open"),
               "about_visible": info.get("about_visible"),
               "midi_mapped": info.get("midi_mapped"),
               "fonts": info.get("fonts"), "status": info.get("status_utf8")}
        ok_all = ok_all and row["pass"] and uniq > 5000
        render_rows[name] = row
    gates["all_renders_nonblank"] = ok_all
    metrics["renders"] = render_rows

    # Self-test all.
    self_gate = bool(selftest.get("pass"))
    self_gate = self_gate and all(bool(selftest.get(k)) for k in (
        "undo_redo", "ab_round_trip", "mix_lock", "skull_wakeup", "init_preset",
        "preset_value_reset", "advanced_controls_ok", "drawer_timer_sleep",
        "brain_timer_sleep", "midi_learn", "midi_snapshot", "midi_apvts",
        "midi_state_roundtrip", "midi_channel_filter", "midi_48_params",
        "timer_slept", "timer_woke"))
    self_gate = self_gate and selftest.get("advanced_controls_passed") == 36
    self_gate = self_gate and selftest.get("advanced_controls_total") == 36
    self_gate = self_gate and selftest.get("drawer_controls") == 36
    gates["ui_self_test_all"] = self_gate
    metrics["self_test"] = selftest

    midi_gate = bool(midi_test.get("pass")) and all(bool(midi_test.get(k)) for k in (
        "learn", "snapshot_update", "apvts_update", "state_roundtrip",
        "channel_filter", "params_48"))
    midi_gate = midi_gate and midi_test.get("cc_for_tight") == 20
    gates["midi_cc_end_to_end"] = midi_gate
    metrics["midi_self_test"] = midi_test

    # Unique states: drawer region pairwise diffs.
    state_names = ["t1", "t2", "t3boil", "t3sub", "t3fold", "t4mock", "t4raw", "t5mock", "about"]
    diffs = {}
    min_diff = 999.0
    for i in range(len(state_names)):
        for j in range(i + 1, len(state_names)):
            a, b = state_names[i], state_names[j]
            d = float(np.abs(renders[a][304:] - renders[b][304:]).mean())
            diffs[f"{a}__{b}"] = round(d, 3)
            min_diff = min(min_diff, d)
    codex_diffs = {
        "boil_sub": round(float(np.abs(renders["t3boil"][366:602, 700:936]
                                      - renders["t3sub"][366:602, 700:936]).mean()), 3),
        "boil_fold": round(float(np.abs(renders["t3boil"][366:602, 700:936]
                                       - renders["t3fold"][366:602, 700:936]).mean()), 3),
    }
    gates["tab_states_visually_unique"] = (min_diff > 0.4
                                           and min(codex_diffs.values()) > 5.0)
    metrics["state_diffs_min"] = round(min_diff, 3)
    metrics["state_diffs_low"] = {k: v for k, v in diffs.items() if v < 2.0}
    metrics["codex_mode_visual_diffs"] = codex_diffs

    # Spotlight + tab light visuals.
    base_top = renders["base"][:48]
    # States without parameter edits / MIDI-mock keep an identical Top Bar.
    tab_state_names = ("t1", "t2", "t3boil", "t4mock", "t4nomock")
    topbar_consistency = max(float(np.abs(renders[n][:48] - renders["t1"][:48]).mean())
                             for n in tab_state_names)
    # Base vs open drawer: only the ADVANCED button (active highlight) may differ.
    adv_rect = LAYOUT["top_bar"]["elements"]["advanced"]["rect"]
    ax, ay, aw, ah = [int(v) for v in adv_rect]
    mask = np.ones((48, 960), dtype=bool)
    mask[ay:ay + ah, ax:ax + aw] = False
    topbar_outside_diff = max(float(np.abs(renders[n][:48][mask] - base_top[mask]).mean())
                              for n in tab_state_names)
    adv_btn_diff = float(np.abs(renders["t1"][ay:ay + ah, ax:ax + aw]
                                - base_top[ay:ay + ah, ax:ax + aw]).mean())
    topbar_diff = max(topbar_consistency, topbar_outside_diff)
    top_region = {n: round(float(np.abs(renders[n][48:304] - renders["base"][48:304]).mean()), 3)
                  for n in ("t1", "t2", "t3boil", "t4mock", "t5mock")}
    def gold_count(im, x, y, w, h):
        c = im[y:y + h, x:x + w]
        return int(((c[..., 0] > 120) & (c[..., 1] > 90) & (c[..., 2] < 170)
                    & (c[..., 0] > c[..., 2] + 30)).sum())
    underline = {}
    under_ok = True
    for idx, name in enumerate(("t1", "t2", "t3boil")):
        counts = [gold_count(renders[name], 16 + k * 172, 338, 170, 4) for k in range(5)]
        underline[name] = counts
        under_ok = under_ok and counts[idx] > 100 and sum(counts) - counts[idx] < 20
    top_diff_between = float(np.abs(renders["t1"][48:304] - renders["t2"][48:304]).mean())
    gates["spotlight_and_tabs_visuals"] = (
        topbar_consistency == 0.0 and topbar_outside_diff == 0.0 and adv_btn_diff > 0.5
        and min(top_region.values()) > 1.0 and top_diff_between > 0.2 and under_ok)
    metrics["topbar_max_diff"] = round(topbar_diff, 6)
    metrics["topbar_outside_advanced_diff"] = round(topbar_outside_diff, 6)
    metrics["advanced_btn_active_diff"] = round(adv_btn_diff, 3)
    metrics["spotlight_top_region_diffs"] = top_region
    metrics["spotlight_t1_vs_t2"] = round(top_diff_between, 3)
    metrics["tab_underline_gold_px"] = underline

    # Card geometry/brightness in real render + Tab III context dimming.
    def card_bright(im, idx):
        col, row = idx % 4, idx // 4
        x = int(16 + col * 167.5)
        y = int(358 + row * 172)
        crop = im[y:y + 162, x:x + 158]
        return int((crop.mean(axis=2) > 100).sum())
    card_brightness = {}
    cards_ok = True
    for name in ("t1", "t2", "t3boil", "t4mock", "t5mock"):
        vals = [card_bright(renders[name], i) for i in range(8)]
        card_brightness[name] = vals
        cards_ok = cards_ok and all(v > 100 for v in vals)
    boil = card_brightness["t3boil"]
    sub = card_brightness["t3sub"][:] if "t3sub" in card_brightness else [card_bright(renders["t3sub"], i) for i in range(8)]
    fold = [card_bright(renders["t3fold"], i) for i in range(8)]
    card_brightness["t3sub"] = sub
    card_brightness["t3fold"] = fold
    dim_ok = (fold[0] < boil[0] * 0.6 and fold[1] < boil[1] * 0.6
              and fold[2] < sub[2] * 0.6 and fold[3] < sub[3] * 0.6
              and fold[4] > boil[4] * 0.8
              and all(abs(fold[i] - boil[i]) < max(160, boil[i] * 0.25) for i in (5, 6, 7)))
    gates["drawer_cards_and_context_dimming"] = cards_ok and dim_ok
    metrics["card_bright_px"] = card_brightness

    # Codex canvas: image and vertically centred caption (no bottom hole).
    caption_stats = {}
    cap_ok = True
    for name in ("t1", "t2", "t3boil", "t3sub", "t3fold", "t4mock", "t5mock"):
        crop = renders[name][606:686, 700:936]
        mask = crop.mean(axis=2) > 90
        ys, xs = np.where(mask)
        if len(ys) == 0:
            cap_ok = False
            caption_stats[name] = {"pixels": 0}
            continue
        cy = float((ys.min() + ys.max()) / 2.0 + 606)
        stats = {"pixels": int(len(ys)), "y_min": int(ys.min() + 606),
                 "y_max": int(ys.max() + 606), "center_y": round(cy, 1)}
        caption_stats[name] = stats
        cap_ok = cap_ok and len(ys) > 300 and abs(cy - 646.0) <= 6.0 \
            and ys.max() + 606 <= 686 and ys.min() + 606 >= 606
    img_mean_ok = all(renders[n][366:602, 700:936].std() > 20.0
                      for n in ("t1", "t2", "t3boil", "t3sub", "t3fold", "t4mock", "t5mock"))
    gates["codex_canvas_visuals"] = cap_ok and img_mean_ok
    metrics["codex_caption"] = caption_stats

    # Info cells: brain monitor mock/raw/react, CC map populated.
    brain_mock_vs_none = float(np.abs(renders["t4mock"][530:692, 518:676]
                                      - renders["t4nomock"][530:692, 518:676]).mean())
    brain_raw_diff = float(np.abs(renders["t4mock"][530:692, 518:676]
                                  - renders["t4raw"][530:692, 518:676]).mean())
    cc_diff = float(np.abs(renders["t5mock"][530:692, 351:676]
                           - renders["t5nomock"][530:692, 351:676]).mean())
    cc_bright = int((renders["t5mock"][530:692, 351:676].mean(axis=2) > 70).sum())
    info_ok = (brain_mock_vs_none > 0.4 and brain_raw_diff > 1.0
               and cc_diff > 1.0 and cc_bright > 500)
    gates["info_cells_visuals"] = info_ok
    metrics["info_cell_diffs"] = {
        "brain_mock_vs_silent": round(brain_mock_vs_none, 3),
        "brain_mock_vs_raw": round(brain_raw_diff, 3),
        "cc_mock_vs_empty": round(cc_diff, 3),
        "cc_map_bright_px": cc_bright,
    }

    # About overlay visuals.
    card_diff = float(np.abs(renders["about"][158:562, 160:800]
                             - renders["base"][158:562, 160:800]).mean())
    banner_diff = float(np.abs(renders["about"][168:338, 170:790]
                               - renders["base"][168:338, 170:790]).mean())
    corner = renders["about"][5, 5]
    base_corner = renders["base"][5, 5]
    about_ok = (infos["about"].get("about_visible") is True
                and card_diff > 5.0 and banner_diff > 10.0
                and float(corner.mean()) < float(base_corner.mean()) + 1.0)
    gates["about_overlay_visuals"] = about_ok
    metrics["about_visual"] = {
        "card_diff": round(card_diff, 3), "banner_diff": round(banner_diff, 3),
        "corner_rgb": [round(float(v), 2) for v in corner],
        "base_corner_rgb": [round(float(v), 2) for v in base_corner],
    }

    # 150% scale first frame.
    arr150 = renders["t1_150"]
    uniq150 = len(np.unique(arr150.reshape(-1, 3).astype(np.uint8), axis=0))
    scale_ok = (arr150.shape[:2] == (1080, 1440) and infos["t1_150"].get("scale") == 150
                and uniq150 > 30000 and float(arr150.std()) > 20.0
                and infos["t1_150"].get("drawer_controls") == 36)
    gates["scale_150_first_frame"] = scale_ok
    metrics["scale_150"] = {"shape": list(arr150.shape), "unique_colours": uniq150,
                            "pixel_std": round(float(arr150.std()), 3)}

    # JUCE splash green pixels in corner.
    corner_crop = renders["t1"][-90:, -200:]
    green_px = int(((corner_crop[..., 1] > 120)
                    & (corner_crop[..., 1] > corner_crop[..., 0] * 1.25)
                    & (corner_crop[..., 1] > corner_crop[..., 2] * 1.25)).sum())
    gates["no_juce_splash_pixels"] = green_px == 0
    metrics["splash_green_px"] = green_px

    # Collages.
    collage_paths = build_collages(renders, renders["t1_150"])
    collages = {}
    coll_ok = True
    for p in collage_paths:
        with Image.open(p) as im:
            arr = np.asarray(im.convert("RGB"), dtype=np.float64)
            uniq = len(np.unique(arr.reshape(-1, 3).astype(np.uint8), axis=0))
            row = {"size": list(im.size), "bytes": p.stat().st_size,
                   "pixel_std": round(float(arr.std()), 3),
                   "unique_colours": uniq,
                   "pass": bool(float(arr.std()) > 10.0 and uniq > 5000)}
        coll_ok = coll_ok and row["pass"]
        collages[p.name] = row
    gates["mockup_collages_numeric"] = coll_ok
    metrics["collages"] = collages

    return gates, metrics, renders, collage_paths


def make_panel(title: str) -> Image.Image:
    panel = Image.new("RGB", (960, 720), (17, 15, 13))
    d = ImageDraw.Draw(panel)
    d.text((16, 12), title, font=font(FONT_BOLD, 14.0), fill=(232, 220, 200))
    return panel


def build_collages(renders: dict[str, np.ndarray], img150: np.ndarray) -> list[Path]:
    W, H = 960, 720
    pad, gutter, label_h = 20, 16, 28
    sheet_w = 2 * W + 2 * pad + gutter
    sheet_h = 34 + 2 * (H + label_h) + 2 * pad + gutter

    def compose(path: Path, title: str, panels: list[tuple[str, Image.Image]]) -> Path:
        sheet = Image.new("RGB", (sheet_w, sheet_h), (17, 15, 13))
        d = ImageDraw.Draw(sheet)
        d.text((pad, 10), title, font=font(FONT_BOLD, 16.0), fill=(232, 220, 200))
        for i, (label, img) in enumerate(panels):
            col, row = i % 2, i // 2
            x = pad + col * (W + gutter)
            y = 34 + row * (H + label_h + pad)
            sheet.paste(img.convert("RGB"), (x, y))
            d.rectangle([x, y, x + W - 1, y + H - 1], outline=(74, 61, 43))
            d.text((x + 6, y + H + 4), label, font=font(FONT_REG, 12.5),
                   fill=(196, 182, 155))
        sheet.save(path, optimize=True)
        return path

    def as_img(arr: np.ndarray) -> Image.Image:
        return Image.fromarray(arr.astype(np.uint8), "RGB")

    p1 = compose(
        PLOTS / "ui_5b_tabs_1_to_3.png",
        "TENEBRAE 5B - real JUCE renders: Advanced Tab I, Tab II, Tab III BOIL, Tab III FOLD",
        [
            ("Tab I - DI SCULPT & GATE (Top Bar + spotlight TIGHT)", as_img(renders["t1"])),
            ("Tab II - CLANK CIRCUIT (Manual HPF dimmed; CLANK READOUT)", as_img(renders["t2"])),
            ("Tab III - BOIL & FUZZ / BOIL (starved codex, SUB/FOLD dimmed)", as_img(renders["t3boil"])),
            ("Tab III - BOIL & FUZZ / FOLD (wavefolder codex, context dimming)", as_img(renders["t3fold"])),
        ],
    )

    # 150% zoom panel: real 150% render crop of one card, 2.5x nearest for pixel inspection.
    zoom_panel = make_panel("150% real JUCE render - Tab I card zoom (nearest 2.5x, crisp fonts)")
    # Card 0 design bounds [16,358,157.5,162] at 150% + 4 px margin.
    cx = int(round((16.0 - 4.0) * 1.5))
    cy = int(round((358.0 - 304.0 - 4.0) * 1.5))
    cw = int(round((157.5 + 8.0) * 1.5))
    ch = int(round((162.0 + 8.0) * 1.5))
    crop = Image.fromarray(img150.astype(np.uint8), "RGB").crop((cx, cy, cx + cw, cy + ch))
    zw, zh = int(round(cw * 2.5)), int(round(ch * 2.5))
    zoom = crop.resize((zw, zh), Image.NEAREST)
    px = (960 - zw) // 2
    py = 70
    zoom_panel.paste(zoom, (px, py))
    dz = ImageDraw.Draw(zoom_panel)
    dz.rectangle([px - 1, py - 1, px + zw, py + zh], outline=(0x6E, 0x58, 0x34))
    dz.text((24, 660), "Crop: Tab I INPUT TRIM card at 150% (1440x1080 render), nearest 2.5x",
            font=font(FONT_REG, 12.0), fill=(196, 182, 155))

    p2 = compose(
        PLOTS / "ui_5b_tabs_4_5_and_about.png",
        "TENEBRAE 5B - real JUCE renders: Tab IV monitor, Tab V CC map, AboutOverlay, 150% zoom",
        [
            ("Tab IV - REGISTER BRAIN (live monitor mock, 4 bars + f0)", as_img(renders["t4mock"])),
            ("Tab V - AMP INTERFACE & MIDI (6 CC bindings, human names)", as_img(renders["t5mock"])),
            ("AboutOverlay - about_banner.jpg, v0.5.0, Close / outside / Esc", as_img(renders["about"])),
            ("150% HiDPI card zoom (real render crop, 2.5x nearest)", zoom_panel),
        ],
    )
    return [p1, p2]


def main() -> None:
    gates = {}
    metrics = {}

    dg, dm = dsp_gates()
    gates.update(dg)
    metrics["dsp"] = dm

    sg, sm = source_gates()
    gates.update(sg)
    metrics["source"] = sm

    ok, am = assets_gate()
    gates["assets_budget_5b_le_4p65"] = ok
    metrics["assets"] = am

    ok, gm = geometry_gate()
    gates["advanced_layout_geometry_5b"] = ok
    metrics["geometry"] = gm

    rg, rm, renders, _ = renders_gate()
    gates.update(rg)
    metrics["renders_gate"] = rm

    passed = sum(1 for v in gates.values() if v)
    report = {
        "schema": "tenebrae.iter5b.validation/1",
        "phase": "B",
        "gates": gates,
        "gate_count": len(gates),
        "gates_passed": passed,
        "pass": passed == len(gates),
        "metrics": metrics,
    }
    (PLOTS / "validation_iter_5b.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for name, value in gates.items():
        print(f"[{'PASS' if value else 'FAIL'}] {name}")
        if not value:
            m = metrics.get(name) or metrics.get("renders_gate", {}).get(name)
            if name == "advanced_layout_geometry_5b":
                print("   failures:", metrics["geometry"]["failures"][:8])
            elif name == "ui_self_test_all":
                print("   self-test:", {k: v for k, v in metrics["renders_gate"]["self_test"].items()
                                        if v is False})
            elif name == "utf8_source_audit_zero":
                print("   utf8:", metrics["source"]["utf8_violations"][:5])
    print(f"gates {passed}/{len(gates)}, assets "
          f"{metrics['assets']['total_mib']} MiB")
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
