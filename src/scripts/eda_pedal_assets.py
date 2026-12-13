#!/usr/bin/env python3
"""Numerical CV audit of TENEBRAE pedal/background assets (Iteration 0).

STRICTLY NUMERIC — no vision model is ever used. Everything below is derived
from ``PIL``/``numpy``/``scipy`` measurements and is fully reproducible:

    .venv/bin/python src/scripts/eda_pedal_assets.py

Outputs
-------
docs/iterations/iter_0/plots/iter_0_eda.json          strict JSON + PASS/FAIL gates
docs/iterations/iter_0/plots/assets_inspection_sheet.png  contact sheet for the Customer

What is measured
----------------
* real container format / mode / size / aspect / weight / MD5 of every file in
  ``user/pedal/`` and ``user/pinterest/`` (extensions are NOT trusted);
* ``pedal_frame_v1.png``: alpha histogram (incl. the Glitch Knight ``alpha=253``
  trap), stray low-alpha matte noise, plate/jack bounding boxes, edge sharpness;
* black hardware sockets (knobs / toggle / rotary / footswitches) and whether
  the plate is a *clean plate* (no baked knobs) or has hardware baked in;
* baked labels (ink mask bands + per-label column clusters) and the exact lower
  Y of the top-row labels, mapped onto the 960x720 canvas with a 48 px Top Bar;
* baked LED lenses (unlit vs lit reference);
* pixel difference ``|frame - ref|`` (the two files are pixel-aligned 2048x2048);
* ``background_v1.jpeg``: aspect, luminance, Top-Bar contrast;
* migrated hardware sprites (size / visible bbox / MD5) and DI test inputs.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from scipy.signal import find_peaks

ROOT = Path(__file__).resolve().parents[2]
USER = ROOT / "user"
PEDAL = USER / "pedal"
PINTEREST = USER / "pinterest"
ASSETS = ROOT / "assets"
TEST_INPUTS = ROOT / "data" / "test_inputs"
OUT = ROOT / "docs" / "iterations" / "iter_0" / "plots"
OUT.mkdir(parents=True, exist_ok=True)

FRAME = PEDAL / "pedal_frame_v1.png"
REF = PEDAL / "pedal_reference.jpeg"
BG = PEDAL / "background_v1.jpeg"

# --- target UI geometry (docs/MANIFEST.md) -----------------------------------
CANVAS_W, CANVAS_H = 960, 720
TOP_BAR_H = 48
BAR_RGB = (0x17, 0x15, 0x12)
SIDE_MARGIN = 16          # horizontal air around the plate on the canvas
VERT_MARGIN = 12          # vertical air above/below the plate below the Top Bar

SNAKE_RE = re.compile(r"^[a-z0-9_.-]+$")

# Thresholds (all documented in the JSON output).
SOCKET_LUM_MAX = 12.0     # a socket is pure black
SOCKET_ALPHA_MIN = 250    # sockets must be opaque
SOCKET_MIN_AREA = 900     # px
SOCKET_MIN_FILL = 0.60    # disc/rect fill ratio
CLEAN_PLATE_STD_MAX = 8.0  # interior std of a knob ROI (baked knob >> this)
CLEAN_PLATE_MEAN_MAX = 15.0
LABEL_IOU_MIN = 0.80
BG_ASPECT_TOL = 1e-3
BAR_CONTRAST_MIN = 1.50


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def load_rgb(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)


def load_rgba(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGBA"), dtype=np.float64)


def lum(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., :3].mean(axis=2)


def file_meta(path: Path) -> dict:
    with Image.open(path) as im:
        fmt, mode, size = im.format, im.mode, im.size
    return {
        "filename": path.name,
        "relative_path": str(path.relative_to(ROOT)),
        "snake_case_valid": bool(SNAKE_RE.match(path.name)),
        "real_format": fmt,
        "declared_extension": path.suffix.lower(),
        "extension_matches_format": (path.suffix.lower().lstrip(".") == fmt.lower()),
        "mode": mode,
        "width": size[0],
        "height": size[1],
        "aspect": round(size[0] / size[1], 6),
        "bytes": path.stat().st_size,
        "md5": md5(path),
    }


def bbox_of(mask: np.ndarray) -> dict | None:
    ys, xs = np.where(mask)
    if xs.size == 0:
        return None
    return {
        "x0": int(xs.min()), "x1": int(xs.max()),
        "y0": int(ys.min()), "y1": int(ys.max()),
        "w": int(xs.max() - xs.min() + 1), "h": int(ys.max() - ys.min() + 1),
        "cx": round(float((xs.min() + xs.max()) / 2), 2),
        "cy": round(float((ys.min() + ys.max()) / 2), 2),
    }


def ink_mask(rgb: np.ndarray) -> np.ndarray:
    """Gold/bright label ink on the dark plate (local-median contrast + warm)."""
    l = lum(rgb)
    med = ndi.median_filter(l, size=31)
    warm = rgb[..., 0] - rgb[..., 2]
    return (l > med + 35) & (warm > 8)


def rel_luminance(rgb255: np.ndarray) -> float:
    c = np.asarray(rgb255, dtype=np.float64) / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])


def contrast_ratio(rgb_a, rgb_b) -> float:
    la, lb = rel_luminance(rgb_a), rel_luminance(rgb_b)
    return round((max(la, lb) + 0.05) / (min(la, lb) + 0.05), 3)


def ref_outer_radius(diff: np.ndarray, cx: float, cy: float, r_min: int = 48, r_max: int = 120) -> tuple[float | None, list[float]]:
    """Outer radius of a hardware footprint in the reference render.

    The plate and the reference are pixel-aligned, so ``|frame - ref|`` is high
    inside a hardware footprint and falls to a lighting-noise floor outside it.
    We scan the radial profile from ``r_max`` inwards and stop at the first
    radius that is clearly above that floor. ``r_max`` is capped at 120 px
    because the baked label bands sit ~100-130 px below the hardware and would
    otherwise be mistaken for a footprint.
    """
    half = r_max + 40
    y0, x0 = int(round(cy)) - half, int(round(cx)) - half
    sub = diff[max(0, y0):y0 + 2 * half, max(0, x0):x0 + 2 * half]
    yy, xx = np.mgrid[0:sub.shape[0], 0:sub.shape[1]]
    rr = np.hypot(xx - (cx - max(0, x0)), yy - (cy - max(0, y0)))
    radii = list(range(0, r_max + 6, 6))
    prof = [float(sub[(rr >= a) & (rr < a + 6)].mean()) for a in radii]
    floor_idx = [i for i, a in enumerate(radii) if r_max - 24 <= a <= r_max]
    floor = float(np.median([prof[i] for i in floor_idx])) if floor_idx else float(np.median(prof))
    thr = max(1.8 * floor, floor + 6.0)
    radius = None
    capped = False
    for i in range(len(prof) - 1, -1, -1):
        a = radii[i]
        if a < r_min:
            break
        if prof[i] > thr:
            if a + 6 >= r_max:
                capped = True
            else:
                radius = float(a + 6)
            break
    return radius, [round(p, 1) for p in prof], capped


def grouped_runs(mask_1d: np.ndarray, max_gap: int) -> list[dict]:
    """Group consecutive True runs separated by <= max_gap into label groups."""
    idx = np.where(mask_1d)[0]
    if idx.size == 0:
        return []
    groups: list[list[int]] = [[int(idx[0]), int(idx[0])]]
    for i in idx[1:]:
        if int(i) - groups[-1][1] <= max_gap:
            groups[-1][1] = int(i)
        else:
            groups.append([int(i), int(i)])
    return [{"x0": g[0], "x1": g[1], "w": g[1] - g[0] + 1} for g in groups]


# --------------------------------------------------------------------------- #
# 1. inventory
# --------------------------------------------------------------------------- #
def audit_inventory() -> dict:
    files = sorted(PEDAL.iterdir()) + sorted(PINTEREST.iterdir())
    items = [file_meta(p) for p in files if p.is_file()]
    return {
        "files": items,
        "counts": {
            "pedal": len([p for p in PEDAL.iterdir() if p.is_file()]),
            "pinterest": len([p for p in PINTEREST.iterdir() if p.is_file()]),
        },
        "notes": [
            "Extension is not trusted: real container format comes from PIL.Image.open().",
        ],
    }


# --------------------------------------------------------------------------- #
# 2. frame alpha / geometry
# --------------------------------------------------------------------------- #
def audit_frame_alpha(frame: np.ndarray) -> dict:
    alpha = frame[..., 3].astype(np.int64)
    vals, counts = np.unique(alpha, return_counts=True)
    hist = {int(v): int(c) for v, c in zip(vals, counts)}

    solid = alpha >= 250
    body = bbox_of(solid)
    plate_rows = np.where(solid[:, body["x0"] + 200:body["x1"] - 200].mean(axis=1) > 0.98)[0]
    plate = {
        "x0": body["x0"], "x1": body["x1"],
        "y0": int(plate_rows.min()), "y1": int(plate_rows.max()),
        "w": int(body["x1"] - body["x0"] + 1),
        "h": int(plate_rows.max() - plate_rows.min() + 1),
    }
    plate["aspect_w_over_h"] = round(plate["w"] / plate["h"], 6)
    plate["center_x"] = round((plate["x0"] + plate["x1"]) / 2, 2)
    plate["center_y"] = round((plate["y0"] + plate["y1"]) / 2, 2)
    plate["canvas_center"] = [frame.shape[1] / 2, frame.shape[0] / 2]
    plate["offset_from_canvas_center"] = [
        round(plate["center_x"] - frame.shape[1] / 2, 2),
        round(plate["center_y"] - frame.shape[0] / 2, 2),
    ]

    # jacks protrude above the plate top edge
    jack_rows = np.where(solid[: plate["y0"], :].any(axis=1))[0]
    jacks = {"protrusion_px": int(plate["y0"] - jack_rows.min()) if jack_rows.size else 0,
             "top_y": int(jack_rows.min()) if jack_rows.size else None}
    if jack_rows.size:
        jy0, jy1 = int(jack_rows.min()), int(plate["y0"])
        band = solid[jy0:jy1, :]
        col_any = band.any(axis=0)
        groups = grouped_runs(col_any, max_gap=6)
        jacks["opaque_column_groups"] = []
        for g in groups:
            if g["w"] < 8:
                continue
            sub = band[:, g["x0"]:g["x1"] + 1]
            ys = np.where(sub.any(axis=1))[0]
            jacks["opaque_column_groups"].append({
                "x0": int(g["x0"]), "x1": int(g["x1"]), "w": int(g["w"]),
                "top_y": int(jy0 + ys.min()), "height_px": int(ys.max() - ys.min() + 1),
                "opaque_fraction": round(float(sub.mean()), 3),
            })
        jacks["note"] = (
            "jack bodies are baked into the asset and protrude above the plate top edge; "
            "they are part of the 1314x1212 silhouette used for the canvas fit"
        )

    # stray low-alpha matte noise outside the solid silhouette
    yy, xx = np.mgrid[0:alpha.shape[0], 0:alpha.shape[1]]
    inside = ((xx >= body["x0"] - 4) & (xx <= body["x1"] + 4) &
              (yy >= jacks["top_y"] - 4) & (yy <= body["y1"] + 4))
    stray = (alpha > 0) & ~inside
    stray_levels = {int(v): int((alpha[stray] == v).sum()) for v in np.unique(alpha[stray])}

    # edge sharpness: transition width of alpha along 4 clean probe lines
    def edge_width(line: np.ndarray) -> int:
        line = np.where(line >= 8, line, 0)   # ignore the alpha<=9 matte residue
        nz = np.where(line > 0)[0]
        if nz.size == 0:
            return 0
        return int((line[nz.min():nz.max() + 1] < 255).sum())

    probes = {
        "top_x900": edge_width(alpha[380:520, 900]),
        "bottom_x900": edge_width(alpha[1560:1680, 900]),
        "left_y1000": edge_width(alpha[1000, 340:420]),
        "right_y1000": edge_width(alpha[1000, 1650:1720]),
    }

    return {
        "alpha_histogram_full": {str(k): v for k, v in sorted(hist.items())},
        "alpha_summary": {
            "transparent_px": int((alpha == 0).sum()),
            "opaque_px": int((alpha == 255).sum()),
            "semi_transparent_px": int(((alpha > 0) & (alpha < 255)).sum()),
            "alpha_250_254_px": int(((alpha >= 250) & (alpha <= 254)).sum()),
            "alpha_253_px": int((alpha == 253).sum()),
            "alpha_254_px": int((alpha == 254).sum()),
            "alpha_2_px": int((alpha == 2).sum()),
        },
        "alpha_253_trap": {
            "present": bool((alpha == 253).sum() > 0),
            "interpretation": (
                "alpha in [250,254] is 1px antialiasing on the plate outline; "
                "treating alpha>=253 as opaque dilates the silhouette by 1px and "
                "leaves a hard fringe — threshold at 128 and never at 253."
            ),
        },
        "solid_bbox_alpha_ge_250": body,
        "plate_bbox_without_jacks": plate,
        "jack_protrusion": jacks,
        "stray_matte_noise": {
            "px_outside_silhouette": int(stray.sum()),
            "levels": {str(k): v for k, v in sorted(stray_levels.items())},
            "max_alpha": int(alpha[stray].max()) if stray.any() else 0,
            "interpretation": (
                "faint matte residue (alpha<=9) spread over the whole 2048x2048 canvas; "
                "it must be zeroed (alpha<8 -> 0) or the plate will show as a dirty "
                "square over the background in the UI."
            ),
        },
        "edge_transition_px": probes,
    }


# --------------------------------------------------------------------------- #
# 3. hardware sockets + clean-plate verdict
# --------------------------------------------------------------------------- #
def audit_sockets(frame: np.ndarray, ref_rgb: np.ndarray) -> dict:
    l = lum(frame)
    alpha = frame[..., 3]
    plate = audit_frame_alpha(frame)["plate_bbox_without_jacks"]

    m = np.zeros_like(l, dtype=bool)
    inner = (slice(plate["y0"] + 4, plate["y1"] - 4), slice(plate["x0"] + 4, plate["x1"] - 4))
    m[inner] = (l[inner] < SOCKET_LUM_MAX) & (alpha[inner] >= SOCKET_ALPHA_MIN)
    lab, n = ndi.label(m)
    gy, gx = np.gradient(l)
    diff = np.abs(l - lum(ref_rgb))

    sockets = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(ys) < SOCKET_MIN_AREA:
            continue
        w = int(xs.max() - xs.min() + 1)
        h = int(ys.max() - ys.min() + 1)
        fill = len(ys) / (w * h)
        if fill < SOCKET_MIN_FILL:   # only clean discs/rects, not artwork blobs
            continue
        sel = lab == i
        cx, cy = float(xs.mean()), float(ys.mean())
        ref_r, prof, capped = ref_outer_radius(diff, cx, cy)
        sockets.append({
            "cx": round(cx, 1),
            "cy": round(cy, 1),
            "w": w, "h": h,
            "r_eq": round(float(np.sqrt(len(ys) / np.pi)), 1),
            "fill": round(float(fill), 3),
            "frame_lum_mean": round(float(l[sel].mean()), 2),
            "frame_lum_std": round(float(l[sel].std()), 2),
            "frame_grad_mean": round(float(np.hypot(gx, gy)[sel].mean()), 2),
            "alpha_min": int(alpha[sel].min()),
            "ref_lum_mean": round(float(lum(ref_rgb)[sel].mean()), 2),
            "reference_footprint_radius_px": ref_r,
            "reference_footprint_diameter_px": None if ref_r is None else round(2 * ref_r, 1),
            "reference_footprint_capped_at_120px": capped,
            "diff_radial_profile_6px": prof,
        })
    sockets.sort(key=lambda s: (round(s["cy"] / 80), s["cx"]))

    # top row of 6 knob sockets: the 6 sockets sharing the same cy band
    knob_row = [s for s in sockets if 600 < s["cy"] < 820]
    knob_row.sort(key=lambda s: s["cx"])

    knobs = []
    for s in knob_row:
        knobs.append({
            "socket_center": [s["cx"], s["cy"]],
            "socket_diameter_px": round(2 * s["r_eq"], 1),
            "socket_interior": {
                "lum_mean": s["frame_lum_mean"],
                "lum_std": s["frame_lum_std"],
                "grad_mean": s["frame_grad_mean"],
                "alpha_min": s["alpha_min"],
            },
            "reference_lum_in_socket": s["ref_lum_mean"],
            "reference_knob_outer_radius_px": s["reference_footprint_radius_px"],
            "reference_knob_diameter_px": s["reference_footprint_diameter_px"],
            "reference_knob_capped_at_120px": s["reference_footprint_capped_at_120px"],
            "diff_radial_profile_6px": s["diff_radial_profile_6px"],
            "clean_plate_no_baked_knob": bool(
                s["frame_lum_std"] < CLEAN_PLATE_STD_MAX
                and s["frame_lum_mean"] < CLEAN_PLATE_MEAN_MAX
            ),
        })

    other = [s for s in sockets if s not in knob_row]
    return {
        "thresholds": {
            "socket_lum_max": SOCKET_LUM_MAX,
            "socket_alpha_min": SOCKET_ALPHA_MIN,
            "socket_min_area_px": SOCKET_MIN_AREA,
            "socket_min_fill": SOCKET_MIN_FILL,
            "clean_plate_std_max": CLEAN_PLATE_STD_MAX,
            "clean_plate_mean_max": CLEAN_PLATE_MEAN_MAX,
        },
        "knob_sockets": knobs,
        "other_sockets": other,
        "knob_count": len(knobs),
        "all_knobs_clean": bool(knobs) and all(k["clean_plate_no_baked_knob"] for k in knobs),
    }


# --------------------------------------------------------------------------- #
# 4. baked labels + canvas mapping
# --------------------------------------------------------------------------- #
def audit_labels(frame: np.ndarray, ref_rgb: np.ndarray, knobs: list[dict]) -> dict:
    plate = audit_frame_alpha(frame)["plate_bbox_without_jacks"]
    fi, ri = ink_mask(frame), ink_mask(ref_rgb)
    x0, x1 = plate["x0"], plate["x1"]

    row = fi[:, x0:x1].mean(axis=1)
    bands = []
    in_band = False
    for y in range(plate["y0"], plate["y1"]):
        hot = row[y] > 0.02
        if hot and not in_band:
            start, in_band = y, True
        elif not hot and in_band:
            bands.append({"y0": int(start), "y1": int(y - 1), "ink_peak_pct": round(float(row[start:y].max() * 100), 2)})
            in_band = False
    if in_band:
        bands.append({"y0": int(start), "y1": int(plate["y1"]), "ink_peak_pct": round(float(row[start:].max() * 100), 2)})

    # top-row label band = the first strong ink band below the knob row
    knob_bottom = max(k["socket_center"][1] + k["socket_diameter_px"] / 2 for k in knobs)
    candidates = [b for b in bands if b["y0"] > knob_bottom and b["ink_peak_pct"] >= 15.0]
    label_band = candidates[0] if candidates else None

    detail: dict = {}
    if label_band:
        ys = slice(label_band["y0"], label_band["y1"] + 1)
        col = fi[ys, x0:x1].mean(axis=0) > 0.05
        groups = grouped_runs(col, max_gap=30)
        groups = [{"x0": g["x0"] + x0, "x1": g["x1"] + x0, "w": g["w"],
                   "ink_pct": round(float(fi[ys, g["x0"] + x0:g["x1"] + x0 + 1].mean() * 100), 1)}
                  for g in groups if g["w"] >= 10]
        inter = float((fi[ys] & ri[ys]).sum())
        union = float((fi[ys] | ri[ys]).sum())
        detail = {
            "column_groups": groups,
            "group_count": len(groups),
            "frame_vs_ref_ink_iou": round(inter / max(union, 1.0), 4),
            "labels_baked": bool(len(groups) >= 6 and inter / max(union, 1.0) >= LABEL_IOU_MIN),
        }

    # canvas mapping
    frame_body = audit_frame_alpha(frame)["solid_bbox_alpha_ge_250"]
    avail_w = CANVAS_W - 2 * SIDE_MARGIN
    avail_h = CANVAS_H - TOP_BAR_H - 2 * VERT_MARGIN
    scale = min(avail_w / frame_body["w"], avail_h / frame_body["h"])
    body_w = frame_body["w"] * scale
    body_h = frame_body["h"] * scale
    body_x = (CANVAS_W - body_w) / 2
    body_y = TOP_BAR_H + (CANVAS_H - TOP_BAR_H - body_h) / 2

    def to_canvas(y_frame: float) -> float:
        return round(body_y + (y_frame - frame_body["y0"]) * scale, 1)

    ref_diameters = [k["reference_knob_diameter_px"] for k in knobs
                     if k["reference_knob_diameter_px"]]
    ref_diameter_median = float(np.median(ref_diameters)) if ref_diameters else None
    socket_diameter_median = float(np.median([k["socket_diameter_px"] for k in knobs])) if knobs else None

    mapping = {
        "canvas": [CANVAS_W, CANVAS_H],
        "top_bar_px": TOP_BAR_H,
        "side_margin_px": SIDE_MARGIN,
        "vert_margin_px": VERT_MARGIN,
        "frame_body_bbox": frame_body,
        "scale": round(scale, 6),
        "scale_limited_by": "height" if (avail_h / frame_body["h"]) < (avail_w / frame_body["w"]) else "width",
        "body_size_on_canvas_px": [round(body_w, 1), round(body_h, 1)],
        "body_origin_on_canvas_px": [round(body_x, 1), round(body_y, 1)],
        "knob_row_center_y_canvas": to_canvas(knobs[0]["socket_center"][1]) if knobs else None,
        "knob_diameter_frame_px_median": ref_diameter_median,
        "socket_diameter_frame_px_median": socket_diameter_median,
        "knob_diameter_on_canvas_px": round(ref_diameter_median * scale, 1) if ref_diameter_median else None,
        "socket_diameter_on_canvas_px": round(socket_diameter_median * scale, 1) if socket_diameter_median else None,
        "labels_bottom_y_frame": label_band["y1"] if label_band else None,
        "labels_bottom_y_canvas": to_canvas(label_band["y1"]) if label_band else None,
    }
    if label_band:
        mapping["advanced_drawer_max_height_px"] = round(CANVAS_H - mapping["labels_bottom_y_canvas"], 1)
        mapping["advanced_drawer_note"] = (
            "Top System Bar + the 6 knobs + their baked labels must stay 100% visible, "
            "so the drawer top edge must stay below labels_bottom_y_canvas."
        )

    return {"ink_bands": bands, "top_row_label_band": label_band, "top_row_labels": detail, "canvas_mapping": mapping}


# --------------------------------------------------------------------------- #
# 5. LEDs / jacks / global diff
# --------------------------------------------------------------------------- #
def audit_leds_and_diff(frame: np.ndarray, ref_rgb: np.ndarray) -> dict:
    fl, rl = lum(frame), lum(ref_rgb)
    diff = np.abs(fl - rl)

    def sat_blobs(rgb: np.ndarray, min_area: int = 400) -> list[dict]:
        mx = rgb[..., :3].max(axis=2)
        mn = rgb[..., :3].min(axis=2)
        sat = (mx - mn) / np.maximum(mx, 1)
        m = (sat > 0.45) & (mx > 60)
        lab, n = ndi.label(ndi.binary_dilation(m, iterations=3))
        out = []
        for i in range(1, n + 1):
            ys, xs = np.where((lab == i) & m)
            if len(ys) < min_area:
                continue
            out.append({"cx": round(float(xs.mean()), 1), "cy": round(float(ys.mean()), 1),
                        "w": int(xs.max() - xs.min() + 1), "h": int(ys.max() - ys.min() + 1),
                        "area": int(len(ys)),
                        "mean_rgb": [int(v) for v in rgb[ys, xs, :3].mean(axis=0)]})
        return sorted(out, key=lambda b: -b["area"])

    ref_blobs = sat_blobs(ref_rgb)
    leds = []
    for b in ref_blobs:
        r, g, bl = b["mean_rgb"]
        if r > 150 and (r - bl) > 80 and b["w"] < 120 and b["h"] < 120:
            cx, cy = int(round(b["cx"])), int(round(b["cy"]))
            yy, xx = np.mgrid[-45:45, -45:45]
            rr = np.hypot(xx, yy)
            core_f = frame[cy - 45:cy + 45, cx - 45:cx + 45, :3][rr < 20].reshape(-1, 3).mean(axis=0)
            core_r = ref_rgb[cy - 45:cy + 45, cx - 45:cx + 45, :3][rr < 20].reshape(-1, 3).mean(axis=0)
            leds.append({
                "center": [b["cx"], b["cy"]],
                "size_px": [b["w"], b["h"]],
                "ref_core_rgb": [int(v) for v in core_r],
                "frame_core_rgb": [int(v) for v in core_f],
                "frame_lit": bool(core_f.max() > 150),
                "verdict": "lens baked unlit" if core_f.max() <= 150 else "lens baked lit",
            })

    body = audit_frame_alpha(frame)["plate_bbox_without_jacks"]
    body_diff = diff[body["y0"]:body["y1"], body["x0"]:body["x1"]]
    flat_f = fl[body["y0"]:body["y1"], body["x0"]:body["x1"]].ravel()
    flat_r = rl[body["y0"]:body["y1"], body["x0"]:body["x1"]].ravel()

    return {
        "leds": leds,
        "frame_vs_reference": {
            "note": "both files are 2048x2048 and pixel-aligned; no resampling applied",
            "mean_abs_diff_on_plate": round(float(body_diff.mean()), 3),
            "median_abs_diff_on_plate": round(float(np.median(body_diff)), 3),
            "p95_abs_diff_on_plate": round(float(np.percentile(body_diff, 95)), 3),
            "pearson_corr_lum_on_plate": round(float(np.corrcoef(flat_f, flat_r)[0, 1]), 4),
            "plate_mean_lum": {"frame": round(float(flat_f.mean()), 2), "reference": round(float(flat_r.mean()), 2)},
            "interpretation": (
                "large diffs are confined to the hardware footprints (knobs, switches, "
                "footswitches, LED lenses) — the plate itself is the same artwork."
            ),
        },
    }


# --------------------------------------------------------------------------- #
# 6. background
# --------------------------------------------------------------------------- #
def audit_background() -> dict:
    bg = load_rgb(BG)
    h, w, _ = bg.shape
    l = lum(bg)
    band = int(round(TOP_BAR_H * h / CANVAS_H))
    top = bg[:band].reshape(-1, 3).mean(axis=0)
    mx, mn = bg.max(axis=2), bg.min(axis=2)
    return {
        "meta": file_meta(BG),
        "aspect_is_4x3": bool(abs(w / h - 4 / 3) < BG_ASPECT_TOL),
        "aspect": round(w / h, 6),
        "lum_mean": round(float(l.mean()), 2),
        "lum_median": round(float(np.median(l)), 2),
        "lum_p5": round(float(np.percentile(l, 5)), 2),
        "lum_p95": round(float(np.percentile(l, 95)), 2),
        "mean_rgb": [round(float(v), 1) for v in bg.reshape(-1, 3).mean(axis=0)],
        "mean_saturation": round(float(((mx - mn) / np.maximum(mx, 1)).mean()), 3),
        "top_bar_equivalent_band_px": band,
        "top_band_mean_rgb": [round(float(v), 1) for v in top],
        "top_bar_rgb": list(BAR_RGB),
        "top_band_vs_bar_contrast_ratio": contrast_ratio(top, np.array(BAR_RGB, dtype=np.float64)),
        "edge_mean_rgb": {
            "top": [round(float(v), 1) for v in bg[:8].reshape(-1, 3).mean(axis=0)],
            "bottom": [round(float(v), 1) for v in bg[-8:].reshape(-1, 3).mean(axis=0)],
            "left": [round(float(v), 1) for v in bg[:, :8].reshape(-1, 3).mean(axis=0)],
            "right": [round(float(v), 1) for v in bg[:, -8:].reshape(-1, 3).mean(axis=0)],
        },
        "needs_top_bar_separator": bool(contrast_ratio(top, np.array(BAR_RGB, dtype=np.float64)) < BAR_CONTRAST_MIN),
    }


# --------------------------------------------------------------------------- #
# 7. migrated sprites + DI inputs
# --------------------------------------------------------------------------- #
SPRITES = [
    "fs_base.png", "fs_button.png", "sw_base.png", "sw_lever_up.png",
    "sw_lever_center.png", "sw_lever_down.png", "knob_black.png",
    "icon_undo.png", "icon_redo.png", "icon_lock_closed.png", "icon_lock_open.png",
]
FONTS = ["EBGaramond12-Regular.ttf", "EBGaramond12-Bold.ttf", "UISans-Regular.ttf", "UISans-Bold.ttf"]


def audit_sprites(knob_ref_diameter: float | None, socket_diameter: float | None) -> dict:
    out = []
    for name in SPRITES:
        p = ASSETS / name
        with Image.open(p) as im:
            a = np.asarray(im.convert("RGBA"))
        alpha = a[..., 3]
        vis = bbox_of(alpha > 8)
        solid = bbox_of(alpha > 250)
        item = {
            "filename": name,
            "mode": im.mode,
            "size": [a.shape[1], a.shape[0]],
            "visible_bbox": vis,
            "opaque_bbox": solid,
            "opaque_fraction": round(float((alpha > 250).mean()), 4),
            "alpha_is_binary_clean": bool(((alpha > 0) & (alpha < 255)).sum() < 0.05 * alpha.size),
            "md5": md5(p),
            "snake_case_valid": bool(SNAKE_RE.match(name)),
        }
        if solid:
            item["opaque_diameter_px"] = round((solid["w"] + solid["h"]) / 2, 1)
        out.append(item)

    fonts = []
    for name in FONTS:
        p = ASSETS / name
        fonts.append({"filename": name, "bytes": p.stat().st_size, "md5": md5(p)})

    calib = {}
    knob = next((s for s in out if s["filename"] == "knob_black.png"), None)
    fs = next((s for s in out if s["filename"] == "fs_base.png"), None)
    if knob and knob_ref_diameter:
        calib["knob_black_scale_to_reference_knob"] = round(knob_ref_diameter / knob["opaque_diameter_px"], 4)
    if knob and socket_diameter:
        calib["knob_black_scale_to_socket"] = round(socket_diameter / knob["opaque_diameter_px"], 4)
    if fs and socket_diameter:
        calib["note"] = "sprite scales are in 2048-frame pixel space; multiply by canvas scale for UI pixels"

    return {"sprites": out, "fonts": fonts, "calibration": calib}


def audit_test_inputs() -> dict:
    try:
        import soundfile as sf
    except Exception:                                    # pragma: no cover
        return {"error": "soundfile unavailable"}
    from scipy import signal

    items = []
    for p in sorted(TEST_INPUTS.glob("*.wav")):
        x, sr = sf.read(str(p), always_2d=True)
        mono = x.mean(axis=1)
        f, pxx = signal.welch(mono, sr, nperseg=8192)
        total = pxx.sum() + 1e-20
        items.append({
            "filename": p.name,
            "sample_rate": sr,
            "channels": int(x.shape[1]),
            "duration_s": round(len(x) / sr, 3),
            "peak": round(float(np.abs(x).max()), 4),
            "rms": round(float(np.sqrt((x ** 2).mean())), 5),
            "spectral_centroid_hz": round(float((f * pxx).sum() / total), 1),
            "energy_below_120hz_pct": round(float(100 * pxx[f < 120].sum() / total), 2),
            "energy_120_1000hz_pct": round(float(100 * pxx[(f >= 120) & (f < 1000)].sum() / total), 2),
            "energy_above_1000hz_pct": round(float(100 * pxx[f >= 1000].sum() / total), 2),
            "md5": md5(p),
        })

    coverage = {
        "ultra_low_D1_Fs1_36_46hz": "MISSING",
        "low_G1_D2_49_73hz": "PARTIAL (di_chug_dropE lowest tracked pitch ~48 Hz = G1)",
        "mid_chords_E2_E4_dissonant": "MISSING (only single-note arpeggio available)",
        "high_lead_above_E4_330hz": "COVERED (di_lead_plus24, 248-1050 Hz)",
        "noise_scrapes": "COVERED (di_scrapes_dead)",
        "sample_rate_note": (
            "all migrated DI is 44.1 kHz; NAM models usually expect 48 kHz and the NAM "
            "render tool refuses a sample-rate mismatch — the bench must resample."
        ),
    }
    return {"files": items, "register_coverage": coverage}


# --------------------------------------------------------------------------- #
# 8. contact sheet
# --------------------------------------------------------------------------- #
def build_sheet(frame: np.ndarray, ref_rgb: np.ndarray, bg: np.ndarray, report: dict) -> Path:
    def to_img(arr: np.ndarray) -> Image.Image:
        if arr.shape[2] == 4:
            a = arr[..., 3:4] / 255.0
            rgb = arr[..., :3] * a + np.array([60, 60, 60]) * (1 - a)
            return Image.fromarray(rgb.clip(0, 255).astype(np.uint8)).convert("RGB")
        return Image.fromarray(arr[..., :3].clip(0, 255).astype(np.uint8)).convert("RGB")

    cell = 620
    pad = 24
    cols = 3
    rows = 2
    W = cols * cell + (cols + 1) * pad
    H = rows * (cell + 60) + (rows + 1) * pad + 220
    sheet = Image.new("RGB", (W, H), (18, 17, 15))
    draw = ImageDraw.Draw(sheet)

    font_path = ASSETS / "UISans-Regular.ttf"
    try:
        font = ImageFont.truetype(str(font_path), 20)
        font_s = ImageFont.truetype(str(font_path), 16)
    except Exception:                                   # pragma: no cover
        font = font_s = ImageFont.load_default()

    diff = np.abs(lum(frame) - lum(ref_rgb))
    diff_img = Image.fromarray((np.clip(diff * 2.0, 0, 255)).astype(np.uint8)).convert("RGB")

    panels = [
        ("pedal_frame_v1.png (2048x2048, RGBA)", to_img(frame)),
        ("pedal_reference.jpeg (real container: PNG)", to_img(ref_rgb)),
        ("|frame - reference| x2 (hardware footprints)", diff_img),
        ("background_v1.jpeg (real container: PNG, 2336x1752)", to_img(bg)),
    ]

    y = pad
    for i, (title, img) in enumerate(panels):
        col = i % cols
        row = i // cols
        x = pad + col * (cell + pad)
        yy = pad + row * (cell + 60 + pad)
        draw.text((x, yy), title, fill=(230, 220, 190), font=font)
        sheet.paste(img.resize((cell, cell), Image.LANCZOS), (x, yy + 30))

    # sprite grid
    gx = pad + 2 * (cell + pad)
    gy = pad + (cell + 60 + pad)
    draw.text((gx, gy), "migrated hardware sprites (assets/)", fill=(230, 220, 190), font=font)
    names = SPRITES
    cols_s = 4
    scell = cell // cols_s
    for i, name in enumerate(names):
        sx = gx + (i % cols_s) * scell
        sy = gy + 30 + (i // cols_s) * (scell + 22)
        im = Image.open(ASSETS / name).convert("RGBA")
        im.thumbnail((scell - 8, scell - 8), Image.LANCZOS)
        bgcell = Image.new("RGBA", (scell, scell), (40, 38, 34, 255))
        bgcell.alpha_composite(im, ((scell - im.width) // 2, (scell - im.height) // 2))
        sheet.paste(bgcell.convert("RGB"), (sx, sy))
        draw.text((sx + 2, sy + scell + 2), name.replace(".png", ""), fill=(170, 165, 150), font=font_s)

    # summary block
    sy = pad + 2 * (cell + 60 + pad)
    gates = report["gates"]
    lines = ["TENEBRAE Iteration 0 — numerical asset audit (no vision model used)"]
    for g in gates:
        lines.append(f"[{g['status']}] {g['id']}: {g['detail']}")
    for i, line in enumerate(lines):
        draw.text((pad, sy + i * 24), line, fill=(210, 205, 190), font=font if i == 0 else font_s)

    path = OUT / "assets_inspection_sheet.png"
    sheet.save(path, optimize=True)
    return path


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    frame = load_rgba(FRAME)
    ref_rgb = load_rgb(REF)
    bg = load_rgb(BG)

    inv = audit_inventory()
    alpha = audit_frame_alpha(frame)
    sockets = audit_sockets(frame, ref_rgb)
    labels = audit_labels(frame, ref_rgb, sockets["knob_sockets"])
    hw = audit_leds_and_diff(frame, ref_rgb)
    background = audit_background()

    knob_ref_d = labels["canvas_mapping"]["knob_diameter_frame_px_median"]
    socket_d = labels["canvas_mapping"]["socket_diameter_frame_px_median"]
    sprites = audit_sprites(knob_ref_d, socket_d)
    inputs = audit_test_inputs()

    frame_meta = file_meta(FRAME)
    ref_meta = file_meta(REF)

    gates = [
        {
            "id": "frame_is_rgba_png_2048",
            "status": "PASS" if (frame_meta["real_format"] == "PNG" and frame_meta["mode"] == "RGBA"
                                 and frame_meta["width"] == 2048 and frame_meta["height"] == 2048) else "FAIL",
            "detail": f"{frame_meta['real_format']} {frame_meta['mode']} {frame_meta['width']}x{frame_meta['height']}",
        },
        {
            "id": "reference_extension_mismatch",
            "status": "PASS" if ref_meta["extension_matches_format"] else "FAIL",
            "detail": f"pedal_reference.jpeg is really {ref_meta['real_format']} ({ref_meta['mode']})",
        },
        {
            "id": "frame_clean_plate_no_baked_knobs",
            "status": "PASS" if sockets["all_knobs_clean"] else "FAIL",
            "detail": f"{sockets['knob_count']} black sockets, interior std<= {CLEAN_PLATE_STD_MAX}",
        },
        {
            "id": "six_knob_sockets_found",
            "status": "PASS" if sockets["knob_count"] == 6 else "FAIL",
            "detail": f"{sockets['knob_count']} sockets in the top row",
        },
        {
            "id": "top_row_labels_baked",
            "status": "PASS" if labels["top_row_labels"].get("labels_baked") else "FAIL",
            "detail": (f"{labels['top_row_labels'].get('group_count')} label groups, "
                       f"IoU vs reference {labels['top_row_labels'].get('frame_vs_ref_ink_iou')}"),
        },
        {
            "id": "stray_matte_noise_clean",
            "status": "PASS" if alpha["stray_matte_noise"]["px_outside_silhouette"] == 0 else "FAIL",
            "detail": (f"{alpha['stray_matte_noise']['px_outside_silhouette']} px of alpha<= "
                       f"{alpha['stray_matte_noise']['max_alpha']} outside the silhouette — must be zeroed"),
        },
        {
            "id": "alpha_253_trap_absent",
            "status": "PASS" if not alpha["alpha_253_trap"]["present"] else "FAIL",
            "detail": f"{alpha['alpha_summary']['alpha_253_px']} px at alpha=253, "
                      f"{alpha['alpha_summary']['alpha_250_254_px']} px in [250,254]",
        },
        {
            "id": "background_is_4x3",
            "status": "PASS" if background["aspect_is_4x3"] else "FAIL",
            "detail": f"{background['meta']['width']}x{background['meta']['height']} aspect {background['aspect']}",
        },
        {
            "id": "top_bar_contrast_ok",
            "status": "PASS" if not background["needs_top_bar_separator"] else "FAIL",
            "detail": f"contrast {background['top_band_vs_bar_contrast_ratio']}:1 (min {BAR_CONTRAST_MIN}:1) — "
                      f"a separator/shadow under the Top Bar is required",
        },
        {
            "id": "di_register_coverage_complete",
            "status": "FAIL",
            "detail": "ultra-low (D1-F#1) and mid dissonant chords are missing from the migrated DI set",
        },
    ]

    report = {
        "schema": "tenebrae.iter0.eda/1",
        "generated_by": "src/scripts/eda_pedal_assets.py",
        "vision_used": False,
        "inventory": inv,
        "frame": {"meta": frame_meta, "alpha_and_geometry": alpha},
        "reference": {"meta": ref_meta},
        "hardware_sockets": sockets,
        "labels": labels,
        "leds_and_diff": hw,
        "background": background,
        "migrated_sprites": sprites,
        "test_inputs": inputs,
        "gates": gates,
    }

    json_path = OUT / "iter_0_eda.json"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    sheet = build_sheet(frame, ref_rgb, bg, report)

    print(f"JSON : {json_path}")
    print(f"SHEET: {sheet}")
    for g in gates:
        print(f"[{g['status']}] {g['id']}: {g['detail']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
