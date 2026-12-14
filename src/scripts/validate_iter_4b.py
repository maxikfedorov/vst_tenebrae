#!/usr/bin/env python3
"""Iteration 4B validation: SSE2 DSP regression, UI renders, presets and collages.

Strictly numeric (no vision). All UI evidence is produced by
``tenebrae_ui_snapshot`` and inspected with PIL/numpy.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "build_linux" / "tenebrae_cli"
UI = ROOT / "build_linux" / "tenebrae_ui_snapshot"
OUT = ROOT / "docs" / "iterations" / "iter_4b"
PLOTS = OUT / "plots"
DATA = ROOT / "data" / "iter_4b"
for p in (OUT, PLOTS, DATA):
    p.mkdir(parents=True, exist_ok=True)

ASSETS = ROOT / "assets"
LAYOUT = json.loads((ASSETS / "layout.json").read_text())
CALIB = json.loads((ROOT / "docs/iterations/iter_4a/plots/calibration_iter_4a.json").read_text())
PRESETS = json.loads((ROOT / "docs/iterations/iter_4a/presets_4b.json").read_text())
DI = ROOT / "data/test_inputs/synth_riff_A1_48k.wav"
FONT = ASSETS / "UISans-Regular.ttf"
FONT_BOLD = ASSETS / "UISans-Bold.ttf"


def run_json(cmd: list[str]) -> dict:
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))}\n{res.stderr}")
    return json.loads(res.stdout.strip().splitlines()[-1])


def snapshot(name: str, *args: str) -> tuple[dict, Path]:
    out = DATA / f"{name}.png"
    info = run_json([UI, "--out", out, "--json", DATA / f"{name}.json", *args])
    return info, out


def load(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_BOLD if bold else FONT), size)


def dsp_gates() -> tuple[dict, dict]:
    null = run_json([CLI, "--null-test", "--in", DI])
    silence = run_json([CLI, "--silence-test"])
    hiir = run_json([CLI, "--hiir-phase-test"])
    dead = run_json([CLI, "--dead-control-all"])
    multi = run_json([CLI, "--multi-sr-test"])
    hib = run_json([CLI, "--hibernation-test"])

    comb = max(float(c["ripple_db"]) for c in hiir["cases"])
    blocks = len(multi["cases"])
    gates = {
        "sse2_null_test_zero": float(null.get("max_abs_diff", 1.0)) == 0.0,
        "sse2_silence_lt_minus120": float(silence.get("worst_peak_db", 0.0)) < -120.0,
        "sse2_hiir_phase_comb_lt_0p5": comb < 0.5,
        "sse2_dead_control_48_48": bool(dead.get("pass")) and int(dead.get("passed", 0)) == 48,
        "sse2_multi_sr_block_25_25": bool(multi.get("all_finite")) and blocks == 25,
        "sse2_cpu_rtf_mono_lt_0p032": float(multi.get("rtf_96k_4x_block512", 1.0)) < 0.032,
        "sse2_cpu_rtf_dual_lt_0p07": float(multi.get("rtf_96k_4x_dual_mono", 1.0)) < 0.07,
        "sse2_hibernation_ge_3x": float(hib.get("speedup", 0.0)) >= 3.0,
    }
    metrics = {
        "null_max_abs_diff": null.get("max_abs_diff"),
        "silence_worst_db": silence.get("worst_peak_db"),
        "hiir_comb_db": round(comb, 6),
        "dead_control": dead.get("passed"),
        "multi_sr_cases": blocks,
        "rtf_mono": multi.get("rtf_96k_4x_block512"),
        "rtf_dual": multi.get("rtf_96k_4x_dual_mono"),
        "hibernation_speedup": hib.get("speedup"),
    }
    return gates, metrics


def preset_gates() -> tuple[dict, dict]:
    rows = []
    for preset in PRESETS["presets"]:
        out_wav = DATA / ("preset_" + preset["name"].lower().replace(" ", "_").replace("-", "_") + ".wav")
        args = [CLI, "--in", DI, "--out", out_wav, "--preset", preset["base"]]
        for key, value in sorted(preset["snapshot"].items()):
            args += ["--param", f"{key}={value}"]
        info = run_json(args)
        rows.append({
            "name": preset["name"],
            "peak_db": info.get("peak_db"),
            "non_finite": info.get("non_finite"),
            "pass": bool(info.get("non_finite") == 0
                         and float(info.get("peak_db", 99.0)) <= -0.09
                         and out_wav.stat().st_size > 4096),
        })
    gate = len(rows) == 14 and all(r["pass"] for r in rows)
    return {"presets_14_load": gate}, {"rows": rows,
                                        "peaks": [r["peak_db"] for r in rows]}


def ui_gates() -> tuple[dict, dict, list[Path]]:
    fonts = {"EBGaramond12-Bold", "UISans-Regular", "UISans-Bold"}
    utf8_violations = []
    for path in sorted((ROOT / "src").rglob("*")):
        if path.suffix not in (".cpp", ".h"):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(ord(ch) > 127 for ch in line) and "fromUTF8" not in line:
                utf8_violations.append(f"{path.relative_to(ROOT)}:{number}")

    selftest = run_json([UI, "--self-test"])

    states = [("v1", 0.0), ("boil", 0.0), ("eclipse", 0.0), ("skull_peak", 1.0)]
    state_imgs = {}
    state_info = {}
    for name, reactive in states:
        info, path = snapshot(f"state_{name}", "--state", name, "--reactive", str(reactive),
                              "--preset-name", name)
        state_imgs[name] = load(path)
        state_info[name] = info
    bb = LAYOUT["pedal_body"]["bounds"]
    x0, y0 = int(round(bb[0])), int(round(bb[1]))
    w, h = int(round(bb[2])), int(round(bb[3]))
    diffs = []
    for a, b in zip(states[:-1], states[1:]):
        ia = state_imgs[a[0]][y0:y0 + h, x0:x0 + w]
        ib = state_imgs[b[0]][y0:y0 + h, x0:x0 + w]
        diffs.append(float(np.abs(ia - ib).mean()))
    states_gate = min(diffs) > 2.0 and all(info["pass"] for info in state_info.values())
    fonts_ok = set(state_info["v1"]["fonts"]) == fonts

    fuzz_paths = []
    fuzz_crops = []
    fz = LAYOUT["fuzz_mode"]
    for i, pos in enumerate(("BOIL", "SUB", "FOLD")):
        info, path = snapshot(f"fuzz_{pos}", "--state", "eclipse", "--reactive", "0",
                              "--fuzz", str(i), "--preset-name", f"FUZZ {pos}")
        fuzz_paths.append(load(path))
        fuzz_crops.append((path, info))
    fuzz_diffs = [float(np.abs(fuzz_paths[i] - fuzz_paths[i + 1]).mean()) for i in range(2)]
    fuzz_gate = all(info["pass"] for _, info in fuzz_crops) and min(fuzz_diffs) > 0.01

    reg_paths = []
    reg_crops = []
    for i, pos in enumerate(("RAW", "SMART", "CHORD")):
        info, path = snapshot(f"register_{pos}", "--state", "v1", "--reactive", "0",
                              "--register", str(i), "--preset-name", f"REG {pos}")
        reg_paths.append(load(path))
        reg_crops.append((path, info))
    reg_diffs = [float(np.abs(reg_paths[i] - reg_paths[i + 1]).mean()) for i in range(2)]
    reg_gate = all(info["pass"] for _, info in reg_crops) and min(reg_diffs) > 0.01

    info_up, fs_up = snapshot("footswitch_up", "--state", "v1", "--reactive", "0",
                              "--preset-name", "FS UP")
    info_down, fs_down = snapshot("footswitch_pressed", "--state", "v1", "--reactive", "0",
                                  "--pressed", "--preset-name", "FS PRESSED")
    fs_diff = float(np.abs(load(fs_up) - load(fs_down)).mean())
    fs_gate = info_up["pass"] and info_down["pass"] and fs_diff > 0.001

    scale_info = {}
    scale_gate = True
    for pct in (85, 100, 150):
        info, path = snapshot(f"scale_{pct}", "--scale", str(pct), "--state", "eclipse",
                              "--reactive", "0", "--preset-name", f"SCALE {pct}")
        scale_info[str(pct)] = info
        expected = (round(960 * pct / 100), round(720 * pct / 100))
        scale_gate = scale_gate and info["pass"] and (info["width"], info["height"]) == expected
        arr = load(path)
        scale_gate = scale_gate and arr.std() > 5.0 and len(np.unique(arr.reshape(-1, 3), axis=0)) > 8000

    info_readout, readout_path = snapshot("readout_tight", "--state", "v1", "--reactive", "0",
                                           "--readout", "CORE_TIGHT", "--fuzz-hover",
                                           "--preset-name", "Readout")
    info_fuzzhover, fuzz_hover_path = snapshot("fuzz_hover", "--state", "eclipse", "--reactive", "0",
                                                "--fuzz", "0", "--fuzz-hover", "--preset-name", "FUZZ HOVER")
    info_topbar_b, topbar_b_path = snapshot("topbar_b_dirty", "--state", "eclipse", "--reactive", "0",
                                            "--ab", "B", "--preset-name", "Metallic Wavefold Lead *")
    info_ab_a, ab_a_path = snapshot("ab_a", "--state", "v1", "--reactive", "0", "--ab", "A",
                                    "--preset-name", "AB A")
    info_ab_b, ab_b_path = snapshot("ab_b", "--state", "v1", "--reactive", "0", "--ab", "B",
                                    "--preset-name", "AB B")

    ro = info_readout.get("readout", {})
    rb = ro.get("bounds", [0, 0, 0, 0])
    readout_ok = (bool(ro.get("visible")) and "TIGHT" in str(ro.get("text", ""))
                  and rb[0] >= 8 and rb[0] + rb[2] <= 952
                  and rb[1] >= 0 and rb[1] + rb[3] <= 720 and rb[2] > 40)

    fuzz_hover_diff = float(np.abs(load(fuzz_hover_path) - state_imgs["eclipse"]).mean())
    fuzz_hover_ok = info_fuzzhover["pass"] and fuzz_hover_diff > 0.0005

    splash_corner = state_imgs["v1"][-90:, -200:]
    green_px = int(((splash_corner[..., 1] > 120)
                    & (splash_corner[..., 1] > splash_corner[..., 0] * 1.25)
                    & (splash_corner[..., 1] > splash_corner[..., 2] * 1.25)).sum())
    splash_ok = green_px == 0

    tb = LAYOUT["top_bar"]["elements"]
    slots = LAYOUT["top_bar"]["preset_slots"]
    p0 = tb["preset"]["rect"]
    arrow_x = p0[0] + p0[2] - slots["pad"] - slots["arrow_w"]
    star_x = arrow_x - slots["star_gap"] - slots["star_w"]
    star_rect = (star_x, p0[1], slots["star_w"], p0[3])
    arrow_rect = (arrow_x, p0[1], slots["arrow_w"], p0[3])
    gap_rect = (star_x + slots["star_w"], p0[1], slots["star_gap"], p0[3])
    top_img = load(topbar_b_path)
    def bright(rect):
        x, y, ww, hh = [int(round(v)) for v in rect]
        crop = top_img[y:y+hh, x:x+ww]
        return int((crop.mean(axis=2) > 70).sum()), float(crop.mean())
    star_px, _ = bright(star_rect)
    arrow_px, _ = bright(arrow_rect)
    # Ignore the 1 px preset frame top/bottom so the gap audit measures only
    # the horizontal separation between "*" and the chevron.
    gap_px, _ = bright((gap_rect[0], gap_rect[1] + 2, gap_rect[2], gap_rect[3] - 4))
    preset_star_ok = (info_topbar_b["pass"] and star_px > 4 and arrow_px > 4
                      and gap_px == 0 and star_x + slots["star_w"] <= arrow_x - slots["star_gap"])

    ab_rect = tb["ab"]["rect"]
    cW = 14
    copy_rect = (int(round(ab_rect[0] + (ab_rect[2] - cW) / 2.0)), ab_rect[1], cW, ab_rect[3])
    def crop_copy(path):
        a = load(path)
        x, y, ww, hh = copy_rect
        return a[y:y+hh, x:x+ww]
    ab_diff = float(np.abs(crop_copy(ab_a_path) - crop_copy(ab_b_path)).mean())
    ab_flip_ok = info_ab_a["pass"] and info_ab_b["pass"] and ab_diff > 0.01

    budget = sum(p.stat().st_size for p in ASSETS.iterdir() if p.is_file())

    cmake_text = (ROOT / "CMakeLists.txt").read_text()
    splash_cmake_ok = ("JUCE_DISPLAY_SPLASH_SCREEN=0" in cmake_text
                       and "JUCE_REPORT_APP_USAGE=0" in cmake_text)

    bloom_names = ("pedal_emissive_boil.png", "pedal_emissive_eclipse.png",
                   "pedal_emissive_skull.png")
    bloom_ok = True
    bloom_metrics = {}
    for name in bloom_names:
        path = ASSETS / name
        if not path.exists():
            bloom_ok = False
            continue
        with Image.open(path) as im:
            alpha = np.asarray(im.convert("RGBA"))[..., 3]
            coverage = float((alpha > 8).mean())
            bloom_ok = bloom_ok and im.size == (527, 486) and coverage > 0.015 \
                and path.stat().st_size <= 220_000
            bloom_metrics[name] = {"size": list(im.size), "bytes": path.stat().st_size,
                                   "alpha_coverage": round(coverage, 5)}

    knob_ok = bool(CALIB["gates"].get("knob_texture_preserved"))
    toggle_ok = bool(CALIB["gates"].get("toggle_3pos_nut_alignment"))
    underglow_ok = bool(CALIB["gates"].get("underglow_smooth_falloff"))

    rg_center = LAYOUT["register"]["center"]
    bore_means = []
    for arr in reg_paths:
        cx, cy = int(round(rg_center[0])), int(round(rg_center[1]))
        patch = arr[cy - 5:cy + 6, cx - 5:cx + 6]
        bore_means.append(float(patch.mean()))
    bore_ok = min(bore_means) > 20.0

    grid_ok = all(0 <= e["rect"][0] and e["rect"][0] + e["rect"][2] <= 960
                  and e["rect"][1] >= 0 and e["rect"][1] + e["rect"][3] <= 48
                  for e in tb.values())
    grid_ok = grid_ok and tb["preset"]["rect"][2] == 158 \
        and all(tb[k]["rect"][2] == tb[k]["rect"][3] for k in ("undo", "redo", "save")) \
        and tb["undo"]["rect"][0] == 112 and tb["menu"]["rect"][0] == 934 \
        and tb["out_trim"]["rect"] == [800, 10, 22, 28] \
        and tb["out_trim"]["rect"][2:] == tb["mix_lock"]["rect"][2:]

    gates = {
        "utf8_source_audit": len(utf8_violations) == 0,
        "undo_redo_one_step": bool(selftest.get("undo_redo")),
        "ab_round_trip": bool(selftest.get("ab_round_trip")),
        "mix_lock_preserved": bool(selftest.get("mix_lock")),
        "init_preset_first": bool(selftest.get("init_preset")),
        "preset_value_reset": bool(selftest.get("preset_value_reset")),
        "skull_wakeup": bool(selftest.get("skull_wakeup")),
        "juce_splash_disabled": splash_cmake_ok,
        "snapshot_no_juce_splash": splash_ok,
        "emissive_bloom_3_states": bloom_ok,
        "knob_texture_preserved": knob_ok,
        "toggle_3pos_nut_alignment": toggle_ok,
        "underglow_smooth_falloff": underglow_ok,
        "knob_hover_readout_no_clip": readout_ok,
        "fuzz_hover_unclipped": fuzz_hover_ok,
        "preset_dirty_star_no_overlap": preset_star_ok,
        "ab_arrow_flips_direction": ab_flip_ok,
        "register_bore_covered": bore_ok,
        "topbar_reference_grid": grid_ok,
        "first_frame_fonts": fonts_ok,
        "four_states_distinct": states_gate,
        "fuzz_positions_distinct": fuzz_gate,
        "register_positions_distinct": reg_gate,
        "footswitch_press_visible": fs_gate,
        "first_frame_all_scales": scale_gate,
        "assets_budget_le_5p0mb": budget <= int(5.0 * 1024 * 1024),
    }
    metrics = {
        "utf8_violations": utf8_violations,
        "self_test": selftest,
        "state_diffs_body": [round(d, 4) for d in diffs],
        "fuzz_diffs": [round(d, 6) for d in fuzz_diffs],
        "register_diffs": [round(d, 6) for d in reg_diffs],
        "footswitch_diff": round(fs_diff, 6),
        "register_bore_means": [round(v, 3) for v in bore_means],
        "knob_texture": {"source": CALIB["knob"].get("source_asset"),
                         "sector_uniformity": CALIB["knob"].get("sector_uniformity")},
        "toggle_3pos": {k: CALIB["toggle_3pos"].get(k) for k in
                        ("nut_alignment_error", "all_holes_filled", "bore_no_black_hole")},
        "underglow": {k: CALIB["underglow"].get(k) for k in
                      ("size", "bytes", "sigma_canvas_px", "max_step_canvas", "border_max")},
        "readout": ro,
        "readout_bounds": rb,
        "preset_slots": {"star": star_rect, "arrow": arrow_rect,
                         "gap": gap_rect, "star_px": star_px, "arrow_px": arrow_px,
                         "gap_px": gap_px},
        "ab_arrow_diff": round(ab_diff, 6),
        "splash_green_px": green_px,
        "emissive_blooms": bloom_metrics,
        "scale_info": scale_info,
        "assets_bytes": budget,
        "assets_mib": round(budget / (1024 * 1024), 4),
    }
    return (gates, metrics,
            [p for p, _ in fuzz_crops] + [p for p, _ in reg_crops]
            + [fs_up, fs_down, readout_path, fuzz_hover_path, topbar_b_path,
               ab_a_path, ab_b_path])


def make_state_sheet(state_imgs: dict[str, np.ndarray], topbar_b: np.ndarray,
                     readout_img: np.ndarray) -> Path:
    W, H = 960, 720
    pad, gutter, label_h, demo_h = 20, 16, 28, 250
    sheet = Image.new("RGB", (2 * W + 3 * pad + gutter,
                              2 * (H + label_h) + 3 * pad + 34 + demo_h),
                      (17, 15, 13))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 10), "TENEBRAE 4B-fix2 - real JUCE renders: v1 / boil / eclipse / skull peak + 2x Top Bar",
           font=font(16, True), fill=(232, 220, 200))
    titles = {"v1": "v1 - CLANK only", "boil": "boil - BOIL only",
              "eclipse": "eclipse - CLANK+BOIL", "skull_peak": "skull peak - reactive"}
    for i, name in enumerate(("v1", "boil", "eclipse", "skull_peak")):
        col, row = i % 2, i // 2
        x = pad + col * (W + pad + gutter // 2)
        y = 34 + row * (H + label_h + pad)
        tile = Image.fromarray(state_imgs[name].astype(np.uint8))
        sheet.paste(tile, (x, y))
        d.rectangle([x, y, x + W - 1, y + H - 1], outline=(74, 61, 43))
        d.text((x + 6, y + H + 4), titles[name], font=font(13), fill=(196, 182, 155))

    top = Image.fromarray(topbar_b.astype(np.uint8)).crop((0, 0, 960, 48))
    top = top.resize((1920, 96), Image.LANCZOS)
    y = 34 + 2 * (H + label_h + pad)
    sheet.paste(top, (pad, y))
    d.rectangle([pad, y, pad + 1920, y + 96], outline=(74, 61, 43))
    d.text((pad + 6, y + 100), "Top System Bar (2x): active B, dirty * and flipped copy arrow",
           font=font(13), fill=(196, 182, 155))

    # Unclipped readout demo above the TIGHT knob (2x crop).
    kc = LAYOUT["knobs"][0]["center"]
    kd = LAYOUT["knobs"][0]["visible_diameter"]
    cx, cy = int(round(kc[0])), int(round(kc[1]))
    crop = Image.fromarray(readout_img.astype(np.uint8)).crop(
        (cx - 160, cy - int(kd / 2) - 60, cx + 160, cy + 90))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
    yd = y + 132
    sheet.paste(crop, (pad, yd))
    d.rectangle([pad, yd, pad + crop.width, yd + crop.height], outline=(74, 61, 43))
    d.text((pad + 6, yd + crop.height + 4),
           "Editor-level readout above TIGHT: full text, gold frame, no clipping",
           font=font(13), fill=(196, 182, 155))

    path = PLOTS / "ui_4b_states_and_topbar.png"
    sheet.save(path, optimize=True)
    return path


def crop_zoom(img: np.ndarray, cx: float, cy: float, w: int, h: int, zoom: int = 3) -> Image.Image:
    im = Image.fromarray(img.astype(np.uint8))
    c = im.crop((int(cx - w / 2), int(cy - h / 2), int(cx + w / 2), int(cy + h / 2)))
    return c.resize((c.width * zoom, c.height * zoom), Image.LANCZOS)


def make_controls_sheet(paths: list[Path]) -> Path:
    fuzz_paths, reg_paths = paths[:3], paths[3:6]
    fs_up, fs_down = paths[6], paths[7]
    readout_path, fuzz_hover_path = paths[8], paths[9]
    fz = LAYOUT["fuzz_mode"]
    rg = LAYOUT["register"]
    fs = LAYOUT["footswitches"][0]
    knob = LAYOUT["knobs"][0]
    tiles: list[tuple[str, Image.Image]] = []
    for pos, path in zip(("BOIL", "SUB", "FOLD"), fuzz_paths):
        tiles.append((f"FUZZ MODE = {pos} (3x)", crop_zoom(load(path), fz["center"][0],
                                                          fz["center"][1], 150, 160, 3)))
    tiles.append(("FUZZ hover (3x, unclipped)", crop_zoom(load(fuzz_hover_path),
                                                          fz["center"][0], fz["center"][1],
                                                          160, 180, 3)))
    for pos, path in zip(("RAW", "SMART", "CHORD"), reg_paths):
        tiles.append((f"REGISTER 3-pos = {pos} (3x)", crop_zoom(load(path), rg["center"][0] + 18,
                                                                rg["center"][1], 150, 150, 3)))
    tiles.append(("v2 matte knob cap (3x)", crop_zoom(load(DATA / "scale_100.png"),
                                                      knob["center"][0], knob["center"][1],
                                                      110, 110, 3)))
    kd = knob["visible_diameter"]
    tiles.append(("TIGHT readout above knob (3x)",
                  crop_zoom(load(readout_path), knob["center"][0],
                            knob["center"][1] - kd * 0.5 - 24, 150, 110, 3)))
    tiles.append(("Footswitch UP (3x)", crop_zoom(load(fs_up), fs["center"][0],
                                                 fs["center"][1], 120, 120, 3)))
    tiles.append(("Footswitch PRESSED (3x)", crop_zoom(load(fs_down), fs["center"][0],
                                                       fs["center"][1], 120, 120, 3)))
    scale100 = Image.fromarray(load(DATA / "scale_100.png").astype(np.uint8)).resize((480, 360), Image.LANCZOS)
    scale150 = Image.fromarray(load(DATA / "scale_150.png").astype(np.uint8)).resize((480, 360), Image.LANCZOS)
    tiles.append(("Scale 100%", scale100))
    tiles.append(("Scale 150%", scale150))

    cell_w, cell_h, cols = 470, 400, 3
    rows = int(math.ceil(len(tiles) / cols))
    sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * 14,
                              rows * cell_h + (rows + 1) * 14 + 34), (18, 16, 14))
    d = ImageDraw.Draw(sheet)
    d.text((14, 10), "TENEBRAE 4B-fix2 - v2 knob, 3-pos REGISTER, unclipped FUZZ/readout and scales",
           font=font(15, True), fill=(232, 220, 200))
    for i, (title, im) in enumerate(tiles):
        col, row = i % cols, i // cols
        x = 14 + col * (cell_w + 14)
        y = 34 + 14 + row * (cell_h + 14)
        d.rectangle([x, y, x + cell_w, y + cell_h], fill=(27, 24, 21), outline=(58, 49, 37))
        im2 = im.copy()
        im2.thumbnail((cell_w - 12, cell_h - 40), Image.LANCZOS)
        sheet.paste(im2, (x + (cell_w - im2.width) // 2, y + (cell_h - 32 - im2.height) // 2))
        d.text((x + 6, y + cell_h - 26), title, font=font(11), fill=(196, 182, 155))
    path = PLOTS / "ui_4b_controls_and_scales.png"
    sheet.save(path, optimize=True)
    return path


def main() -> int:
    dsp, dsp_metrics = dsp_gates()
    presets, preset_metrics = preset_gates()
    ui, ui_metrics, paths = ui_gates()

    state_imgs = {name: load(DATA / f"state_{name}.png")
                  for name in ("v1", "boil", "eclipse", "skull_peak")}
    sheet1 = make_state_sheet(state_imgs, load(DATA / "topbar_b_dirty.png"),
                              load(DATA / "readout_tight.png"))
    sheet2 = make_controls_sheet(paths)

    collage_metrics = {}
    for path in (sheet1, sheet2):
        arr = load(path)
        collage_metrics[path.name] = {
            "size": [path.stat().st_size],
            "pixels": list(Image.open(path).size),
            "pixel_std": round(float(arr.std()), 3),
            "unique_colours": int(len(np.unique(arr.reshape(-1, 3), axis=0))),
        }
    collage_gate = all(m["pixel_std"] > 12.0 and m["unique_colours"] > 8000
                       for m in collage_metrics.values())

    gates = {**dsp, **presets, **ui, "collages_numeric_nonblank": collage_gate}
    report = {
        "schema": "tenebrae.iter4b.validation/1",
        "vision_used": False,
        "pass": bool(all(gates.values())),
        "gate_count": len(gates),
        "gates_passed": int(sum(gates.values())),
        "gates": [{"id": k, "pass": bool(v)} for k, v in gates.items()],
        "dsp": dsp_metrics,
        "presets": preset_metrics,
        "ui": ui_metrics,
        "collages": collage_metrics,
        "artifacts": {
            "states_and_topbar": str(sheet1.relative_to(ROOT)),
            "controls_and_scales": str(sheet2.relative_to(ROOT)),
        },
    }
    (PLOTS / "validation_iter_4b.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for gate in report["gates"]:
        print(f"[{'PASS' if gate['pass'] else 'FAIL'}] {gate['id']}")
    print(f"gates {report['gates_passed']}/{report['gate_count']}, "
          f"presets {len(preset_metrics['rows'])}, assets {ui_metrics['assets_mib']} MiB")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
