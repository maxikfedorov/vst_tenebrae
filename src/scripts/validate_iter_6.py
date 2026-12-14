#!/usr/bin/env python3
"""Iteration 6 final release validation for TENEBRAE v1.0.0.

Strictly numeric (no vision). Checks:
  * full DSP regression (Null, Silence, HIIR, Dead-Control, Multi-SR, CPU,
    Hibernation, stack order, 14 factory presets, RMS B1/B3 vs A1, NAM smoke);
  * final UI (sequenced Spotlight, no dark band y=294..304, 36/36 Advanced,
    MIDI round-trip, User presets, UTF-8, splash, modal loops, 5.0 MiB budget);
  * release artefacts (README links, GPLv3, 7-layer DIB ICO, 24-bit BI_RGB BMP,
    NSIS 0 warnings, Setup.exe, Portable.zip, SHA256SUMS, Windows binary
    exports/imports/.rsrc/deploy MD5, 0 broken README images);
  * final visual-check contact sheet.

Run:
    .venv/bin/python src/scripts/validate_iter_6.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import subprocess
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
CLI = ROOT / "build_linux" / "tenebrae_cli"
UI = ROOT / "build_linux" / "tenebrae_ui_snapshot"
OUT = ROOT / "docs" / "iterations" / "iter_6"
PLOTS = OUT / "plots"
DATA = ROOT / "data" / "iter_6"
DIST = ROOT / "dist"
DI = ROOT / "data" / "test_inputs" / "synth_riff_A1_48k.wav"
PRESETS = json.loads((ROOT / "docs/iterations/iter_4a/presets_4b.json").read_text())
LAYOUT = json.loads((ASSETS / "layout.json").read_text())
ADV = json.loads((ASSETS / "advanced_layout.json").read_text())
MEDIA_JSON = PLOTS / "prepare_release_media.json"
VERSION = "1.0.0"
for p in (PLOTS, DATA):
    p.mkdir(parents=True, exist_ok=True)


def run(cmd: list, env_extra: dict | None = None, cwd: Path | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.update({"JUCE_DISPLAY_SPLASH_SCREEN": "0", "JUCE_REPORT_APP_USAGE": "0"})
    if env_extra:
        env.update(env_extra)
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          env=env, cwd=str(cwd) if cwd else None)


def run_json(cmd: list) -> dict:
    res = run(cmd)
    if res.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))}\n{res.stdout}\n{res.stderr}")
    return json.loads(res.stdout.strip().splitlines()[-1])


def snapshot(name: str, *args: str) -> tuple[dict, np.ndarray]:
    out = DATA / f"{name}.png"
    info = run_json([UI, "--out", out, "--json", DATA / f"{name}.json", *args])
    arr = np.asarray(Image.open(out).convert("RGB"), dtype=np.float64)
    return info, arr


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# --------------------------------------------------------------------------- #
# DSP
# --------------------------------------------------------------------------- #
def dsp_gates() -> tuple[dict, dict]:
    import soundfile as sf
    null = run_json([CLI, "--null-test", "--in", DI])
    silence = run_json([CLI, "--silence-test"])
    hiir = run_json([CLI, "--hiir-phase-test"])
    dead = run_json([CLI, "--dead-control-all"])
    multi = run_json([CLI, "--multi-sr-test"])
    hib = run_json([CLI, "--hibernation-test"])
    stack = run_json([CLI, "--stack-order-test", "--in", DI])
    zdf = run_json([CLI, "--zdf-parity-test"])
    tight = run_json([CLI, "--tight-sweep-test"])
    comb = max(float(c["ripple_db"]) for c in hiir["cases"])

    preset_rows = []
    for i, preset in enumerate(PRESETS["presets"]):
        out = DATA / f"preset_{i:02d}.wav"
        args = [CLI, "--in", DI, "--out", out, "--preset", preset["base"]]
        for key, value in sorted(preset["snapshot"].items()):
            args += ["--param", f"{key}={value}"]
        info = run_json(args)
        preset_rows.append({"name": preset["name"], "peak_db": info.get("peak_db"),
                            "non_finite": info.get("non_finite"),
                            "pass": bool(info.get("non_finite") == 0
                                         and float(info.get("peak_db", 99.0)) <= -0.09
                                         and out.stat().st_size > 4096)})
    presets_ok = len(preset_rows) == 14 and all(r["pass"] for r in preset_rows)

    rms_rows = {}
    for label, preset in (("A1", "A1"), ("B1", "B1"), ("B3", "B3")):
        out = DATA / f"rms_{label}.wav"
        run_json([CLI, "--in", DI, "--out", out, "--preset", preset])
        x, sr = sf.read(out, always_2d=False)
        x = np.asarray(x, dtype=np.float64)
        if x.ndim > 1:
            x = x.mean(axis=1)
        rms_rows[label] = round(20.0 * float(np.log10(max(float(np.sqrt(np.mean(x * x))), 1e-12))), 3)
    rms_delta_b1 = round(rms_rows["B1"] - rms_rows["A1"], 3)
    rms_delta_b3 = round(rms_rows["B3"] - rms_rows["A1"], 3)

    # Pole B unity trim toggle: OFF must remove the static attenuation.
    trim_rows = {}
    for preset in ("B1", "B2", "B3"):
        vals = {}
        for flag in ("1", "0"):
            out = DATA / f"trim_{preset}_{flag}.wav"
            info = run_json([CLI, "--in", DI, "--out", out, "--preset", preset,
                             "--trim", flag])
            x, sr = sf.read(out, always_2d=False)
            x = np.asarray(x, dtype=np.float64)
            if x.ndim > 1:
                x = x.mean(axis=1)
            vals[flag] = {
                "peak_db": info.get("peak_db"),
                "non_finite": info.get("non_finite"),
                "rms_db": round(20.0 * float(np.log10(max(float(np.sqrt(np.mean(x * x))), 1e-12))), 4),
            }
        trim_rows[preset] = {
            "on": vals["1"], "off": vals["0"],
            "rms_gain_off_vs_on_db": round(vals["0"]["rms_db"] - vals["1"]["rms_db"], 4),
            "pass": bool(vals["0"]["rms_db"] > vals["1"]["rms_db"] + 0.5
                         and vals["0"]["non_finite"] == 0
                         and float(vals["0"]["peak_db"]) <= -0.09),
        }
    trim_dsp_ok = all(r["pass"] for r in trim_rows.values())

    media = json.loads(MEDIA_JSON.read_text(encoding="utf-8"))
    nam = media["dsp_measurements"]["nam"]
    nam_ok = True
    nam_rows = []
    for preset in ("B1", "B3"):
        for family in ("5150_6505", "Diezel", "Marshall", "JCM800"):
            row = nam.get(preset, {}).get(family, {})
            ok = (row.get("status") == "OK" and int(row.get("non_finite", -1)) == 0
                  and float(row.get("ood_fraction", 1.0)) <= 0.15)
            nam_ok = nam_ok and ok
            nam_rows.append({"preset": preset, "family": family, **row, "pass": ok})

    gates = {
        "dsp_null_zero": float(null.get("max_abs_diff", 1.0)) == 0.0,
        "dsp_silence_lt_minus120": float(silence.get("worst_peak_db", 0.0)) < -120.0,
        "dsp_hiir_phase_lt_0p5": comb < 0.5,
        "dsp_dead_control_48_48": bool(dead.get("pass")) and int(dead.get("passed", 0)) == 48,
        "dsp_multi_sr_25_25": bool(multi.get("all_finite")) and len(multi["cases"]) == 25,
        "dsp_cpu_rtf_mono_lt_0p032": float(multi.get("rtf_96k_4x_block512", 1.0)) < 0.032,
        "dsp_cpu_rtf_dual_lt_0p07": float(multi.get("rtf_96k_4x_dual_mono", 1.0)) < 0.07,
        "dsp_hibernation_ge_3x": float(hib.get("speedup", 0.0)) >= 3.0,
        "dsp_stack_order_spread_le_1db": bool(stack.get("pass"))
        and float(stack.get("spread_db", 9.0)) <= 1.0,
        "dsp_presets_14_finite_headroom": presets_ok,
        "dsp_nam_smoke_4_amps": nam_ok,
        "dsp_zdf_tight_parity": bool(zdf.get("curves")) and bool(tight.get("pass")),
        "dsp_poleB_trim_toggle_removes_attenuation": trim_dsp_ok,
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
        "stack_order_rms_dbfs": stack.get("rms_dbfs"),
        "stack_spread_db": stack.get("spread_db"),
        "rms_compare_dbfs": rms_rows,
        "rms_delta_b1_vs_a1_db": rms_delta_b1,
        "rms_delta_b3_vs_a1_db": rms_delta_b3,
        "poleB_trim_toggle": trim_rows,
        "presets": preset_rows,
        "nam": nam_rows,
    }
    return gates, metrics


# --------------------------------------------------------------------------- #
# Source / UI
# --------------------------------------------------------------------------- #
def source_gates() -> tuple[dict, dict]:
    utf8 = []
    for path in sorted((ROOT / "src").rglob("*")):
        if path.suffix not in (".cpp", ".h"):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(ord(ch) > 127 for ch in line) and "fromUTF8" not in line:
                utf8.append(f"{path.relative_to(ROOT)}:{number}")
    cmake = (ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    editor = (ROOT / "src/processor/plugin_editor.cpp").read_text(encoding="utf-8")
    drawer = (ROOT / "src/ui/advanced_drawer.cpp").read_text(encoding="utf-8")
    spotlight = (ROOT / "src/ui/spotlight_overlay.cpp").read_text(encoding="utf-8")
    boil = (ROOT / "src/dsp/boil_stage.h").read_text(encoding="utf-8")
    snapshot = (ROOT / "src/cli/tenebrae_ui_snapshot.cpp").read_text(encoding="utf-8")
    adv_src = (ROOT / "src/ui/advanced_layout.cpp").read_text(encoding="utf-8")
    modal_blocks = re.findall(r"target_compile_definitions\((\S+)(.*?)\)", cmake, re.S)
    modal_targets = [name for name, body in modal_blocks if "JUCE_MODAL_LOOPS_PERMITTED" in body]
    no_modal = (cmake.count("JUCE_MODAL_LOOPS_PERMITTED=1") == 1
                and modal_targets == ["tenebrae_ui_snapshot"])
    no_avx = "-march=x86-64-v3" not in cmake and "-mavx" not in cmake
    version_ok = (f"project(Tenebrae VERSION {VERSION}" in cmake
                  and f"v{VERSION}" in ADV["about"]["elements"]["version"]["text"]
                  and f"v{VERSION}" in snapshot)
    no_shadow_src = ("top_shadow" not in ADV
                     and "fillRect(0.0f, (294.0f +" not in editor)
    boil_trim_ok = all(s in boil for s in (
        "poleBTrimDb", "? 4.5 :", "? 2.5 : 7.5", "unityTrim",
        "gainLin_ = detail::exp10Db(gainDb_ - b_ * poleBTrimDb)"))
    engine_h = (ROOT / "src/dsp/tenebrae_engine.h").read_text(encoding="utf-8")
    proc_h = (ROOT / "src/processor/plugin_processor.h").read_text(encoding="utf-8")
    proc_cpp = (ROOT / "src/processor/plugin_processor.cpp").read_text(encoding="utf-8")
    topbar = (ROOT / "src/ui/top_system_bar.cpp").read_text(encoding="utf-8")
    trim_toggle_ok = all(x in engine_h for x in (
        "std::atomic<bool> poleBUnityTrim_", "setPoleBUnityTrimEnabled"))
    trim_toggle_ok = trim_toggle_ok and '"poleBUnityTrim"' in proc_cpp
    trim_toggle_ok = trim_toggle_ok and "isPoleBUnityTrimEnabled" in proc_h
    trim_toggle_ok = trim_toggle_ok and all(x in topbar for x in (
        "0xFFF0C76E", "0xFF7A6E5C", "icon_trim.png", "setPoleBUnityTrimEnabled",
        '"out_trim"'))
    sequence_src_ok = all(s in editor for s in ("OpeningSlide", "OpeningFade", "ClosingFade",
                                                "ClosingSlide", "fadeTo(0.0f, 240)",
                                                "fadeTo(1.0f, 300)")) and "suppressHeavyFx" not in editor
    gates = {
        "source_utf8_zero": len(utf8) == 0,
        "source_version_1_0_0": version_ok,
        "source_sse2_no_avx_modal_loops": no_avx and no_modal,
        "source_juce_splash_disabled": "JUCE_DISPLAY_SPLASH_SCREEN=0" in cmake
        and "JUCE_REPORT_APP_USAGE=0" in cmake,
        "source_no_drawer_top_shadow": no_shadow_src,
        "source_boil_static_unity_trim": boil_trim_ok,
        "source_trim_toggle_contract": trim_toggle_ok,
        "source_sequenced_spotlight": sequence_src_ok,
    }
    metrics = {"utf8_violations": utf8, "modal_targets": modal_targets,
               "about_version": ADV["about"]["elements"]["version"]["text"],
               "advanced_layout_bytes": (ASSETS / "advanced_layout.json").stat().st_size}
    return gates, metrics


def ui_gates() -> tuple[dict, dict]:
    selftest = run_json([UI, "--self-test"])
    midi = run_json([UI, "--midi-self-test"])
    required_true = [
        "undo_redo", "ab_round_trip", "mix_lock", "poleB_trim_ok",
        "poleB_trim_default_on", "poleB_trim_toggle_off", "poleB_trim_survives_preset",
        "poleB_trim_state_roundtrip", "skull_wakeup", "init_preset",
        "preset_value_reset", "advanced_controls_ok", "drawer_timer_sleep",
        "drawer_slide_buffered", "drawer_slide_unbuffered_after", "drawer_slide_buffer_ok",
        "drawer_sequence_open_slide_then_fade", "drawer_sequence_close_fade_then_slide",
        "brain_timer_sleep", "midi_learn", "midi_snapshot", "midi_apvts",
        "midi_state_roundtrip", "midi_channel_filter", "midi_48_params",
        "timer_slept", "timer_woke", "user_preset_saved", "user_preset_in_user_menu",
        "user_preset_loaded", "user_preset_factory_intact", "user_preset_cleaned",
    ]
    self_ok = bool(selftest.get("pass")) and all(bool(selftest.get(k)) for k in required_true)
    self_ok = self_ok and selftest.get("advanced_controls_passed") == 36
    self_ok = self_ok and selftest.get("advanced_controls_total") == 36
    self_ok = self_ok and selftest.get("drawer_controls") == 36
    midi_ok = bool(midi.get("pass")) and midi.get("cc_for_tight") == 20

    base_info, base = snapshot("base")
    t3_info, t3 = snapshot("t3", "--drawer-tab", "2", "--drawer-fuzz-mode", "0")
    t4_info, t4 = snapshot("t4", "--drawer-tab", "3", "--brain-mock")
    t1_info, t1 = snapshot("t1", "--drawer-tab", "0")
    eclipse_info, eclipse = snapshot("eclipse", "--state", "eclipse", "--reactive", "1")

    # No dark horizontal shadow band at y=294..303 (only soft Spotlight veil).
    sp = ADV["spotlight"]
    veil_rgb = np.array(hex_rgb(sp["colour"]), dtype=np.float64)
    alpha = float(sp["alpha"])
    pred = base[294:304, 0:80] * (1.0 - alpha) + veil_rgb[None, None, :] * alpha
    band_err = float(np.abs(t1[294:304, 0:80] - pred).max())
    band_err_250 = float(np.abs(t1[250:290, 0:80]
                                - (base[250:290, 0:80] * (1.0 - alpha)
                                   + veil_rgb[None, None, :] * alpha)).max())
    tab_diffs = {
        "t1_vs_t3": float(np.abs(t1[48:304] - t3[48:304]).mean()),
        "t3_vs_t4": float(np.abs(t3[48:304] - t4[48:304]).mean()),
    }
    eclipse_diff = float(np.abs(eclipse[90:680, 160:600]
                                - base[90:680, 160:600]).mean())
    splash_green = int(((t1[-90:, -200:, 1] > 120)
                        & (t1[-90:, -200:, 1] > t1[-90:, -200:, 0] * 1.25)
                        & (t1[-90:, -200:, 1] > t1[-90:, -200:, 2] * 1.25)).sum())
    about_version_ok = f"v{VERSION}" in ADV["about"]["elements"]["version"]["text"]
    status_ok = "TENEBRAE v1.0.0" in t1_info.get("status_utf8", "")
    trim_on_info, trim_on = snapshot("trim_on", "--trim", "1")
    trim_off_info, trim_off = snapshot("trim_off", "--trim", "0")
    tr = LAYOUT["top_bar"]["elements"]["out_trim"]["rect"]
    tx, ty, tw, th = [int(round(v)) for v in tr]
    crop_on = trim_on[ty:ty + th, tx:tx + tw]
    crop_off = trim_off[ty:ty + th, tx:tx + tw]
    trim_render_diff = float(np.abs(crop_on - crop_off).mean())
    # Gold ON icon has stronger red/green balance than muted OFF.
    on_rgb = crop_on.reshape(-1, 3)
    off_rgb = crop_off.reshape(-1, 3)
    on_bright = on_rgb[on_rgb.mean(axis=1) > 70].mean(axis=0) if (on_rgb.mean(axis=1) > 70).any() else np.zeros(3)
    off_bright = off_rgb[off_rgb.mean(axis=1) > 60].mean(axis=0) if (off_rgb.mean(axis=1) > 60).any() else np.zeros(3)
    trim_rect_ok = (tr == [800, 10, 22, 28]
                    and tr[2:] == LAYOUT["top_bar"]["elements"]["mix_lock"]["rect"][2:])
    trim_render_ok = (trim_rect_ok and trim_render_diff > 2.0
                      and bool(trim_on_info.get("poleB_unity_trim")) is True
                      and bool(trim_off_info.get("poleB_unity_trim")) is False
                      and float(on_bright[0] - on_bright[2]) > float(off_bright[0] - off_bright[2]) + 20.0)

    gates = {
        "ui_self_test_36_of_36_all": self_ok,
        "ui_midi_cc_roundtrip": midi_ok,
        "ui_sequenced_drawer_spotlight": bool(
            selftest.get("drawer_sequence_open_slide_then_fade")
            and selftest.get("drawer_sequence_close_fade_then_slide")),
        "ui_drawer_no_dark_band_294_304": band_err < 3.0,
        "ui_spotlight_changes_tabs": min(tab_diffs.values()) > 0.75,
        "ui_eclipse_reactive_plate": eclipse_diff > 2.0 and eclipse_info.get("editor_state") == "eclipse",
        "ui_no_juce_splash": splash_green == 0,
        "ui_version_1_0_0_about_status": about_version_ok and status_ok,
        "ui_trim_toggle_button_render": trim_render_ok,
    }
    metrics = {
        "self_test": selftest,
        "midi": midi,
        "band_error_294_304": round(band_err, 3),
        "band_error_250_290": round(band_err_250, 3),
        "tab_diffs": {k: round(v, 3) for k, v in tab_diffs.items()},
        "eclipse_body_diff": round(eclipse_diff, 3),
        "splash_green_px": splash_green,
        "status_utf8": t1_info.get("status_utf8"),
        "trim_toggle_render": {
            "rect": tr, "diff": round(trim_render_diff, 3),
            "on_bright_rgb": [round(float(v), 2) for v in on_bright],
            "off_bright_rgb": [round(float(v), 2) for v in off_bright],
            "rect_ok": trim_rect_ok,
        },
    }
    return gates, metrics


# --------------------------------------------------------------------------- #
# Assets, README, licence
# --------------------------------------------------------------------------- #
def assets_gate() -> tuple[dict, dict]:
    total = sum(p.stat().st_size for p in ASSETS.iterdir() if p.is_file())
    limit = 5.0 * 1024 * 1024
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r'(?:src="|\]\()([^"\)]+)', readme)
    img_links = [l for l in links if l.startswith("docs/")]
    broken = []
    for rel in sorted(set(img_links)):
        p = ROOT / rel
        if not p.exists():
            broken.append(rel)
            continue
        if rel.startswith("docs/images/"):
            try:
                with Image.open(p) as im:
                    im.load()
                    if im.width < 8 or im.height < 8:
                        broken.append(rel)
            except Exception:
                broken.append(rel)
    required_images = [
        "docs/images/hero_banner.webp", "docs/images/brand_crest.png",
        "docs/images/plate_dual_pole.webp", "docs/images/ui_front_clank.webp",
        "docs/images/ui_front_eclipse.webp", "docs/images/ui_advanced_register.webp",
        "docs/images/pedal_showcase.webp", "docs/images/plate_anatomy_macro.webp",
        "docs/images/dsp_benchmarks_v1.webp", "docs/images/studio_rig.webp",
    ]
    readme_ok = (all(p in readme for p in required_images)
                 and "v1.0.0" in readme and "v0.5.5" not in readme
                 and len(broken) == 0)
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    license_ok = ("GNU GENERAL PUBLIC LICENSE" in license_text
                  and "Version 3, 29 June 2007" in license_text
                  and "TERMS AND CONDITIONS" in license_text
                  and len(license_text) > 30000)
    media = json.loads(MEDIA_JSON.read_text(encoding="utf-8"))
    media_ok = (bool(media.get("pass")) and media["showcase"]["pass"]
                and media["ui"]["pass"] and media["dsp_benchmarks"]["pass"]
                and media["release_banner"]["pass"]
                and all(not v["committed"] for v in media["video"].values()))
    ui_sizes_ok = all(
        Image.open(ROOT / media["ui"][k]["path"]).size == (1440, 1080)
        for k in ("ui_front_clank", "ui_front_eclipse", "ui_advanced_register"))
    tb = LAYOUT["top_bar"]["elements"]
    layout_trim_ok = ("out_trim" in tb
                      and tb["out_trim"]["rect"] == [800, 10, 22, 28]
                      and tb["out_trim"]["rect"][2:] == tb["mix_lock"]["rect"][2:]
                      and tb["preset"]["rect"][2] == 158
                      and (ASSETS / "icon_trim.png").exists())
    gates = {
        "assets_budget_le_5p0_mib": total <= limit,
        "assets_trim_button_geometry": layout_trim_ok,
        "readme_images_no_broken_links": readme_ok,
        "license_gplv3_full": license_ok,
        "release_media_pipeline_pass": media_ok and ui_sizes_ok,
    }
    metrics = {
        "assets_total_bytes": total,
        "assets_total_mib": round(total / (1024 * 1024), 4),
        "readme_image_links": sorted(set(img_links)),
        "readme_broken_links": broken,
        "license_bytes": len(license_text.encode("utf-8")),
        "media_gates": media.get("gates"),
        "video_metadata": media.get("video"),
    }
    return gates, metrics


# --------------------------------------------------------------------------- #
# Release artefacts
# --------------------------------------------------------------------------- #
def parse_ico(path: Path) -> dict:
    raw = path.read_bytes()
    reserved, typ, count = struct.unpack("<HHH", raw[:6])
    layers = []
    ok = reserved == 0 and typ == 1 and count == 7
    for i in range(count):
        wb, hb, colors, res, planes, bits, length, off = struct.unpack(
            "<BBBBHHII", raw[6 + 16 * i:22 + 16 * i])
        width = 256 if wb == 0 else wb
        height = 256 if hb == 0 else hb
        bi_size, bi_w, bi_h, bi_planes, bi_bits, bi_comp = struct.unpack(
            "<IiiHHI", raw[off:off + 20])
        png_inside = raw[off:off + 8] == b"\x89PNG\r\n\x1a\n"
        layer_ok = (bi_size == 40 and bi_w == width and bi_h == height * 2
                    and bi_planes == 1 and bi_bits == 32 and bi_comp == 0
                    and not png_inside)
        ok = ok and layer_ok
        layers.append({"size": width, "bits": bi_bits, "compression": bi_comp,
                       "png_inside": png_inside, "pass": bool(layer_ok)})
    return {"count": count, "layers": layers, "pass": bool(ok),
            "sizes": [l["size"] for l in layers]}


def parse_bmp(path: Path, width: int, height: int) -> dict:
    raw = path.read_bytes()
    sig, file_size, r1, r2, off = struct.unpack("<2sIHHI", raw[:14])
    size, bw, bh, planes, bits, comp, size_image = struct.unpack("<IiiHHII", raw[14:38])
    stride = (width * 3 + 3) & ~3
    ok = (sig == b"BM" and size == 40 and bw == width and bh == height
          and planes == 1 and bits == 24 and comp == 0 and size_image == stride * height)
    return {"sig": sig.decode("ascii", "replace"), "size": [bw, bh], "bits": bits,
            "compression": comp, "bytes": path.stat().st_size, "pass": bool(ok)}


def release_gates() -> tuple[dict, dict]:
    media = json.loads(MEDIA_JSON.read_text(encoding="utf-8"))
    ico = parse_ico(ROOT / "installer/assets/tenebrae.ico")
    bmp_w = parse_bmp(ROOT / "installer/assets/nsis_wizard.bmp", 164, 314)
    bmp_h = parse_bmp(ROOT / "installer/assets/nsis_header.bmp", 150, 57)
    nsi = (ROOT / "installer/tenebrae.nsi").read_text(encoding="utf-8")
    nsi_ok = all(s in nsi for s in (
        '!include "MUI2.nsh"', "Unicode true", "RequestExecutionLevel admin",
        "SetRegView 64", "tenebrae.ico", "nsis_wizard.bmp", "nsis_header.bmp",
        'File /r "${SRC_VST3}\\*.*"', 'RMDir /r "${VST3_DIR}"', "WriteUninstaller"))
    nsis_log = ROOT / ".temp" / "release_nsis.log"
    log_text = nsis_log.read_text(encoding="utf-8", errors="replace") if nsis_log.exists() else ""
    nsis_warnings = len(re.findall(r"(?i)warning", log_text))

    setup = DIST / f"Tenebrae_v{VERSION}_Windows_x64_Setup.exe"
    portable = DIST / f"Tenebrae_v{VERSION}_Windows_x64_Portable.zip"
    sums = DIST / "SHA256SUMS.txt"
    dist_ok = setup.exists() and portable.exists() and sums.exists()
    checksum_res = run(["sha256sum", "-c", "SHA256SUMS.txt"], cwd=DIST) if sums.exists() else None
    checksum_ok = bool(checksum_res and checksum_res.returncode == 0)
    sums_text = sums.read_text(encoding="utf-8") if sums.exists() else ""
    portable_ok = False
    zip_names = []
    if portable.exists():
        with zipfile.ZipFile(portable) as zf:
            zip_names = zf.namelist()
        portable_ok = (any(n.endswith("Tenebrae.vst3") for n in zip_names)
                       and "Tenebrae.exe" in zip_names
                       and "README.txt" in zip_names and "LICENSE" in zip_names)

    build_win = ROOT / "build_win"
    vst = build_win / "Tenebrae_artefacts/Release/VST3/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3"
    exe = build_win / "Tenebrae_artefacts/Release/Standalone/Tenebrae.exe"
    objdump = "x86_64-w64-mingw32-objdump"
    vst_bytes = vst.read_bytes() if vst.exists() else b""
    exe_bytes = exe.read_bytes() if exe.exists() else b""
    vst_stripped = b".debug" not in vst_bytes[:0]  # section check below is authoritative
    p_vst = run([objdump, "-p", vst]).stdout if vst.exists() else ""
    imports = re.findall(r"DLL Name: (\S+)", p_vst)
    mingw_dlls = [d for d in imports if any(k in d.lower() for k in (
        "libgcc", "libstdc", "libwinpthread"))]
    exports = re.findall(r"\[\s*\d+\] (ExitDll|GetPluginFactory|InitDll)", p_vst)
    h_vst = run([objdump, "-h", vst]).stdout if vst.exists() else ""
    h_exe = run([objdump, "-h", exe]).stdout if exe.exists() else ""
    vst_debug = sum(1 for line in h_vst.splitlines() if ".debug" in line)
    rsrc_present = ".rsrc" in h_exe
    pe_ok = (vst.exists() and exe.exists() and not mingw_dlls
             and sorted(exports) == ["ExitDll", "GetPluginFactory", "InitDll"]
             and vst_debug == 0 and rsrc_present)

    deploy_ok = False
    deploy_md5 = ""
    deployed = Path("/mnt/c/Program Files/Common Files/VST3/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3")
    if vst.exists() and deployed.exists():
        deploy_md5 = md5_file(deployed)
        deploy_ok = deploy_md5 == md5_file(vst)
    per_user_dups = [p for p in Path("/mnt/c/Users").glob(
        "*/AppData/Local/Programs/Common/VST3/Tenebrae.vst3") if p.exists()] \
        if Path("/mnt/c/Users").exists() else []

    gates = {
        "release_ico_7_dib_layers": ico["pass"] and ico["sizes"] == [16, 24, 32, 48, 64, 128, 256],
        "release_nsis_bmps_24bit_bi_rgb": bmp_w["pass"] and bmp_h["pass"],
        "release_nsis_script_contract": nsi_ok,
        "release_nsis_zero_warnings": nsis_warnings == 0,
        "release_dist_artifacts_present": dist_ok and portable_ok and checksum_ok,
        "release_win_binaries_exports_rsrc": pe_ok,
        "release_win_deploy_md5_match": deploy_ok and len(per_user_dups) == 0,
        "release_media_graph_banner_valid": bool(media["dsp_benchmarks"]["pass"]
                                                 and media["release_banner"]["pass"]),
    }
    metrics = {
        "ico": ico,
        "bmp_wizard": bmp_w,
        "bmp_header": bmp_h,
        "nsis_warnings": nsis_warnings,
        "dist": {
            "setup": {"path": str(setup.relative_to(ROOT)),
                      "bytes": setup.stat().st_size if setup.exists() else 0,
                      "sha256": sha256_file(setup) if setup.exists() else None},
            "portable": {"path": str(portable.relative_to(ROOT)),
                         "bytes": portable.stat().st_size if portable.exists() else 0,
                         "sha256": sha256_file(portable) if portable.exists() else None,
                         "entries": zip_names},
            "sha256sums": sums_text.strip().splitlines(),
        },
        "windows": {
            "vst3_bytes": vst.stat().st_size if vst.exists() else 0,
            "vst3_md5": md5_file(vst) if vst.exists() else None,
            "exe_bytes": exe.stat().st_size if exe.exists() else 0,
            "exe_md5": md5_file(exe) if exe.exists() else None,
            "mingw_dll_dependencies": mingw_dlls,
            "exports": sorted(exports),
            "vst_debug_sections": vst_debug,
            "exe_rsrc_section": rsrc_present,
            "deploy_md5": deploy_md5,
            "deploy_match": deploy_ok,
            "per_user_duplicates": [str(p) for p in per_user_dups],
        },
    }
    return gates, metrics


# --------------------------------------------------------------------------- #
# Visual-check contact sheet
# --------------------------------------------------------------------------- #
def build_visual_check() -> dict:
    font_b = ASSETS / "UISans-Bold.ttf"
    font_r = ASSETS / "UISans-Regular.ttf"

    def add_label(draw, x, y, text):
        draw.text((x, y), text, font=ImageFont.truetype(str(font_b), 18),
                  fill=(232, 220, 200))

    banner = Image.open(ROOT / "docs/images/releases/release_v1_0_0_banner.webp").convert("RGB")
    banner = banner.resize((960, 480), Image.Resampling.LANCZOS)
    shots = []
    for name, label in (("ui_front_clank", "UI 150% - CLANK / Loathe Clank"),
                        ("ui_front_eclipse", "UI 150% - CLANK + BOIL eclipse peak"),
                        ("ui_advanced_register", "Advanced IV REGISTER - live brain monitor")):
        im = Image.open(ROOT / "docs/images" / f"{name}.webp").convert("RGB")
        shots.append((label, im.resize((720, 540), Image.Resampling.LANCZOS)))
    graph = Image.open(ROOT / "docs/images/dsp_benchmarks_v1.webp").convert("RGB")
    gw = 960
    gh = int(round(graph.height * gw / graph.width))
    graph = graph.resize((gw, gh), Image.Resampling.LANCZOS)

    pad = 18
    top_h = 34 + 480 + 28
    row_h = 28 + 540
    bottom_h = 34 + gh + 18
    W = max(960 + 2 * pad, 3 * 720 + 4 * pad)
    H = top_h + row_h + bottom_h
    sheet = Image.new("RGB", (W, H), (17, 15, 13))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 8), "TENEBRAE v1.0.0 - release visual check (banner, live UI, DSP benchmarks)",
           font=ImageFont.truetype(str(font_b), 20), fill=(232, 220, 200))
    x = pad
    y = 34
    sheet.paste(banner, (x, y))
    add_label(d, x, y + 480 + 4, "GitHub Release banner v1.0.0 (1600x800)")
    x += 960 + pad
    meta = json.loads((PLOTS / "validation_iter_6.json").read_text())["metrics"]["release"]["dist"]
    lines = [
        "TENEBRAE v1.0.0 - Windows x64",
        f"Setup.exe: {meta['setup']['bytes']} bytes",
        f"SHA256 {meta['setup']['sha256'][:32]}...",
        f"Portable.zip: {meta['portable']['bytes']} bytes",
        f"SHA256 {meta['portable']['sha256'][:32]}...",
        "GPLv3 - Max Fedorov (FEDOROV Audio)",
    ]
    for i, line in enumerate(lines):
        d.text((x + 4, y + 20 + i * 34), line, font=ImageFont.truetype(str(font_r), 17),
               fill=(216, 184, 120) if i == 0 else (200, 188, 170))
    y += 480 + 28
    for i, (label, im) in enumerate(shots):
        sx = pad + i * (720 + pad)
        sheet.paste(im, (sx, y))
        add_label(d, sx, y + 540 + 4, label)
    y += row_h + 2
    sheet.paste(graph, (pad, y))
    add_label(d, pad, y + gh + 4, "DSP benchmarks v1 - real measurements")
    out = PLOTS / "release_v1_0_0_visual_check.png"
    sheet.save(out, optimize=True)
    arr = np.asarray(sheet.convert("RGB"), dtype=np.float64)
    uniq = len(np.unique(arr.reshape(-1, 3).astype(np.uint8), axis=0))
    return {"path": str(out.relative_to(ROOT)), "size": list(sheet.size),
            "bytes": out.stat().st_size, "pixel_std": round(float(arr.std()), 3),
            "unique_colours": uniq,
            "pass": bool(arr.std() > 10.0 and uniq > 5000)}


def main() -> int:
    all_gates: dict[str, bool] = {}
    metrics: dict = {}

    dg, dm = dsp_gates()
    all_gates.update(dg); metrics["dsp"] = dm
    sg, sm = source_gates()
    all_gates.update(sg); metrics["source"] = sm
    ug, um = ui_gates()
    all_gates.update(ug); metrics["ui"] = um
    ag, am = assets_gate()
    all_gates.update(ag); metrics["assets"] = am
    rg, rm = release_gates()
    all_gates.update(rg); metrics["release"] = rm

    report = {"generated_by": "src/scripts/validate_iter_6.py", "version": VERSION,
              "gates": all_gates, "metrics": metrics}
    # Write early so the contact-sheet metadata block can read the release table.
    tmp = {"metrics": metrics}
    (PLOTS / "validation_iter_6.json").write_text(json.dumps(tmp, indent=2, ensure_ascii=False) + "\n",
                                                 encoding="utf-8")
    vc = build_visual_check()
    all_gates["release_visual_check_sheet"] = vc["pass"]
    metrics["visual_check"] = vc
    report["gates"] = all_gates
    report["metrics"] = metrics
    report["gate_count"] = len(all_gates)
    report["gates_passed"] = sum(1 for v in all_gates.values() if v)
    report["pass"] = all(all_gates.values())
    (PLOTS / "validation_iter_6.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                                 encoding="utf-8")
    for name, ok in all_gates.items():
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    print(f"gates {report['gates_passed']}/{report['gate_count']}, "
          f"assets {metrics['assets']['assets_total_mib']} MiB")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
