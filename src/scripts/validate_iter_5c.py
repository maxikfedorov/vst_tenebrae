#!/usr/bin/env python3
"""Iteration 5C validation: 2-pair reactive plates, feathered Spotlight fix,
FUZZ MODE word highlight, Tab V labels, buffered drawer slide, User presets
submenu, SSE2 regressions, Windows version/build contracts and 2 collages.

Strictly numeric (no vision). Inputs are read-only; all snapshot artefacts go
to data/iter_5c and numeric/collage outputs to docs/iterations/iter_5c/plots.

Run:
    .venv/bin/python src/scripts/validate_iter_5c.py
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
OUT = ROOT / "docs" / "iterations" / "iter_5c"
PLOTS = OUT / "plots"
DATA = ROOT / "data" / "iter_5c"
for p in (OUT, PLOTS, DATA):
    p.mkdir(parents=True, exist_ok=True)

FONT_REG = ASSETS / "UISans-Regular.ttf"
FONT_BOLD = ASSETS / "UISans-Bold.ttf"
FONT_DISP = ASSETS / "EBGaramond12-Bold.ttf"
REGISTRY_MD = ROOT / "docs" / "PARAMETER_REGISTRY.md"
LAYOUT = json.loads((ASSETS / "layout.json").read_text(encoding="utf-8"))
ADV = json.loads((ASSETS / "advanced_layout.json").read_text(encoding="utf-8"))
CALIB = json.loads((ROOT / "docs/iterations/iter_4a/plots/calibration_iter_4a.json")
                   .read_text(encoding="utf-8"))
DI = ROOT / "data/test_inputs/synth_riff_A1_48k.wav"
BUDGET_MIB = 5.0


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


def rect_hits_circle(r, cx, cy, radius) -> bool:
    nx = min(max(cx, r[0]), r[0] + r[2])
    ny = min(max(cy, r[1]), r[1] + r[3])
    return float(np.hypot(nx - cx, ny - cy)) < radius


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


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
            rows[pid] = {"display_name": cells[0], "type": cells[1]}
    return rows


# --------------------------------------------------------------------------- #
# DSP regressions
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


# --------------------------------------------------------------------------- #
# source/build contracts
# --------------------------------------------------------------------------- #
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
    about_version = ADV["about"]["elements"]["version"]["text"]
    snapshot_cpp = (ROOT / "src/cli/tenebrae_ui_snapshot.cpp").read_text(encoding="utf-8")
    build_contract = all(s in cmake for s in (
        "project(Tenebrae VERSION 1.0.0", "assets/advanced_layout.json",
        "NEEDS_MIDI_INPUT TRUE", "-mfpmath=sse -msse2"))
    build_contract = build_contract and ("v1.0.0" in about_version) and ("v1.0.0" in snapshot_cpp)
    no_avx = "-march=x86-64-v3" not in cmake and "-mavx" not in cmake

    modal_blocks = re.findall(r"target_compile_definitions\((\S+)(.*?)\)", cmake, re.S)
    modal_targets = [name for name, body in modal_blocks if "JUCE_MODAL_LOOPS_PERMITTED" in body]
    adv_controls = (ROOT / "src/ui/adv_controls.cpp").read_text(encoding="utf-8")
    no_modal_ok = (cmake.count("JUCE_MODAL_LOOPS_PERMITTED=1") == 1
                   and modal_targets == ["tenebrae_ui_snapshot"]
                   and "runDispatchLoopUntil" not in adv_controls
                   and "setAdvSelfTestWaitHook" in adv_controls
                   and "setAdvSelfTestWaitHook" in snapshot_cpp)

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
        "setInterceptsMouseClicks(false, false)", "highResamplingQuality",
        "boxBlurHorizontal", "boxBlurVertical", "drawImage(veilMask"))
    ui_runbook_ok = ui_runbook_ok and all(s in drawer for s in (
        "170.0", "stopTimer()", "juce::Colours::white", "highResamplingQuality"))
    ui_runbook_ok = ui_runbook_ok and all(s in about for s in (
        "juce::Colours::white", "highResamplingQuality", "about.bannerAsset"))
    ui_runbook_ok = ui_runbook_ok and ADV["about"]["elements"]["title"]["text"] == "TENEBRAE"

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
        "build_contract_5c": build_contract and no_avx,
        "no_modal_loops_in_vst3": no_modal_ok,
        "ui_runbook_contract": ui_runbook_ok,
        "rt_safe_midi_contract": rt_midi_ok,
    }
    metrics = {
        "utf8_violations": utf8_violations,
        "modal_targets": modal_targets,
        "version_1_0_0": "project(Tenebrae VERSION 1.0.0" in cmake,
        "about_version_text": about_version,
        "target_sse2_flags": "-mfpmath=sse -msse2" in cmake,
        "accepts_midi": "bool acceptsMidi() const override { return true; }" in
                        (ROOT / "src/processor/plugin_processor.h").read_text(encoding="utf-8"),
        "json_bytes": (ASSETS / "advanced_layout.json").stat().st_size,
    }
    return gates, metrics


# --------------------------------------------------------------------------- #
# assets + geometry
# --------------------------------------------------------------------------- #
def assets_gate() -> tuple[bool, dict]:
    total = sum(p.stat().st_size for p in ASSETS.iterdir() if p.is_file())
    groups = {}
    for p in ASSETS.iterdir():
        if not p.is_file():
            continue
        key = ("fonts" if p.suffix == ".ttf" else "json" if p.suffix == ".json"
               else "boil_v2" if p.name.startswith("pedal_boil_v2")
               else "codex" if p.name.startswith("codex_")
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
    expected_tabs = [
        ["ADV_INPUT_TRIM", "ADV_GATE_ENABLE", "ADV_GATE_THRESH", "ADV_GATE_RELEASE",
         "ADV_DEHUM_MIX", "ADV_DEHUM_VOICE", "ADV_PICK_ATTACK", "ADV_MUD_CUT"],
        ["ADV_TIGHT_FREQ_LINK", "ADV_HPF_MANUAL", "ADV_CLANK_FREQ", "ADV_CLANK_ASYM",
         "ADV_CLANK_KNEE", "ADV_FIZZ_LPF", "ADV_CLANK_SAG"],
        ["ADV_STARVE_VOLT", "ADV_SPUTTER_GATE", "ADV_SUB_HPF", "ADV_SUB_OCT_UP",
         "ADV_FOLD_SYM", "ADV_CORE_XOVER", "ADV_FUZZ_TONE", "ADV_BOIL_GAIN"],
        ["ADV_REG_SENS", "ADV_REG_ULTRALOW", "ADV_REG_CHORD_ASSIST", "ADV_REG_LEAD_SMOOTH",
         "ADV_REG_ATTACK_MS", "ADV_REG_RELEASE_MS", "ADV_REG_BLANK_MS"],
        ["ADV_AMP_PROFILE", "ADV_STACK_ORDER", "ADV_BOIL_LATCH", "ADV_OVERSAMPLING",
         "ADV_STEREO_MODE", "SYS_MIDI_CHANNEL"],
    ]
    ids_all = []
    for tab, expected in zip(ADV["tabs"], expected_tabs):
        got = [c["id"] for c in tab["controls"] if c["id"] in reg]
        require(got == expected, f"tab {tab['id']} ids mismatch")
        ids_all.extend(got)
        rects = [c["bounds"] for c in tab["controls"]]
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                require(not rects_overlap(rects[i], rects[j]), f"tab {tab['id']} overlap")
    require(len(ids_all) == 36 and len(set(ids_all)) == 36, "not 36 unique controls")

    drawer = ADV["drawer"]
    require(drawer["bounds"] == [0.0, 304.0, 960.0, 416.0], "drawer bounds")
    require(ABS := abs(304.0 - float(LAYOUT["top_row_labels"]["bottom_y"])) >= 10.0,
            "air below labels < 10")
    require(drawer["grid"]["card_h"] == 162.0 and drawer["grid"]["grid_h"] == 334.0,
            "grid geometry changed")
    require(drawer["codex_card"] == [692.0, 358.0, 252.0, 334.0], "codex card bounds")
    require(ADV["about"]["card_bounds"] == [160.0, 158.0, 640.0, 404.0], "about card bounds")
    require(about := ADV["about"]["banner"]["bounds"] == [170.0, 168.0, 620.0, 170.0],
            "about banner")

    # Fuzz word rect contract (all 3 words, non-overlapping, clear of the knob).
    word_rects = LAYOUT.get("fuzz_mode_word_rects", [])
    dot_centers = LAYOUT.get("fuzz_mode_dot_centers", [])
    fz = LAYOUT["fuzz_mode"]
    knob_cx, knob_cy = fz["center"]
    knob_r = float(fz["visible_diameter"]) * 0.5
    require(len(word_rects) == 3 and len(dot_centers) == 3, "fuzz word/dot contract length")
    if len(word_rects) == 3 and len(dot_centers) == 3:
        for i in range(3):
            for j in range(i + 1, 3):
                require(not rects_overlap(word_rects[i], word_rects[j]), "fuzz words overlap")
            require(not rect_hits_circle(word_rects[i], knob_cx, knob_cy, knob_r),
                    "fuzz word intersects FUZZ knob")
            require(word_rects[i][2] > 15.0 and word_rects[i][3] > 6.0, "fuzz word size")
        require(word_rects[0][0] + word_rects[0][2] <= knob_cx, "BOIL word not left of knob")
        require(word_rects[2][0] >= knob_cx, "FOLD word not right of knob")
        for i, dot in enumerate(dot_centers):
            ref = fz["dots"][i]["center"]
            require(abs(dot[0] - ref[0]) < 0.01 and abs(dot[1] - ref[1]) < 0.01,
                    f"dot center mismatch {i}")

    # Stack order and BOIL LATCH labels / padding.
    stack = next(c for c in ADV["tabs"][4]["controls"] if c["id"] == "ADV_STACK_ORDER")
    latch = next(c for c in ADV["tabs"][4]["controls"] if c["id"] == "ADV_BOIL_LATCH")
    require(stack["seg_labels"] == ["Clank → Boil", "Boil → Clank", "Parallel"],
            "stack order labels mismatch")
    require(stack["layout"] == "stack" and stack["widget"] == "segmented",
            "stack order not stacked")
    require(latch["seg_labels"] == ["Momentary", "Latch"], "boil latch labels mismatch")
    cr = stack["control_rect"]
    rows, gap = 3, 4.0
    row_h = (cr[3] - gap * (rows - 1)) / rows
    require(abs(row_h - 22.0) < 0.51, f"stack order row height {row_h:.2f}")
    fpx = ADV["typography"]["control_button_px"]
    min_stack_pad = 999.0
    for lab in stack["seg_labels"]:
        pad = (cr[2] - text_width(lab, FONT_BOLD, fpx)) / 2.0
        min_stack_pad = min(min_stack_pad, pad)
        require(pad >= 10.0 - 1e-6, f"stack pad {pad:.2f} for {lab}")
    lcr = latch["control_rect"]
    seg_w = (lcr[2] - 4.0) / 2.0
    min_latch_pad = 999.0
    for lab in latch["seg_labels"]:
        pad = (seg_w - text_width(lab, FONT_BOLD, fpx)) / 2.0
        min_latch_pad = min(min_latch_pad, pad)
        require(pad >= 6.0 - 1e-6, f"latch pad {pad:.2f} for {lab}")
    require("ADV_STACK_ORDER" in (ROOT / "src/scripts/calibrate_media_5a.py").read_text(encoding="utf-8"),
            "calibrate_media_5a missing stack order")

    # Spotlight contract: feathered quarter-res mask, cutout removed.
    sp = ADV["spotlight"]
    require("label_band_cutout" not in sp, "label_band_cutout still present")
    require(sp["feather"]["quarter_size"] == [240, 64], "feather quarter size")
    require(sp["feather"]["blur_passes"] == 3 and sp["feather"]["box_radius_qpx"] == 5,
            "feather blur contract")
    require(sp["glow_width_px"] == 1.5 and abs(sp["glow_alpha"] - 0.85) < 1e-6,
            "glow ring contract")
    for rel in ("src/ui/spotlight_overlay.cpp", "src/ui/advanced_layout.cpp"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        require("labelCutout" not in src and "label_band_cutout" not in src,
                f"label cutout still in {rel}")

    metrics = {
        "failures": failures,
        "registry_controls": len(ids_all),
        "assets_budget_mib_contract": BUDGET_MIB,
        "stack_row_height_px": round(row_h, 3),
        "stack_min_padding_px": round(min_stack_pad, 3),
        "latch_segment_width_px": round(seg_w, 3),
        "latch_min_padding_px": round(min_latch_pad, 3),
        "fuzz_word_rects": word_rects,
        "fuzz_dot_centers": dot_centers,
    }
    return len(failures) == 0, metrics


# --------------------------------------------------------------------------- #
# renders + new 5C gates
# --------------------------------------------------------------------------- #
def renders_gate() -> tuple[dict, dict, dict[str, np.ndarray]]:
    specs = [
        ("base", ""),
        ("t1", "--drawer-tab 0"),
        ("t2", "--drawer-tab 1"),
        ("t3", "--drawer-tab 2 --drawer-fuzz-mode 0"),
        ("t4mock", "--drawer-tab 3 --brain-mock"),
        ("t5mock", "--drawer-tab 4 --midi-mock"),
        ("t1_150", "--drawer-tab 0 --scale 150"),
        ("about", "--about"),
        ("boil_actual_boil", "--boil-on 1 --clank-on 0 --fuzz 0"),
        ("boil_actual_sub", "--boil-on 1 --clank-on 0 --fuzz 1"),
        ("boil_actual_fold", "--boil-on 1 --clank-on 0 --fuzz 2"),
        ("clank_only", "--boil-on 0 --clank-on 1 --fuzz 0"),
        ("eclipse_actual_boil", "--boil-on 1 --clank-on 1 --fuzz 0"),
        ("eclipse_actual_sub", "--boil-on 1 --clank-on 1 --fuzz 1"),
        ("eclipse_actual_fold", "--boil-on 1 --clank-on 1 --fuzz 2"),
        ("boil_base", "--state boil --reactive 0"),
        ("boil_peak", "--state boil --reactive 1"),
        ("eclipse_base", "--state eclipse --reactive 0"),
        ("eclipse_peak", "--state eclipse --reactive 1"),
        ("fuzz0", "--fuzz 0"),
        ("fuzz1", "--fuzz 1"),
        ("fuzz2", "--fuzz 2"),
    ]
    renders: dict[str, np.ndarray] = {}
    infos: dict[str, dict] = {}
    for name, args in specs:
        info, arr = snapshot(name, *args.split())
        renders[name] = arr
        infos[name] = info
    selftest = run_json([UI, "--self-test"])
    midi_test = run_json([UI, "--midi-self-test"])

    gates: dict[str, bool] = {}
    metrics: dict = {}

    # All snapshots valid/nonblank.
    render_rows = {}
    all_ok = True
    for name, info in infos.items():
        arr = renders[name]
        uniq = len(np.unique(arr.reshape(-1, 3).astype(np.uint8), axis=0))
        row = {"size": list(arr.shape[1::-1]), "pixel_std": round(float(arr.std()), 3),
               "unique_colours": uniq, "pass": bool(info.get("pass")),
               "drawer_open": info.get("drawer_open"), "about_visible": info.get("about_visible"),
               "midi_mapped": info.get("midi_mapped"), "status": info.get("status_utf8")}
        all_ok = all_ok and row["pass"] and uniq > 5000 and row["pixel_std"] > 5.0
        render_rows[name] = row
    gates["all_renders_nonblank"] = all_ok
    metrics["renders"] = render_rows

    # Self-test regression + slide buffering + User presets submenu.
    required_true = [
        "undo_redo", "ab_round_trip", "mix_lock", "skull_wakeup", "init_preset",
        "preset_value_reset", "advanced_controls_ok", "drawer_timer_sleep",
        "drawer_slide_buffered", "drawer_slide_unbuffered_after", "drawer_slide_buffer_ok",
        "brain_timer_sleep", "midi_learn", "midi_snapshot", "midi_apvts",
        "midi_state_roundtrip", "midi_channel_filter", "midi_48_params",
        "timer_slept", "timer_woke", "user_preset_saved", "user_preset_in_user_menu",
        "user_preset_loaded", "user_preset_factory_intact", "user_preset_cleaned",
    ]
    self_gate = bool(selftest.get("pass")) and all(bool(selftest.get(k)) for k in required_true)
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

    # 5C gate 1: BOIL v2 calibration + two-pair state logic.
    calib_ok = False
    try:
        pv2 = CALIB["art"]["plates"]["boil_v2"]
        calib_ok = (float(pv2["registration"]["residual_px"]) < 0.1
                    and pv2["size"] == [1054, 972]
                    and pv2["bloom_size"] == [527, 486]
                    and bool(CALIB["gates"].get("boil_v2_registration_residual_lt_0p1"))
                    and bool(CALIB["gates"].get("fuzz_mode_word_rects_valid")))
    except Exception:
        calib_ok = False
    with Image.open(ASSETS / "pedal_boil_v2.jpg") as im:
        jpg_ok = im.format == "JPEG" and im.mode == "RGB" and im.size == (1054, 972)
    with Image.open(ASSETS / "pedal_boil_v2_bloom.png") as im:
        bloom_ok = im.format == "PNG" and im.mode == "RGBA" and im.size == (527, 486)
    boil_asset = np.asarray(Image.open(ASSETS / "pedal_boil.jpg").convert("RGB"), dtype=np.float64)
    boil_v2_asset = np.asarray(Image.open(ASSETS / "pedal_boil_v2.jpg").convert("RGB"), dtype=np.float64)
    asset_diff = float(np.abs(boil_asset - boil_v2_asset).mean())

    editor = (ROOT / "src/processor/plugin_editor.cpp").read_text(encoding="utf-8")
    cache = (ROOT / "src/ui/sprite_mip_cache.cpp").read_text(encoding="utf-8")
    m_state = re.search(r"juce::String TenebraeAudioProcessorEditor::computeTargetState\(\).*?\n\}\n",
                        editor, re.S)
    state_body = m_state.group(0) if m_state else ""
    logic_src_ok = (bool(state_body) and "CORE_FUZZ_MODE" not in state_body
                    and 'return clankOn ? "eclipse" : "boil";' in state_body
                    and 'if (! boilOn)' in state_body and 'return "v1";' in state_body)
    logic_src_ok = logic_src_ok and all(s in editor for s in (
        "pedal_boil_v2.jpg", "pedal_boil_v2_bloom.png", 'drawPlate("boil_v2"',
        'drawEmissiveBloom(g, bodyRect, "boil_v2"'))
    logic_src_ok = logic_src_ok and all(s in cache for s in (
        "pedal_boil_v2.jpg", "pedal_boil_v2_bloom.png", '{ "boil_v2", "pedal_boil_v2.jpg" }'))

    body = (slice(90, 680), slice(160, 600))
    def body_diff(a: str, b: str) -> float:
        return float(np.abs(renders[a][body] - renders[b][body]).mean())

    state_checks = {
        "boil_actual_boil": "boil", "boil_actual_sub": "boil", "boil_actual_fold": "boil",
        "clank_only": "v1",
        "eclipse_actual_boil": "eclipse", "eclipse_actual_sub": "eclipse",
        "eclipse_actual_fold": "eclipse",
    }
    states_ok = all(infos[k].get("editor_state") == v for k, v in state_checks.items())
    boil_modes_same = all(body_diff(k, "boil_actual_boil") < 0.05
                          for k in ("boil_actual_sub", "boil_actual_fold"))
    eclipse_modes_same = all(body_diff(k, "eclipse_actual_boil") < 0.05
                             for k in ("eclipse_actual_sub", "eclipse_actual_fold"))
    boil_vs_eclipse = body_diff("boil_actual_boil", "eclipse_actual_boil")
    clank_only_vs_base = body_diff("clank_only", "base")
    boil_actual_vs_base = body_diff("boil_actual_boil", "boil_base")
    boil_peak_diff = body_diff("boil_peak", "boil_base")
    eclipse_peak_diff = body_diff("eclipse_peak", "eclipse_base")
    peak_pair_diff = body_diff("boil_peak", "eclipse_peak")
    two_pair_ok = (states_ok and boil_modes_same and eclipse_modes_same
                   and boil_vs_eclipse > 2.0 and clank_only_vs_base < 0.05
                   and boil_actual_vs_base < 1.0
                   and boil_peak_diff > 2.0 and eclipse_peak_diff > 1.0
                   and peak_pair_diff > 3.0)
    gates["boil_v2_calibration_and_2pair_logic"] = bool(
        calib_ok and jpg_ok and bloom_ok and asset_diff > 2.0 and logic_src_ok and two_pair_ok)
    metrics["boil_v2_and_2pair"] = {
        "calib_ok": calib_ok, "jpg_ok": jpg_ok, "bloom_ok": bloom_ok,
        "asset_boil_vs_v2_mean_diff": round(asset_diff, 3),
        "registration_residual_px": CALIB["art"]["plates"].get("boil_v2", {}).get(
            "registration", {}).get("residual_px"),
        "editor_states": {k: infos[k].get("editor_state") for k in state_checks},
        "boil_modes_max_body_diff": round(max(body_diff("boil_actual_sub", "boil_actual_boil"),
                                               body_diff("boil_actual_fold", "boil_actual_boil")), 4),
        "eclipse_modes_max_body_diff": round(max(body_diff("eclipse_actual_sub", "eclipse_actual_boil"),
                                                 body_diff("eclipse_actual_fold", "eclipse_actual_boil")), 4),
        "boil_vs_eclipse_body_diff": round(boil_vs_eclipse, 3),
        "clank_only_vs_base_body_diff": round(clank_only_vs_base, 4),
        "boil_actual_vs_forced_base_body_diff": round(boil_actual_vs_base, 3),
        "boil_peak_vs_base_body_diff": round(boil_peak_diff, 3),
        "eclipse_peak_vs_base_body_diff": round(eclipse_peak_diff, 3),
        "boil_peak_vs_eclipse_peak_body_diff": round(peak_pair_diff, 3),
        "logic_src_ok": logic_src_ok,
    }

    # 5C gate 2: feathered Spotlight changes per tab 5/5, no band at y=274.
    tab_names = ["t1", "t2", "t3", "t4mock", "t5mock"]
    pair_diffs = {}
    min_pair = 999.0
    for i in range(len(tab_names)):
        for j in range(i + 1, len(tab_names)):
            a, b = tab_names[i], tab_names[j]
            d = float(np.abs(renders[a][48:304] - renders[b][48:304]).mean())
            pair_diffs[f"{a}__{b}"] = round(d, 3)
            min_pair = min(min_pair, d)
    t4_vs_t3 = pair_diffs["t3__t4mock"]
    t5_vs_t3 = pair_diffs["t3__t5mock"]
    sp = ADV["spotlight"]
    veil_rgb = np.array(hex_rgb(sp["colour"]), dtype=np.float64)
    alpha = float(sp["alpha"])
    base_im = renders["base"]
    band_err_max = 0.0
    for n in tab_names:
        pred = base_im[250:290, 0:80] * (1.0 - alpha) + veil_rgb[None, None, :] * alpha
        err = float(np.abs(renders[n][250:290, 0:80] - pred).max())
        band_err_max = max(band_err_max, err)
    sp_src = (ROOT / "src/ui/spotlight_overlay.cpp").read_text(encoding="utf-8")
    adv_drawer = (ROOT / "src/ui/advanced_drawer.cpp").read_text(encoding="utf-8")
    spotlight_src_ok = (all(s in sp_src for s in (
        "boxBlurHorizontal", "boxBlurVertical", "featherQuarterW", "featherQuarterH",
        "drawImage(veilMask", "highResamplingQuality", "sp.glowAlpha"))
        and "label_band_cutout" not in sp_src and "labelCutout" not in sp_src
        and "onActiveTabChanged(activeTab)" in adv_drawer
        and "drawer->onActiveTabChanged" in editor and "spotlightOverlay->setActiveTab(tab)" in editor)
    gates["spotlight_changes_per_tab_5_of_5"] = bool(
        min_pair > 0.75 and t4_vs_t3 > 0.75 and t5_vs_t3 > 0.75
        and band_err_max < 3.0 and "label_band_cutout" not in sp and spotlight_src_ok)
    metrics["spotlight"] = {
        "pair_diffs": pair_diffs, "min_pair_diff": round(min_pair, 3),
        "tab4_vs_tab3": t4_vs_t3, "tab5_vs_tab3": t5_vs_t3,
        "uniform_arena_max_error": round(band_err_max, 3),
        "spotlight_src_ok": spotlight_src_ok,
    }

    # 5C gate 3: FUZZ MODE baked word highlight across BOIL/SUB/FOLD.
    rects = LAYOUT["fuzz_mode_word_rects"]
    dot_centers = LAYOUT["fuzz_mode_dot_centers"]
    word_stats = []
    words_ok = True
    for i, (r, label) in enumerate(zip(rects, ("BOIL", "SUB", "FOLD"))):
        x0, y0 = int(round(r[0])), int(round(r[1]))
        x1, y1 = int(round(r[0] + r[2])), int(round(r[1] + r[3]))
        active = renders[f"fuzz{i}"][y0:y1, x0:x1]
        active_mean = float(active.mean())
        diffs = []
        other_means = []
        for k in range(3):
            if k == i:
                continue
            other = renders[f"fuzz{k}"][y0:y1, x0:x1]
            diffs.append(float(np.abs(active - other).mean()))
            other_means.append(float(other.mean()))
        dx, dy = dot_centers[i]
        dx0, dy0 = int(round(dx)) - 6, int(round(dy)) - 6
        dx1, dy1 = int(round(dx)) + 6, int(round(dy)) + 6
        dot_diffs = [float(np.abs(renders[f"fuzz{i}"][dy0:dy1, dx0:dx1]
                                 - renders[f"fuzz{k}"][dy0:dy1, dx0:dx1]).mean())
                     for k in range(3) if k != i]
        ok = (min(diffs) > 10.0 and active_mean > max(other_means) * 1.3
              and min(dot_diffs) > 5.0)
        words_ok = words_ok and ok
        word_stats.append({
            "word": label, "crop": [x0, y0, x1, y1],
            "active_mean": round(active_mean, 2),
            "inactive_means": [round(m, 2) for m in other_means],
            "min_active_vs_inactive_diff": round(min(diffs), 3),
            "min_dot_diff": round(min(dot_diffs), 3),
            "pass": ok,
        })
    fuzz_src = (ROOT / "src/processor/plugin_editor.cpp").read_text(encoding="utf-8")
    fuzz_src_ok = all(s in fuzz_src for s in (
        "drawFuzzModeWords", "fuzzWordRects", "fuzzDotCenters", "0.48f", "0.24f",
        "0xFFE8A848", "0xFFE0662A"))
    gates["fuzz_mode_word_highlight_3_states"] = bool(
        words_ok and len(rects) == 3 and fuzz_src_ok
        and bool(CALIB["gates"].get("fuzz_mode_word_rects_valid")))
    metrics["fuzz_words"] = {"words": word_stats, "source_ok": fuzz_src_ok}

    # 5C gate 4: Tab V stack order and Momentary/Latch labels (geometry + render).
    stack = next(c for c in ADV["tabs"][4]["controls"] if c["id"] == "ADV_STACK_ORDER")
    latch = next(c for c in ADV["tabs"][4]["controls"] if c["id"] == "ADV_BOIL_LATCH")
    fpx = ADV["typography"]["control_button_px"]
    stack_cr = stack["control_rect"]
    stack_row_h = (stack_cr[3] - 8.0) / 3.0
    stack_pads = [(stack_cr[2] - text_width(lab, FONT_BOLD, fpx)) / 2.0
                  for lab in stack["seg_labels"]]
    latch_cr = latch["control_rect"]
    latch_w = (latch_cr[2] - 4.0) / 2.0
    latch_pads = [(latch_w - text_width(lab, FONT_BOLD, fpx)) / 2.0
                  for lab in latch["seg_labels"]]
    button_rects = []
    for i in range(3):
        button_rects.append(("stack", i,
                             (stack_cr[0], stack_cr[1] + i * (stack_row_h + 4.0),
                              stack_cr[2], stack_row_h)))
    latch_y = latch_cr[1] + (latch_cr[3] - 30.0) * 0.5
    for i in range(2):
        button_rects.append(("latch", i,
                             (latch_cr[0] + i * (latch_w + 4.0), latch_y, latch_w, 30.0)))
    render_ok = True
    bright_counts = []
    for kind, idx, (bx, by, bw, bh) in button_rects:
        x0, y0 = int(round(bx)), int(round(by))
        x1, y1 = int(round(bx + bw)), int(round(by + bh))
        crop = renders["t5mock"][y0:y1, x0:x1]
        bright = int((crop.mean(axis=2) > 120).sum())
        bright_counts.append({"kind": kind, "index": idx, "bright_px": bright})
        render_ok = render_ok and bright > 30
    adv_controls = (ROOT / "src/ui/adv_controls.cpp").read_text(encoding="utf-8")
    labels_src_ok = "spec.segLabels.isEmpty() ? juce::StringArray { \"OFF\", \"ON\" }" in adv_controls
    labels_ok = (stack["seg_labels"] == ["Clank → Boil", "Boil → Clank", "Parallel"]
                 and stack.get("layout") == "stack"
                 and abs(stack_row_h - 22.0) < 0.51
                 and min(stack_pads) >= 10.0 - 1e-6
                 and latch["seg_labels"] == ["Momentary", "Latch"]
                 and min(latch_pads) >= 6.0 - 1e-6
                 and labels_src_ok and render_ok)
    gates["tab5_stack_order_and_latch_labels"] = bool(labels_ok)
    metrics["tab5_labels"] = {
        "stack_row_height_px": round(stack_row_h, 3),
        "stack_min_padding_px": round(min(stack_pads), 3),
        "latch_segment_width_px": round(latch_w, 3),
        "latch_min_padding_px": round(min(latch_pads), 3),
        "render_bright_px": bright_counts,
        "pass": bool(labels_ok),
    }

    # 5C gate 5: drawer slide no resized() in timer, buffered during slide.
    drawer = (ROOT / "src/ui/advanced_drawer.cpp").read_text(encoding="utf-8")
    m_timer = re.search(r"void AdvancedDrawer::timerCallback\(\)\s*\n\{.*?\n\}\n", drawer, re.S)
    timer_body = m_timer.group(0) if m_timer else ""
    slide_src_ok = (bool(timer_body) and "resized(" not in timer_body
                    and "setBounds(" not in timer_body and "updateSlidePosition()" in timer_body
                    and "setTopLeftPosition" in drawer and "setBufferedToImage(enabled)" in drawer
                    and "setSlideBuffered(true)" in drawer and "setSlideBuffered(false)" in drawer
                    and "170.0" in drawer)
    slide_self_ok = (bool(selftest.get("drawer_slide_buffered"))
                     and bool(selftest.get("drawer_slide_unbuffered_after"))
                     and bool(selftest.get("drawer_slide_buffer_ok")))
    gates["drawer_slide_no_resized_buffered"] = bool(slide_src_ok and slide_self_ok)
    metrics["drawer_slide"] = {
        "timer_body_no_resized": bool(timer_body) and "resized(" not in timer_body,
        "timer_body_no_setBounds": bool(timer_body) and "setBounds(" not in timer_body,
        "buffered_started": bool(selftest.get("drawer_slide_buffered")),
        "unbuffered_after": bool(selftest.get("drawer_slide_unbuffered_after")),
        "source_ok": slide_src_ok,
    }

    # 5C gate 6: User presets submenu separation self-test.
    topbar = (ROOT / "src/ui/top_system_bar.cpp").read_text(encoding="utf-8")
    preset_mgr = (ROOT / "src/processor/preset_manager.cpp").read_text(encoding="utf-8")
    user_src_ok = all(s in topbar for s in (
        "addSubMenu(\"User\", userMenu)", "(No user presets)", "firstUserIndex()",
        "isUserPreset(")) and all(s in preset_mgr for s in (
        "firstUserIndex", "factoryPresetCount", "isUserPreset", "removeUserPreset"))
    user_self_ok = all(bool(selftest.get(k)) for k in (
        "user_preset_saved", "user_preset_in_user_menu", "user_preset_loaded",
        "user_preset_factory_intact", "user_preset_cleaned", "init_preset"))
    gates["user_presets_submenu_self_test"] = bool(user_src_ok and user_self_ok)
    metrics["user_presets"] = {
        "source_ok": user_src_ok,
        "saved": bool(selftest.get("user_preset_saved")),
        "in_user_menu": bool(selftest.get("user_preset_in_user_menu")),
        "loaded": bool(selftest.get("user_preset_loaded")),
        "factory_intact": bool(selftest.get("user_preset_factory_intact")),
        "cleaned": bool(selftest.get("user_preset_cleaned")),
    }

    # Regressions: 150% HiDPI, splash, About overlay.
    arr150 = renders["t1_150"]
    uniq150 = len(np.unique(arr150.reshape(-1, 3).astype(np.uint8), axis=0))
    gates["scale_150_first_frame"] = bool(
        arr150.shape[:2] == (1080, 1440) and infos["t1_150"].get("scale") == 150
        and uniq150 > 30000 and float(arr150.std()) > 20.0
        and infos["t1_150"].get("drawer_controls") == 36)
    metrics["scale_150"] = {"shape": list(arr150.shape), "unique_colours": uniq150}
    corner_crop = renders["t1"][-90:, -200:]
    green_px = int(((corner_crop[..., 1] > 120)
                    & (corner_crop[..., 1] > corner_crop[..., 0] * 1.25)
                    & (corner_crop[..., 1] > corner_crop[..., 2] * 1.25)).sum())
    gates["no_juce_splash_pixels"] = green_px == 0
    metrics["splash_green_px"] = green_px
    about_diff = float(np.abs(renders["about"][158:562, 160:800]
                              - renders["base"][158:562, 160:800]).mean())
    gates["about_overlay_visuals"] = bool(
        infos["about"].get("about_visible") is True and about_diff > 5.0
        and "v1.0.0" in ADV["about"]["elements"]["version"]["text"])
    metrics["about_visual"] = {"card_diff": round(about_diff, 3)}

    # Collages.
    collage_paths = build_collages(renders)
    collages = {}
    coll_ok = True
    for p in collage_paths:
        with Image.open(p) as im:
            arr = np.asarray(im.convert("RGB"), dtype=np.float64)
            uniq = len(np.unique(arr.reshape(-1, 3).astype(np.uint8), axis=0))
            row = {"size": list(im.size), "bytes": p.stat().st_size,
                   "pixel_std": round(float(arr.std()), 3), "unique_colours": uniq,
                   "pass": bool(float(arr.std()) > 10.0 and uniq > 5000)}
        coll_ok = coll_ok and row["pass"]
        collages[p.name] = row
    gates["collages_numeric_nonblank"] = bool(coll_ok)
    metrics["collages"] = collages

    return gates, metrics, renders


# --------------------------------------------------------------------------- #
# collages for customer review
# --------------------------------------------------------------------------- #
def make_panel(title: str) -> Image.Image:
    panel = Image.new("RGB", (960, 720), (17, 15, 13))
    d = ImageDraw.Draw(panel)
    d.text((16, 12), title, font=font(FONT_BOLD, 14.0), fill=(232, 220, 200))
    return panel


def build_collages(renders: dict[str, np.ndarray]) -> list[Path]:
    def as_img(arr: np.ndarray) -> Image.Image:
        return Image.fromarray(arr.astype(np.uint8), "RGB")

    # Collage 1: 4 full panels + 3x fuzz-word crops.
    W, H = 960, 720
    pad, gutter, label_h = 20, 16, 28
    sheet_w = 2 * W + 2 * pad + gutter
    crop_w, crop_h, zoom = 135, 115, 3
    crop_px_w, crop_px_h = crop_w * zoom, crop_h * zoom
    strip_label_h = 26
    sheet_h = 34 + 2 * (H + label_h + pad) + crop_px_h + strip_label_h + pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (17, 15, 13))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 10),
           "TENEBRAE 5C - 2-pair reactive plates (BOIL -> boil_v2, ECLIPSE -> skull) + 3x FUZZ MODE word highlight",
           font=font(FONT_BOLD, 15.0), fill=(232, 220, 200))
    panels = [
        ("BOIL only - base pedal_boil.jpg (BOIL / SUB / FOLD all use this plate)", as_img(renders["boil_base"])),
        ("BOIL only - loud peak: boil_v2 cracked helmet fades in over pedal_boil.jpg", as_img(renders["boil_peak"])),
        ("CLANK + BOIL - base pedal_eclipse.jpg", as_img(renders["eclipse_base"])),
        ("CLANK + BOIL - loud peak: pedal_skull.jpg fades in over pedal_eclipse.jpg", as_img(renders["eclipse_peak"])),
    ]
    for i, (label, img) in enumerate(panels):
        col, row = i % 2, i // 2
        x = pad + col * (W + gutter)
        y = 34 + row * (H + label_h + pad)
        sheet.paste(img, (x, y))
        d.rectangle([x, y, x + W - 1, y + H - 1], outline=(74, 61, 43))
        d.text((x + 6, y + H + 4), label, font=font(FONT_REG, 12.0), fill=(196, 182, 155))
    strip_y = 34 + 2 * (H + label_h + pad)
    total_crop_w = 3 * crop_px_w + 2 * gutter
    cx0 = (sheet_w - total_crop_w) // 2
    crop_box = (665, 315, 665 + crop_w, 315 + crop_h)
    for i, label in enumerate(("BOIL active", "SUB active", "FOLD active")):
        crop = as_img(renders[f"fuzz{i}"]).crop(crop_box)
        zoomed = crop.resize((crop_px_w, crop_px_h), Image.NEAREST)
        x = cx0 + i * (crop_px_w + gutter)
        sheet.paste(zoomed, (x, strip_y))
        d.rectangle([x, strip_y, x + crop_px_w - 1, strip_y + crop_px_h - 1], outline=(74, 61, 43))
        d.text((x + 4, strip_y + crop_px_h + 4),
               f"FUZZ MODE = {label} (3x crop: active glow, inactive darkness)",
               font=font(FONT_BOLD, 12.0), fill=(232, 220, 200))
    p1 = PLOTS / "ui_5c_2pair_and_fuzz_words.png"
    sheet.save(p1, optimize=True)

    # Collage 2: Tab IV and Tab V with feathered spotlight and new Tab V buttons.
    sheet2_h = 34 + H + label_h + pad
    sheet2 = Image.new("RGB", (sheet_w, sheet2_h), (17, 15, 13))
    d2 = ImageDraw.Draw(sheet2)
    d2.text((pad, 10),
            "TENEBRAE 5C - feathered Spotlight (Tab IV vs Tab V) + STACK ORDER rows and Momentary / Latch",
            font=font(FONT_BOLD, 15.0), fill=(232, 220, 200))
    panels2 = [
        ("Tab IV - REGISTER BRAIN (soft spotlights TIGHT / CLANK / BOIL / CORE, no label band)",
         as_img(renders["t4mock"])),
        ("Tab V - AMP & MIDI (spotlights PUSH / CORE; Clank -> Boil, Boil -> Clank, Parallel; Momentary / Latch)",
         as_img(renders["t5mock"])),
    ]
    for i, (label, img) in enumerate(panels2):
        x = pad + i * (W + gutter)
        y = 34
        sheet2.paste(img, (x, y))
        d2.rectangle([x, y, x + W - 1, y + H - 1], outline=(74, 61, 43))
        d2.text((x + 6, y + H + 4), label, font=font(FONT_REG, 12.0), fill=(196, 182, 155))
    p2 = PLOTS / "ui_5c_spotlight_and_tab5.png"
    sheet2.save(p2, optimize=True)
    return [p1, p2]


def main() -> None:
    gates: dict[str, bool] = {}
    metrics: dict = {}

    dg, dm = dsp_gates()
    gates.update(dg)
    metrics["dsp"] = dm

    sg, sm = source_gates()
    gates.update(sg)
    metrics["source"] = sm

    ok, am = assets_gate()
    gates["assets_budget_le_5p0_mib"] = ok
    metrics["assets"] = am

    ok, gm = geometry_gate()
    gates["advanced_layout_geometry_5c"] = ok
    metrics["geometry"] = gm

    rg, rm, _ = renders_gate()
    gates.update(rg)
    metrics["renders_gate"] = rm

    passed = sum(1 for v in gates.values() if v)
    report = {
        "schema": "tenebrae.iter5c.validation/1",
        "phase": "C",
        "gates": gates,
        "gate_count": len(gates),
        "gates_passed": passed,
        "pass": passed == len(gates),
        "metrics": metrics,
    }
    (PLOTS / "validation_iter_5c.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for name, value in gates.items():
        print(f"[{'PASS' if value else 'FAIL'}] {name}")
        if not value:
            if name == "advanced_layout_geometry_5c":
                print("   failures:", metrics["geometry"]["failures"][:10])
            elif name == "ui_self_test_all":
                print("   self-test false:",
                      {k: v for k, v in metrics["renders_gate"]["self_test"].items() if v is False})
            elif name == "utf8_source_audit_zero":
                print("   utf8:", metrics["source"]["utf8_violations"][:5])
    print(f"gates {passed}/{len(gates)}, assets {metrics['assets']['total_mib']} MiB")
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
