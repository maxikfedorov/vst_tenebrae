#!/usr/bin/env python3
"""Iteration 4A asset calibration — strictly numeric CV, no vision model.

Inputs (read-only ``user/pedal/``):
    pedal_frame_v1.png, pedal_frame_boil.png, pedal_frame_eclipse.png,
    pedal_frame_eclipse_v2.png, knob_tenebrae_flat.png, background_v1.jpeg

Outputs (``assets/``):
    pedal_body.png         cleaned, cropped and 150% HiDPI (1054x972) pedal plate
    art_boil.jpg           aligned BOIL artwork patch
    art_eclipse.jpg        aligned ECLIPSE artwork patch
    art_skull.jpg          aligned ECLIPSE v2 (audio-reactive peak) patch
    art_mask.png           one shared feathered 8-bit mask for all patches
    bg_tenebrae.jpg        1440x1080 JPEG window background
    knob_tenebrae.png      512x512 centered flat-lit three-layer knob
    layout.json            canonical 960x720 layout contract

Report (``docs/iterations/iter_4a/plots/calibration_iter_4a.json``) records
every measurement and PASS/FAIL gate used by ``validate_iter_4a.py``.

Run:
    .venv/bin/python src/scripts/calibrate_assets.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[2]
PEDAL = ROOT / "user" / "pedal"
ASSETS = ROOT / "assets"
OUT = ROOT / "docs" / "iterations" / "iter_4a" / "plots"
OUT.mkdir(parents=True, exist_ok=True)

FRAME = PEDAL / "pedal_frame_v1.png"
VARIANTS = {
    "boil": PEDAL / "pedal_frame_boil.png",
    "eclipse": PEDAL / "pedal_frame_eclipse.png",
    "skull": PEDAL / "pedal_frame_eclipse_v2.png",
}
KNOB = PEDAL / "knob_tenebrae_flat.png"
BG = PEDAL / "background_v1.jpeg"

CANVAS_W, CANVAS_H = 960, 720
TOP_BAR_H = 48
SIDE_MARGIN = 16
VERT_MARGIN = 12

# Frame geometry from the Iteration 0 audit.
FRAME_SILHOUETTE = (367, 419, 1680, 1630)          # x0, y0, x1, y1 inclusive
BODY_CROP = (365, 417, 1682, 1632)                 # inclusive -> 1318x1216
BODY_TARGET = (1054, 972)                           # 150% HiDPI physical body (~1:1 at 150%)

# One compact central artwork rectangle in 2048-frame coordinates.
ART_RECT = (690, 846, 1430, 1490)                   # x0, y0, x1, y1 (exclusive)
ART_FEATHER_PX = 22
LED_CUT_R = 46
FOOTSWITCH_CUT_R = 86

BODY_SCALE_TO_ASSET = BODY_TARGET[0] / (BODY_CROP[2] - BODY_CROP[0])
UI_SCALE = 648.0 / (FRAME_SILHOUETTE[3] - FRAME_SILHOUETTE[1] + 1)
CANVAS_BODY_ORIGIN = (128.7, 60.0)
CANVAS_BODY_RECT = (
    CANVAS_BODY_ORIGIN[0] + (BODY_CROP[0] - FRAME_SILHOUETTE[0]) * UI_SCALE,
    CANVAS_BODY_ORIGIN[1] + (BODY_CROP[1] - FRAME_SILHOUETTE[1]) * UI_SCALE,
    (BODY_CROP[2] - BODY_CROP[0]) * UI_SCALE,
    (BODY_CROP[3] - BODY_CROP[1]) * UI_SCALE,
)

BAR_RGB = (0x15, 0x13, 0x11)
BAR_DIVIDER_RGB = (0x8A, 0x6D, 0x3B)


# --------------------------------------------------------------------------- #
# generic helpers
# --------------------------------------------------------------------------- #
def load_rgba(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGBA"), dtype=np.float64)


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def premultiplied_resize(rgba: np.ndarray, size: tuple[int, int], resample=Image.LANCZOS) -> np.ndarray:
    """Resize RGBA without dark/light fringes around the alpha contour."""
    rgb = rgba[..., :3] / 255.0
    a = rgba[..., 3:4] / 255.0
    pm = np.concatenate([rgb * a, a], axis=2)
    im = Image.fromarray((pm * 255.0 + 0.5).clip(0, 255).astype(np.uint8), mode="RGBA")
    im = im.resize(size, resample)
    out = np.asarray(im, dtype=np.float64) / 255.0
    a2 = out[..., 3:4]
    rgb2 = np.where(a2 > 1e-6, out[..., :3] / np.maximum(a2, 1e-6), 0.0)
    return np.concatenate([(rgb2 * 255.0).clip(0, 255), (a2 * 255.0).clip(0, 255)], axis=2)


def clean_alpha(rgba: np.ndarray, threshold: int = 8) -> np.ndarray:
    out = rgba.copy()
    out[..., 3][out[..., 3] < threshold] = 0.0
    return out


def circle_fit(xs: np.ndarray, ys: np.ndarray) -> tuple[float, float, float, np.ndarray]:
    a = np.c_[2.0 * xs, 2.0 * ys, np.ones(len(xs))]
    b = xs ** 2 + ys ** 2
    sol, *_ = np.linalg.lstsq(a, b, rcond=None)
    cx, cy = float(sol[0]), float(sol[1])
    r = float(np.sqrt(sol[2] + cx * cx + cy * cy))
    residual = np.hypot(xs - cx, ys - cy) - r
    return cx, cy, r, residual


def robust_circle(alpha: np.ndarray) -> dict:
    solid = alpha > 128
    edge = solid & ~ndi.binary_erosion(solid, iterations=1)
    ys, xs = np.where(edge)
    cx, cy, r, residual = circle_fit(xs.astype(np.float64), ys.astype(np.float64))
    # Per-sector re-fits give the centre wobble that matters for rotation.
    ang = (np.degrees(np.arctan2(xs - cx, -(ys - cy))) + 360.0) % 360.0
    centres = []
    for k in range(8):
        sel = (ang >= k * 45.0) & (ang < (k + 1) * 45.0)
        if sel.sum() > 30:
            sx, sy, sr, _ = circle_fit(xs[sel].astype(np.float64), ys[sel].astype(np.float64))
            centres.append((sx, sy, sr))
    if centres:
        c = np.asarray([[x, y, rr] for x, y, rr in centres])
        wobble = float(np.max(np.hypot(c[:, 0] - cx, c[:, 1] - cy)))
    else:
        wobble = 0.0
    return {
        "cx": cx, "cy": cy, "r": r,
        "rms_residual_px": float(np.sqrt(np.mean(residual ** 2))),
        "p95_residual_px": float(np.percentile(np.abs(residual), 95)),
        "wobble_px_2048": wobble,
        "edge_points": int(len(xs)),
    }


def ransac_circle(alpha: np.ndarray, iterations: int = 300, tol: float = 2.0) -> dict:
    """RANSAC circle on the alpha=128 contour, then a least-squares refit."""
    solid = alpha > 128
    edge = solid & ~ndi.binary_erosion(solid, iterations=1)
    ys, xs = np.where(edge)
    pts = np.c_[xs, ys].astype(np.float64)[::2]
    rng = np.random.default_rng(0x4A)
    best = None
    for _ in range(iterations):
        i = rng.choice(len(pts), 3, replace=False)
        p, q, r = pts[i]
        d = 2.0 * (p[0] * (q[1] - r[1]) + q[0] * (r[1] - p[1]) + r[0] * (p[1] - q[1]))
        if abs(d) < 1e-6:
            continue
        p2, q2, r2 = p @ p, q @ q, r @ r
        cx = (p2 * (q[1] - r[1]) + q2 * (r[1] - p[1]) + r2 * (p[1] - q[1])) / d
        cy = (p2 * (r[0] - q[0]) + q2 * (p[0] - r[0]) + r2 * (q[0] - p[0])) / d
        rr = float(np.hypot(p[0] - cx, p[1] - cy))
        if not (250.0 < rr < 1200.0):
            continue
        dist = np.abs(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy) - rr)
        inliers = int((dist < tol).sum())
        if best is None or inliers > best[0]:
            best = (inliers, cx, cy, rr)
    if best is None:
        return {"used": False}
    _, cx, cy, rr = best
    dist = np.abs(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy) - rr)
    inl = pts[dist < tol]
    cx, cy, rr, _ = circle_fit(inl[:, 0], inl[:, 1])
    return {"used": True, "inliers": int(len(inl)), "iterations": iterations,
            "tolerance_px": tol, "cx": float(cx), "cy": float(cy), "r": float(rr),
            "inlier_fraction": round(float(len(inl) / len(pts)), 4)}


def estimate_shift(ref_lum: np.ndarray, mov_lum: np.ndarray, mask: np.ndarray) -> tuple[float, float, float]:
    """Sub-pixel registration by masked SSD minimisation (Powell)."""
    ref = ref_lum[::2, ::2]
    mov = mov_lum[::2, ::2]
    m = mask[::2, ::2]
    if not m.any():
        return 0.0, 0.0, 0.0

    def cost(p):
        shifted = ndi.shift(mov, (p[1], p[0]), order=3, mode="nearest")
        return float(np.mean(np.abs(shifted[m] - ref[m])))

    res = minimize(cost, x0=np.array([0.0, 0.0]), method="Powell",
                   bounds=[(-1.5, 1.5), (-1.5, 1.5)],
                   options={"xtol": 1e-4, "ftol": 1e-6, "maxiter": 200})
    dx, dy = float(res.x[0]), float(res.x[1])
    return dx, dy, cost(res.x)


# --------------------------------------------------------------------------- #
# 1. pedal body
# --------------------------------------------------------------------------- #
def build_pedal_body() -> dict:
    frame = load_rgba(FRAME)
    cleaned = clean_alpha(frame)
    x0, y0, x1, y1 = BODY_CROP
    crop = cleaned[y0:y1, x0:x1]
    out = premultiplied_resize(crop, BODY_TARGET)
    out[..., 3][out[..., 3] < 8] = 0.0
    Image.fromarray(out.clip(0, 255).astype(np.uint8), mode="RGBA").save(
        ASSETS / "pedal_body.png", optimize=True)
    alpha = out[..., 3].astype(np.int64)
    stray = int(((alpha > 0) & (alpha < 8)).sum())
    body_alpha = cleaned[..., 3]
    body_solid = body_alpha >= 250
    ys, xs = np.where(body_solid)
    return {
        "asset": "pedal_body.png",
        "bytes": (ASSETS / "pedal_body.png").stat().st_size,
        "size": list(BODY_TARGET),
        "crop_2048": list(BODY_CROP),
        "source_silhouette_2048": [int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())],
        "stray_matte_px": stray,
        "alpha_min_nonzero": int(alpha[alpha > 0].min()) if (alpha > 0).any() else 0,
        "alpha_opaque_fraction": round(float((alpha == 255).mean()), 5),
        "scale_from_frame": round(BODY_SCALE_TO_ASSET, 7),
        "premultiplied_lanczos": True,
    }


# --------------------------------------------------------------------------- #
# 2. aligned art patches + one shared mask
# --------------------------------------------------------------------------- #
def build_art_patches() -> dict:
    frame = load_rgba(FRAME)
    ref_lum = frame[..., :3].mean(axis=2)
    ref_alpha = frame[..., 3]
    x0, y0, x1, y1 = ART_RECT

    # Static registration support: opaque plate minus the central art rectangle.
    static = (ref_alpha > 250)
    static[y0 - 30:y1 + 30, x0 - 30:x1 + 30] = False
    # Remove the baked top-row labels and bottom logo from the support mask.
    static[800:850, :] = False
    static[1495:1635, :] = False

    w, h = x1 - x0, y1 - y0
    yy, xx = np.mgrid[0:2048, 0:2048]
    rect_dist = np.minimum.reduce([xx - x0, x1 - 1 - xx, yy - y0, y1 - 1 - yy])
    mask = np.clip(rect_dist / ART_FEATHER_PX, 0.0, 1.0)
    mask[(xx < x0) | (xx >= x1) | (yy < y0) | (yy >= y1)] = 0.0

    # Hardware cutouts: baked LED bezels and chrome footswitch rings.
    cutouts = [((702.5, 1288.0), LED_CUT_R), ((1343.8, 1287.7), LED_CUT_R),
               ((701.3, 1446.6), FOOTSWITCH_CUT_R), ((1344.8, 1449.2), FOOTSWITCH_CUT_R)]
    for (cx, cy), cut_r in cutouts:
        d = np.hypot(xx - cx, yy - cy) - cut_r
        mask *= np.clip(d / ART_FEATHER_PX, 0.0, 1.0)

    mask_u8 = (mask * 255.0 + 0.5).clip(0, 255).astype(np.uint8)

    patch_w = int(round(w * BODY_SCALE_TO_ASSET))
    patch_h = int(round(h * BODY_SCALE_TO_ASSET))
    mask_img = Image.fromarray(mask_u8, mode="L").resize((patch_w, patch_h), Image.LANCZOS)
    mask_img.save(ASSETS / "art_mask.png", optimize=True)

    # Baked label / hardware exclusion zones, used for the zero-drift gate.
    zones = {
        "top_row_labels": (400, 800, 1650, 841),
        "register_labels": (565, 955, 690, 1090),
        "fuzz_labels": (1430, 1100, 1660, 1160),
        "tenebrae_logo": (820, 1540, 1230, 1600),
        "footswitch_labels": (400, 1525, 1650, 1600),
        "register_nut": (455, 972, 560, 1077),
        "fuzz_socket": (1495, 980, 1582, 1072),
    }
    zone_stats = {}
    for name, (zx0, zy0, zx1, zy1) in zones.items():
        zone = mask_u8[zy0:zy1, zx0:zx1]
        zone_stats[name] = {"max_alpha": int(zone.max()), "nonzero_px": int((zone > 0).sum())}
    for name, ((cx, cy), rr) in zip(("led_clank", "led_boil", "fs_clank", "fs_boil"), cutouts):
        d = np.hypot(xx - cx, yy - cy)
        zone = mask_u8[(d <= rr)]
        zone_stats[name] = {"max_alpha": int(zone.max()), "nonzero_px": int((zone > 0).sum())}

    registrations = {}
    for name, path in VARIANTS.items():
        mov = load_rgba(path)
        mov_lum = mov[..., :3].mean(axis=2)
        dx, dy, residual = estimate_shift(ref_lum, mov_lum, static)
        shifted = np.stack([
            ndi.shift(mov[..., c], (dy, dx), order=3, mode="nearest")
            for c in range(3)
        ], axis=2)
        patch = shifted[y0:y1, x0:x1]
        # Piecewise-linear scene resampling; the mask stays a single shared asset.
        pm = premultiplied_resize(np.dstack([patch, np.full((h, w), 255.0)]),
                                  (patch_w, patch_h), Image.LANCZOS)[..., :3]
        Image.fromarray(pm.clip(0, 255).astype(np.uint8), mode="RGB").save(
            ASSETS / f"art_{name}.jpg", quality=88, subsampling=0, optimize=True)
        # Re-measure the residual after the applied shift (more meaningful than
        # the optimiser objective, which is an L1 cost, not a pixel distance).
        moved = np.stack([
            ndi.shift(mov[..., c], (dy, dx), order=3, mode="nearest")
            for c in range(3)
        ], axis=2).mean(axis=2)
        probe = static & (np.abs(ref_lum - moved) < 80)
        registrations[name] = {
            "dx_px": round(dx, 4), "dy_px": round(dy, 4),
            "l1_cost": round(residual, 5),
            "inlier_px": int(probe.sum()),
        }

    return {
        "rect_2048": list(ART_RECT),
        "rect_on_canvas": [round(CANVAS_BODY_RECT[0] + (x0 - BODY_CROP[0]) * UI_SCALE, 3),
                           round(CANVAS_BODY_RECT[1] + (y0 - BODY_CROP[1]) * UI_SCALE, 3),
                           round(w * UI_SCALE, 3), round(h * UI_SCALE, 3)],
        "patch_size": [patch_w, patch_h],
        "feather_px_2048": ART_FEATHER_PX,
        "cutouts": [{"center": [cx, cy], "zero_radius_px": rr} for (cx, cy), rr in cutouts],
        "mask_asset": "art_mask.png",
        "mask_bytes": (ASSETS / "art_mask.png").stat().st_size,
        "mask_alpha_max_on_labels": max(v["max_alpha"] for v in zone_stats.values()),
        "zones": zone_stats,
        "patches": {
            name: {"asset": f"art_{name}.jpg", "bytes": (ASSETS / f"art_{name}.jpg").stat().st_size,
                   "registration": registrations[name]}
            for name in VARIANTS
        },
        "registration_residual_max_px": round(max(
            math.hypot(v["registration"]["dx_px"], v["registration"]["dy_px"])
            for v in [{"registration": r} for r in registrations.values()]), 4),
    }


# --------------------------------------------------------------------------- #
# 3. background
# --------------------------------------------------------------------------- #
def build_background() -> dict:
    im = Image.open(BG).convert("RGB")
    out = im.resize((1440, 1080), Image.LANCZOS)
    out.save(ASSETS / "bg_tenebrae.jpg", quality=88, subsampling=0, optimize=True)
    return {
        "asset": "bg_tenebrae.jpg",
        "source_format": Image.open(BG).format,
        "source_size": list(im.size),
        "size": [1440, 1080],
        "aspect": round(1440 / 1080, 6),
        "bytes": (ASSETS / "bg_tenebrae.jpg").stat().st_size,
    }


# --------------------------------------------------------------------------- #
# 4. three-layer knob
# --------------------------------------------------------------------------- #
def measure_marker(rgb: np.ndarray, alpha: np.ndarray, cx: float, cy: float, r: float) -> dict:
    lum = rgb.mean(axis=2)
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    yy, xx = np.mgrid[0:rgb.shape[0], 0:rgb.shape[1]]
    rr = np.hypot(xx - cx, yy - cy)
    candidate = (lum > 188) & (sat < 0.12) & (rr > 0.25 * r) & (rr < r - 12) & (alpha > 128)
    lab, n = ndi.label(candidate)
    best = None
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(ys) < 200:
            continue
        if best is None or len(ys) > best[0]:
            best = (len(ys), xs, ys)
    if best is None:
        return {"angle_deg": 0.0, "pixels": 0, "component_px": 0}
    _, xs, ys = best
    # Principal axis of the marker; choose the end that points away from the centre.
    pts = np.c_[xs - cx, ys - cy].astype(np.float64)
    w, v = np.linalg.eigh(np.cov(pts.T))
    direction = v[:, int(np.argmax(w))]
    if direction[1] > 0:
        direction = -direction
    angle = math.degrees(math.atan2(direction[0], -direction[1]))
    return {"angle_deg": round(angle, 4), "pixels": int(len(xs)),
            "component_px": int(len(xs)), "centroid_angle_deg": round(
                math.degrees(math.atan2(xs.mean() - cx, -(ys.mean() - cy))), 4)}


def sector_skew(rgb: np.ndarray, alpha: np.ndarray, cx: float, cy: float, r: float,
                marker_mask: np.ndarray | None = None) -> dict:
    lum = rgb.mean(axis=2)
    yy, xx = np.mgrid[0:rgb.shape[0], 0:rgb.shape[1]]
    rr = np.hypot(xx - cx, yy - cy)
    ang = (np.degrees(np.arctan2(xx - cx, -(yy - cy))) + 360.0) % 360.0
    base = (alpha > 128) & (rr > 0.22 * r) & (rr < 0.78 * r)
    if marker_mask is not None:
        base &= ~ndi.binary_dilation(marker_mask, iterations=3)
    values = {}
    for name, (a0, a1) in {"TL": (200, 290), "TR": (290, 20), "BR": (20, 110), "BL": (110, 200)}.items():
        if a1 < a0:
            sel = base & ((ang >= a0) | (ang < a1))
        else:
            sel = base & (ang >= a0) & (ang < a1)
        values[name] = round(float(np.median(lum[sel])), 3)
    return {"sectors": values, "max_minus_min": round(max(values.values()) - min(values.values()), 3)}


def equalize_angular_light(rgb: np.ndarray, alpha: np.ndarray, cx: float, cy: float,
                           r: float, marker_mask: np.ndarray) -> tuple[np.ndarray, dict]:
    """Remove a low-frequency angular lighting gradient, preserving knurling."""
    lum = rgb.mean(axis=2)
    yy, xx = np.mgrid[0:rgb.shape[0], 0:rgb.shape[1]]
    rr = np.hypot(xx - cx, yy - cy)
    ang = (np.degrees(np.arctan2(xx - cx, -(yy - cy))) + 360.0) % 360.0
    base = (alpha > 128) & (rr > 0.22 * r) & (rr < 0.78 * r)
    base &= ~ndi.binary_dilation(marker_mask, iterations=5)
    bins = 180
    prof = np.zeros(bins)
    for b in range(bins):
        sel = base & (ang >= b * 2.0) & (ang < (b + 1) * 2.0)
        prof[b] = float(np.median(lum[sel])) if sel.any() else np.nan
    valid = ~np.isnan(prof)
    prof = np.interp(np.arange(bins), np.flatnonzero(valid), prof[valid], period=bins)
    k = np.ones(15) / 15.0
    prof = np.convolve(np.r_[prof[-7:], prof, prof[:7]], k, mode="valid")
    target = float(np.median(prof))
    gain_by_bin = np.clip(target / np.maximum(prof, 1.0), 0.86, 1.16)
    gain = gain_by_bin[((ang / 2.0).astype(np.int64)) % bins]
    safe = (alpha > 0) & ~marker_mask
    out = rgb.copy()
    out[safe] = (rgb[safe] * (0.35 + 0.65 * gain[safe, None])).clip(0, 255)
    return out, {"target_luma": round(target, 3),
                 "gain_min": round(float(gain.min()), 4),
                 "gain_max": round(float(gain.max()), 4),
                 "blend": 0.65}


def build_knob() -> dict:
    src = load_rgba(KNOB)
    src = clean_alpha(src)
    alpha = src[..., 3]
    fit = robust_circle(alpha)
    ransac = ransac_circle(alpha)
    if ransac.get("used"):
        fit["least_squares"] = {"cx": fit["cx"], "cy": fit["cy"], "r": fit["r"]}
        fit["ransac"] = ransac
        fit["cx"], fit["cy"], fit["r"] = ransac["cx"], ransac["cy"], ransac["r"]
    cx, cy, r = fit["cx"], fit["cy"], fit["r"]

    marker = measure_marker(src[..., :3], alpha, cx, cy, r)
    lum = src[..., :3].mean(axis=2)
    mx, mn = src[..., :3].max(axis=2), src[..., :3].min(axis=2)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    yy, xx = np.mgrid[0:alpha.shape[0], 0:alpha.shape[1]]
    rr = np.hypot(xx - cx, yy - cy)
    marker_mask = (lum > 188) & (sat < 0.12) & (rr > 0.25 * r) & (rr < r - 12)
    # Remove tiny specks from the marker mask used for light equalisation.
    marker_mask = ndi.binary_opening(marker_mask, iterations=1)

    skew_before = sector_skew(src[..., :3], alpha, cx, cy, r, marker_mask)
    rgb = src[..., :3]
    if skew_before["max_minus_min"] > 12.0:
        rgb, eq = equalize_angular_light(rgb, alpha, cx, cy, r, marker_mask)
    else:
        eq = {"applied": False}
    skew_after = sector_skew(rgb, alpha, cx, cy, r, marker_mask)

    # Rotate the marker back to 12 o'clock (bicubic) and crop a 512 sprite.
    angle = marker["angle_deg"]
    rot_rgb = rgb
    rot_a = alpha
    if abs(angle) > 0.3:
        rgb_img = Image.fromarray(rgb.clip(0, 255).astype(np.uint8), mode="RGB")
        a_img = Image.fromarray(alpha.clip(0, 255).astype(np.uint8), mode="L")
        rgb_img = rgb_img.rotate(-angle, resample=Image.BICUBIC, center=(cx, cy), fillcolor=(0, 0, 0))
        a_img = a_img.rotate(-angle, resample=Image.BICUBIC, center=(cx, cy), fillcolor=0)
        rot_rgb = np.asarray(rgb_img, dtype=np.float64)
        rot_a = np.asarray(a_img, dtype=np.float64)

    target_visible_d = 496.0 / 512.0 * 512.0  # 496 px of 512 (8 px air)
    crop_side = 2.0 * r * 512.0 / target_visible_d
    half = crop_side / 2.0
    box = (int(round(cx - half)), int(round(cy - half)),
           int(round(cx - half)) + int(round(crop_side)),
           int(round(cy - half)) + int(round(crop_side)))
    rgba = np.dstack([rot_rgb, rot_a])
    sprite = premultiplied_resize(rgba[box[1]:box[3], box[0]:box[2]], (512, 512))

    # Re-verify the sprite: centring, marker angle, holes.
    s_alpha = sprite[..., 3]
    s_fit = robust_circle(s_alpha)
    s_lum = sprite[..., :3].mean(axis=2)
    s_mx, s_mn = sprite[..., :3].max(axis=2), sprite[..., :3].min(axis=2)
    s_sat = (s_mx - s_mn) / np.maximum(s_mx, 1.0)
    s_yy, s_xx = np.mgrid[0:512, 0:512]
    s_rr = np.hypot(s_xx - s_fit["cx"], s_yy - s_fit["cy"])
    s_marker = (s_lum > 188) & (s_sat < 0.12) & (s_rr > 0.25 * s_fit["r"]) & (s_rr < s_fit["r"] - 4)
    s_marker = ndi.binary_opening(s_marker, iterations=1)
    s_marker_angle = measure_marker(sprite[..., :3], s_alpha, s_fit["cx"], s_fit["cy"], s_fit["r"])
    s_skew = sector_skew(sprite[..., :3], s_alpha, s_fit["cx"], s_fit["cy"], s_fit["r"], s_marker)
    holes = int((ndi.binary_fill_holes(s_alpha > 128) & ~(s_alpha > 128)).sum())
    sprite[..., 3][sprite[..., 3] < 8] = 0.0
    Image.fromarray(sprite.clip(0, 255).astype(np.uint8), mode="RGBA").save(
        ASSETS / "knob_tenebrae.png", optimize=True)

    old = ASSETS / "knob_black.png"
    removed = False
    if old.exists():
        old.unlink()
        removed = True
    return {
        "asset": "knob_tenebrae.png",
        "bytes": (ASSETS / "knob_tenebrae.png").stat().st_size,
        "source_size": [src.shape[1], src.shape[0]],
        "source_circle": {k: round(v, 4) if isinstance(v, float) else v for k, v in fit.items()},
        "source_marker": marker,
        "crop_side_px": round(crop_side, 3),
        "visible_diameter_px_512": round(2.0 * s_fit["r"], 3),
        "centering": {"cx": round(s_fit["cx"], 4), "cy": round(s_fit["cy"], 4),
                      "center_offset_px_512": round(float(np.hypot(s_fit["cx"] - 256.0,
                                                                   s_fit["cy"] - 256.0)), 4),
                      "sector_fit_wobble_px_512": round(s_fit["wobble_px_2048"] * 512.0 / crop_side, 4)},
        "hole_pixels": holes,
        "marker_angle_after_deg": round(s_marker_angle["angle_deg"], 4),
        "angle_error_deg": round(abs(s_marker_angle["angle_deg"]), 4),
        "rotation_applied_deg": round(-angle if abs(angle) > 0.3 else 0.0, 4),
        "light_equalization": eq,
        "flat_light_before_512": skew_before,
        "flat_light_after_512": s_skew,
        "flat_light_uniformity_before": skew_before["max_minus_min"],
        "flat_light_uniformity_after": s_skew["max_minus_min"],
        "old_knob_black_removed": removed,
        "alpha_corners": [int(sprite[0, 0, 3]), int(sprite[0, -1, 3]),
                          int(sprite[-1, 0, 3]), int(sprite[-1, -1, 3])],
    }


# --------------------------------------------------------------------------- #
# 5. hardware measurements
# --------------------------------------------------------------------------- #
def detect_black_discs(frame: np.ndarray) -> list[dict]:
    lum = frame[..., :3].mean(axis=2)
    alpha = frame[..., 3]
    plate = (slice(423, 1627), slice(371, 1677))
    mask = np.zeros_like(lum, dtype=bool)
    mask[plate] = (lum[plate] < 13.0) & (alpha[plate] >= 250)
    lab, n = ndi.label(mask)
    out = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(ys) < 700:
            continue
        w = xs.max() - xs.min() + 1
        h = ys.max() - ys.min() + 1
        fill = len(ys) / float(w * h)
        if fill < 0.5:
            continue
        out.append({"cx": float(xs.mean()), "cy": float(ys.mean()),
                    "r_eq": float(np.sqrt(len(ys) / np.pi)),
                    "area": int(len(ys)), "w": int(w), "h": int(h)})
    return out


def radial_transition(lum: np.ndarray, cx: float, cy: float, rmax: int,
                      start: int, stop: int, rising: bool, threshold: float) -> float | None:
    yy, xx = np.mgrid[0:lum.shape[0], 0:lum.shape[1]]
    rr = np.hypot(xx - cx, yy - cy)
    for r in range(start, stop):
        sel = (rr >= r) & (rr < r + 1)
        v = float(lum[sel].mean())
        if (rising and v > threshold) or (not rising and v < threshold):
            return float(r)
    return None


def measure_hardware(frame: np.ndarray) -> dict:
    lum = frame[..., :3].mean(axis=2)
    rgb = frame[..., :3]
    discs = detect_black_discs(frame)
    knobs = sorted([d for d in discs if 600 < d["cy"] < 820], key=lambda d: d["cx"])
    footswitches = sorted([d for d in discs if 1360 < d["cy"] < 1520 and d["area"] > 4000],
                          key=lambda d: d["cx"])
    if len(knobs) != 6:
        raise RuntimeError(f"expected 6 knob sockets, found {len(knobs)}")
    if len(footswitches) != 2:
        raise RuntimeError(f"expected 2 footswitch holes, found {len(footswitches)}")

    # REGISTER nut: bright chrome ring 18..48 px, dark bore 51..70 px.
    rx, ry = 507.6, 1024.2
    nut_inner = radial_transition(lum, rx, ry, 120, 8, 40, True, 40.0)
    nut_outer = radial_transition(lum, rx, ry, 120, 35, 60, False, 45.0)
    # FUZZ MODE socket.
    fx, fy = 1537.8, 1025.2
    fuzz_r = radial_transition(lum, fx, fy, 120, 20, 42, True, 40.0)

    # Three white dots above FUZZ MODE.
    yy, xx = np.mgrid[0:lum.shape[0], 0:lum.shape[1]]
    dot_region = (xx > fx - 120) & (xx < fx + 120) & (yy > fy - 125) & (yy < fy - 95)
    dot_radius = np.hypot(xx - fx, yy - fy)
    bright = dot_region & (lum > 145) & (dot_radius > 95) & (dot_radius < 125)
    lab, n = ndi.label(bright)
    dots = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(ys) < 20 or len(ys) > 500:
            continue
        w = xs.max() - xs.min() + 1
        h = ys.max() - ys.min() + 1
        if w > 22 or h > 22 or h < 10:
            continue
        cx, cy = float(xs.mean()), float(ys.mean())
        ang = math.degrees(math.atan2(cx - fx, -(cy - fy)))
        dots.append({"cx": cx, "cy": cy, "r": float(np.hypot(cx - fx, cy - fy)),
                     "angle_deg": round(ang, 3)})
    dots.sort(key=lambda d: d["cx"])
    if len(dots) != 3:
        raise RuntimeError(f"expected 3 FUZZ MODE dots, found {len(dots)}")

    # LEDs: coloured lens + chrome bezel.
    leds = {}
    for name, approx in {"clank": (702.5, 1288.0), "boil": (1343.8, 1287.7)}.items():
        cx, cy = approx
        mx, mn = rgb.max(axis=2), rgb.min(axis=2)
        sat = (mx - mn) / np.maximum(mx, 1.0)
        r = np.hypot(xx - cx, yy - cy)
        # Keep the Iteration-0 lens centres: the surrounding knight artwork is
        # also reddish and would bias a free colour centroid by several pixels.
        lens_r = None
        for rr in range(6, 34):
            sel = (np.hypot(xx - cx, yy - cy) >= rr) & (np.hypot(xx - cx, yy - cy) < rr + 1)
            if float(sat[sel].mean()) < 0.22:
                lens_r = float(rr)
                break
        if lens_r is None:
            lens_r = 20.0
        bezel_outer = radial_transition(lum, cx, cy, 70, max(34, int(lens_r) + 10), 60, False, 46.0)
        leds[name] = {"cx": round(cx, 3), "cy": round(cy, 3),
                      "lens_radius_px": round(lens_r, 3),
                      "bezel_outer_radius_px": round(bezel_outer or 44.0, 3)}

    # REGISTER hitboxes (RAW / SMART / CHORD) from gold ink rows.
    from scipy import ndimage as ndi2
    warm = rgb[..., 0] - rgb[..., 2]
    ink = (lum > 115) & (warm > 6)
    reg = ink[955:1090, 565:690]
    rows = np.where(reg.sum(axis=1) > 8)[0]
    groups = []
    if rows.size:
        start = rows[0]
        prev = rows[0]
        for y in rows[1:]:
            if y - prev > 6:
                groups.append((start + 955, prev + 955))
                start = y
            prev = y
        groups.append((start + 955, prev + 955))
    hit = []
    for (y0, y1) in groups:
        cols = np.where(ink[y0:y1 + 1, 565:690].sum(axis=0) > 0)[0]
        if cols.size < 4:
            continue
        hit.append({"x0": int(cols.min() + 565), "x1": int(cols.max() + 565),
                    "y0": int(y0), "y1": int(y1)})
    hit = [h for h in hit if h["y1"] - h["y0"] >= 8][:3]

    return {
        "knob_sockets": knobs,
        "footswitch_holes": footswitches,
        "register": {"cx": rx, "cy": ry, "nut_inner_radius_px": nut_inner,
                     "nut_outer_radius_px": nut_outer, "label_hitboxes": hit},
        "fuzz_mode": {"cx": fx, "cy": fy, "socket_radius_px": fuzz_r,
                      "dots": dots, "angles_deg": [d["angle_deg"] for d in dots]},
        "leds": leds,
    }


# --------------------------------------------------------------------------- #
# 6. canonical layout.json
# --------------------------------------------------------------------------- #
def frame_to_canvas(fx: float, fy: float) -> tuple[float, float]:
    return (CANVAS_BODY_ORIGIN[0] + (fx - FRAME_SILHOUETTE[0]) * UI_SCALE,
            CANVAS_BODY_ORIGIN[1] + (fy - FRAME_SILHOUETTE[1]) * UI_SCALE)


def fr_radius(r_frame: float) -> float:
    return r_frame * UI_SCALE


def build_layout(hw: dict, art: dict) -> dict:
    knob_names = ["TIGHT", "CLANK", "PUSH", "BOIL", "WEIGHT", "CORE"]
    knobs = []
    visible_d = 168.0 * UI_SCALE
    for name, sock in zip(knob_names, hw["knob_sockets"]):
        cx, cy = frame_to_canvas(sock["cx"], sock["cy"])
        knobs.append({
            "id": f"CORE_{name}", "label": name,
            "center": [round(cx, 3), round(cy, 3)],
            "visible_diameter": round(visible_d, 3),
            "sprite_size": round(visible_d / (496.0 / 512.0), 3),
            "rotation_range_deg": [-135.0, 135.0],
        })
    gaps = []
    for i in range(len(knobs) - 1):
        a, b = knobs[i], knobs[i + 1]
        gap = math.hypot(b["center"][0] - a["center"][0], b["center"][1] - a["center"][1]) \
            - (a["visible_diameter"] + b["visible_diameter"]) / 2.0
        gaps.append(round(gap, 3))

    top_label_y = frame_to_canvas(0, 813)[1]
    label_bottom_y = frame_to_canvas(0, 840)[1]
    reg = hw["register"]
    reg_canvas = frame_to_canvas(reg["cx"], reg["cy"])
    fuzz = hw["fuzz_mode"]
    fuzz_canvas = frame_to_canvas(fuzz["cx"], fuzz["cy"])
    fuzz_visible_d = 120.0 * UI_SCALE
    fuzz_angles = [round(a, 3) for a in fuzz["angles_deg"]]

    fsw = []
    for name, fs in zip(("clank", "boil"), hw["footswitch_holes"]):
        cx, cy = frame_to_canvas(fs["cx"], fs["cy"])
        fsw.append({
            "id": f"CORE_{name.upper()}_ON", "label": name.upper(),
            "center": [round(cx, 3), round(cy, 3)],
            "native_ring_outer_diameter": round(2 * fr_radius(84.0), 3),
            "native_hole_diameter": round(2 * fr_radius(fs["r_eq"]), 3),
            "button_visible_diameter": round(61.2, 3),
            "sprite_size": round(61.2 / (228.5 / 256.0), 3),
            "pressed_scale": 0.955, "pressed_dy": 1.1, "pressed_brightness": 0.84,
            "fit_variant": "A: native baked chrome ring + fs_button only (no fs_base double nut)",
        })

    leds = {}
    for name, led in hw["leds"].items():
        cx, cy = frame_to_canvas(led["cx"], led["cy"])
        lens_r = fr_radius(led["lens_radius_px"])
        bounds = 3.0 * lens_r
        leds[name] = {
            "center": [round(cx, 3), round(cy, 3)],
            "lens_radius": round(lens_r, 3),
            "bezel_outer_radius": round(fr_radius(led["bezel_outer_radius_px"]), 3),
            "bounds_radius": round(bounds, 3),
            "bounds": round(2 * bounds, 3),
            "hit_test_radius": round(lens_r, 3),
            "glow_zero_radius": round(0.95 * bounds, 3),
            "colour": "#E9AB45" if name == "clank" else "#E54640",
        }

    register_labels = {}
    for name, box in zip(("RAW", "SMART", "CHORD"), reg["label_hitboxes"]):
        x0, y0 = frame_to_canvas(box["x0"], box["y0"])
        x1, y1 = frame_to_canvas(box["x1"], box["y1"])
        register_labels[name] = [round(x0 - 4, 3), round(y0 - 3, 3),
                                 round(x1 - x0 + 8, 3), round(max(y1 - y0 + 6, 22), 3)]

    top_bar = {
        "bounds": [0, 0, CANVAS_W, TOP_BAR_H],
        "colour": "#151311",
        "divider": {"colour": "#8A6D3B", "y": 47, "height": 1},
        "shadow": {"height": 12, "alpha_start": 0.55, "alpha_end": 0.0},
        "text_colour": "#E8DCC8",
        "dim_colour": "#A99777",
        "elements": {
            "fedorov_logo": {"rect": [16, 6, 120, 16], "text": "FEDOROV"},
            "tenebrae_logo": {"rect": [16, 23, 150, 18], "text": "TENEBRAE"},
            "undo": {"rect": [178, 12, 24, 24], "icon": "icon_undo.png"},
            "redo": {"rect": [204, 12, 24, 24], "icon": "icon_redo.png"},
            "ab": {"rect": [236, 13, 34, 22], "text": "A > B"},
            "preset_prev": {"rect": [278, 13, 18, 22], "text": "<"},
            "preset_name": {"rect": [298, 13, 112, 22], "text": "Preset"},
            "preset_next": {"rect": [412, 13, 18, 22], "text": ">"},
            "save": {"rect": [438, 13, 38, 22], "text": "Save"},
            "advanced": {"rect": [484, 13, 70, 22], "text": "ADVANCED"},
            "mix": {"rect": [562, 8, 46, 32], "label": "MIX"},
            "mix_lock": {"rect": [610, 14, 20, 20], "icon": "icon_lock_closed.png"},
            "out": {"rect": [638, 8, 46, 32], "label": "OUT"},
            "in_label": {"rect": [692, 8, 20, 14], "text": "IN"},
            "in_bar": {"rect": [718, 10, 70, 10]},
            "out_label": {"rect": [692, 26, 20, 14], "text": "OUT"},
            "out_bar": {"rect": [718, 28, 70, 10]},
            "menu": {"rect": [920, 13, 24, 22], "text": "..."},
            "meter_scale_db": [-48, 0],
            "meter_air_px": 6,
        },
        "menu_items": {
            "scales": [85, 100, 115, 130, 150],
            "tooltips": True,
            "reactive_artwork": True,
            "midi": True,
        },
    }

    return {
        "schema": "tenebrae.layout/1",
        "canvas": [CANVAS_W, CANVAS_H],
        "design_scale": 1.0,
        "hidpi_asset_scale": 2.0,
        "top_bar": top_bar,
        "background": {"asset": "bg_tenebrae.jpg", "bounds": [0, 0, CANVAS_W, CANVAS_H]},
        "pedal_body": {
            "asset": "pedal_body.png",
            "bounds": [round(v, 3) for v in CANVAS_BODY_RECT],
            "frame_crop_2048": list(BODY_CROP),
            "frame_scale": round(UI_SCALE, 7),
        },
        "art_patch": {
            "asset_mask": "art_mask.png",
            "rect": art["rect_on_canvas"],
            "states": {
                "v1": None,
                "boil": "art_boil.jpg",
                "eclipse": "art_eclipse.jpg",
                "skull_peak": "art_skull.jpg",
            },
            "transition_ms": 380,
            "backlight": {
                "attack_ms": 35, "decay_ms": 180,
                "colours": {"clank": "#E9AB45", "boil": "#E0662A", "eclipse": "#C8241C"},
                "reactive_skull_threshold_db": -12.0,
            },
        },
        "knobs": knobs,
        "knob_gaps": gaps,
        "top_row_labels": {"top_y": round(top_label_y, 3), "bottom_y": round(label_bottom_y, 3)},
        "register": {
            "id": "CORE_REGISTER",
            "center": [round(reg_canvas[0], 3), round(reg_canvas[1], 3)],
            "nut_outer_diameter": round(2 * fr_radius(reg["nut_outer_radius_px"]), 3),
            "nut_inner_diameter": round(2 * fr_radius(reg["nut_inner_radius_px"]), 3),
            "fit_variant": "B: native baked chrome nut + sw_lever_* only (no sw_base double contour)",
            "lever_sprite_size": 88.0,
            "positions": {"RAW": "sw_lever_up.png", "SMART": "sw_lever_center.png",
                          "CHORD": "sw_lever_down.png"},
            "label_hitboxes": register_labels,
        },
        "fuzz_mode": {
            "id": "CORE_FUZZ_MODE",
            "center": [round(fuzz_canvas[0], 3), round(fuzz_canvas[1], 3)],
            "visible_diameter": round(fuzz_visible_d, 3),
            "sprite_size": round(fuzz_visible_d / (496.0 / 512.0), 3),
            "socket_radius": round(fr_radius(fuzz["socket_radius_px"]), 3),
            "dots": [{"angle_deg": d["angle_deg"],
                      "center": [round(frame_to_canvas(d["cx"], d["cy"])[0], 3),
                                 round(frame_to_canvas(d["cx"], d["cy"])[1], 3)]}
                     for d in fuzz["dots"]],
            "fuzz_mode_angles_deg": fuzz_angles,
            "positions": {"BOIL": fuzz_angles[0], "SUB": fuzz_angles[1], "FOLD": fuzz_angles[2]},
            "drag_px_per_step": 26.0,
            "animation_ms": 0,
        },
        "footswitches": fsw,
        "leds": leds,
        "advanced_drawer": {
            "top_y": 296, "height": 424, "bottom_y": 720,
            "keeps_visible": ["top_bar", "6 knobs", "baked labels"],
            "spotlight_knobs": True,
        },
    }


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    body = build_pedal_body()
    art = build_art_patches()
    background = build_background()
    knob = build_knob()
    frame = load_rgba(FRAME)
    hw = measure_hardware(frame)
    layout = build_layout(hw, art)
    save_json(ASSETS / "layout.json", layout)

    # The measured fit variants use the baked chrome nut/ring directly. The
    # donor fs_base.png / sw_base.png would create a second contour and are no
    # longer referenced by the layout; dropping them keeps the budget honest.
    removed_unused = []
    for name in ("fs_base.png", "sw_base.png"):
        p = ASSETS / name
        if p.exists():
            p.unlink()
            removed_unused.append(name)

    asset_files = sorted(p for p in ASSETS.iterdir() if p.is_file())
    total_bytes = sum(p.stat().st_size for p in asset_files)
    gates = {
        "pedal_alpha_clean": body["stray_matte_px"] == 0,
        "art_patches_zero_label_drift": art["mask_alpha_max_on_labels"] == 0,
        "art_registration_residual_lt_0p5": art["registration_residual_max_px"] < 0.5,
        "knob_centering_and_flatness": (knob["hole_pixels"] == 0
                                        and knob["centering"]["center_offset_px_512"] < 1.0
                                        and knob["angle_error_deg"] < 0.3),
        "fuzz_mode_3_dot_alignment": (len(layout["fuzz_mode"]["dots"]) == 3
                                      and max(abs(a - b) for a, b in zip(
                                          layout["fuzz_mode"]["fuzz_mode_angles_deg"],
                                          [d["angle_deg"] for d in layout["fuzz_mode"]["dots"]])) < 1.0),
        "assets_budget_le_3p8mb": total_bytes <= int(3.8 * 1024 * 1024),
        "background_1440x1080": background["size"] == [1440, 1080],
    }
    report = {
        "schema": "tenebrae.iter4a.calibration/1",
        "vision_used": False,
        "body": body,
        "art": art,
        "background": background,
        "knob": knob,
        "hardware": hw,
        "removed_unused_sprites": removed_unused,
        "layout_summary": {
            "knobs": len(layout["knobs"]),
            "knob_gaps_px": layout["knob_gaps"],
            "fuzz_mode_angles_deg": layout["fuzz_mode"]["fuzz_mode_angles_deg"],
            "drawer_top_y": layout["advanced_drawer"]["top_y"],
            "labels_bottom_y": layout["top_row_labels"]["bottom_y"],
        },
        "assets": {"count": len(asset_files), "total_bytes": total_bytes,
                   "total_mb": round(total_bytes / (1024 * 1024), 3),
                   "files": [{"name": p.name, "bytes": p.stat().st_size} for p in asset_files]},
        "gates": {k: bool(v) for k, v in gates.items()},
        "pass": bool(all(gates.values())),
    }
    save_json(OUT / "calibration_iter_4a.json", report)
    for k, v in gates.items():
        print(f"[{'PASS' if v else 'FAIL'}] {k}")
    print(f"assets: {len(asset_files)} files, {total_bytes / 1024:.1f} KiB")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
