#!/usr/bin/env python3
"""Iteration 4A asset calibration — strictly numeric CV, no vision model.

Inputs (read-only ``user/pedal/``):
    pedal_frame_v1.png, pedal_frame_boil.png, pedal_frame_eclipse.png,
    pedal_frame_eclipse_v2.png, knob_tenebrae_flat.png, background_v1.jpeg

Outputs (``assets/``):
    pedal_body.png         cleaned, cropped and 150% HiDPI (1054x972) pedal plate
    pedal_boil.jpg         full-plate BOIL variant, same crop as pedal_body.png
    pedal_eclipse.jpg      full-plate ECLIPSE variant, same crop
    pedal_skull.jpg        full-plate ECLIPSE v2 (audio-reactive peak) variant
    bg_tenebrae.jpg        1440x1080 JPEG window background
    knob_tenebrae.png      512x512 v2 matte knob (texture preserved)
    sw_pos_up.png, sw_pos_center.png, sw_pos_down.png  256x256 full toggle sprites
    pedal_underglow.png    240x180 8-bit ambient underglow mask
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
    "boil_v2": PEDAL / "pedal_frame_boil_v2.png",
    "eclipse": PEDAL / "pedal_frame_eclipse.png",
    "skull": PEDAL / "pedal_frame_eclipse_v2.png",
}
KNOB_V2 = PEDAL / "knob_tenebrae_flat_v2.png"
KNOB = KNOB_V2 if KNOB_V2.exists() else PEDAL / "knob_tenebrae_flat.png"
KNOB_SOURCE = "knob_tenebrae_flat_v2.png" if KNOB_V2.exists() else "knob_tenebrae_flat.png"
TOGGLE_SHEET = PEDAL / "toggle_register_3pos.png"
BG = PEDAL / "background_v1.jpeg"
TRIM_ICON_SRC = PEDAL / "icon_trim.png"

TOP_BAR_H = 48
SIDE_MARGIN = 16
VERT_MARGIN = 12

# Frame geometry from the Iteration 0 audit.
FRAME_SILHOUETTE = (367, 419, 1680, 1630)          # x0, y0, x1, y1 inclusive
BODY_CROP = (365, 417, 1682, 1632)                 # inclusive -> 1318x1216
BODY_TARGET = (1054, 972)                           # 150% HiDPI physical body (~1:1 at 150%)

# Central knight rectangle in 2048-frame coordinates. Kept only as a *static
# registration support exclusion*: the artwork itself changes between variants,
# so it must not drive the sub-pixel alignment any more.
ART_REGISTRATION_RECT = (690, 846, 1430, 1490)

# Full-plate crossfade target: 960x720 canvas, ~38 px air above and below the
# pedal plate (Top Bar ends at y=48). Body crop height maps to 595 px, width to
# ~645 px, i.e. inside the Architect's 630-645 x 580-595 envelope.
CANVAS_W, CANVAS_H = 960, 720
BODY_CANVAS_HEIGHT = 595.0
PLATE_QUALITY = 86

BODY_SCALE_TO_ASSET = BODY_TARGET[0] / (BODY_CROP[2] - BODY_CROP[0])
UI_SCALE = BODY_CANVAS_HEIGHT / float(BODY_CROP[3] - BODY_CROP[1])
CANVAS_BODY_RECT = (
    round((CANVAS_W - (BODY_CROP[2] - BODY_CROP[0]) * UI_SCALE) / 2.0, 3),
    round(TOP_BAR_H + (CANVAS_H - TOP_BAR_H - BODY_CANVAS_HEIGHT) / 2.0, 3),
    round((BODY_CROP[2] - BODY_CROP[0]) * UI_SCALE, 3),
    round(BODY_CANVAS_HEIGHT, 3),
)
CANVAS_BODY_ORIGIN = (
    CANVAS_BODY_RECT[0] - (BODY_CROP[0] - FRAME_SILHOUETTE[0]) * UI_SCALE,
    CANVAS_BODY_RECT[1] - (BODY_CROP[1] - FRAME_SILHOUETTE[1]) * UI_SCALE,
)

# Hardware sizes expressed in 2048-frame units, measured relative to the plate.
KNOB_VISIBLE_FRAME_D = 147.25       # -> ~72.1 px on the 960x720 canvas (-5% vs 4A-fix)
FUZZ_VISIBLE_FRAME_D = 112.0        # -> ~54.9 px on the canvas
FOOTSWITCH_FRAME_D = 114.46         # -> ~56.1 px on the canvas
LEVER_FRAME_SIZE = 164.6 * 1.20     # 4B-fix: +20% -> ~96.7 px on the canvas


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


def largest_alpha_component(rgba: np.ndarray, threshold: int = 8) -> np.ndarray:
    """Drop tiny AI specks so circle/hex fits are driven by the real body."""
    out = rgba.copy()
    mask = out[..., 3] >= threshold
    lab, n = ndi.label(mask)
    if n <= 1:
        out[..., 3][~mask] = 0.0
        return out
    sizes = ndi.sum(mask, lab, index=np.arange(1, n + 1))
    keep = int(np.argmax(sizes)) + 1
    out[..., 3][lab != keep] = 0.0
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
def build_emissive_bloom(pm: np.ndarray, body_alpha: np.ndarray) -> tuple[np.ndarray, dict]:
    """Extract hot/warm pixels (lava, armour cracks, eyes) and build a soft bloom."""
    r, g, b = pm[..., 0], pm[..., 1], pm[..., 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    hot = ((lum > 108.0) & (r > 112.0) & (r > g * 1.04) & (r > b * 1.22)
           & (body_alpha > 24.0))
    score = np.clip((r - b) / 120.0, 0.0, 1.0)
    core = hot.astype(np.float64) * (0.45 + 0.55 * score)

    def blur(channel: np.ndarray, sigma: float) -> np.ndarray:
        return ndi.gaussian_filter(channel, sigma=sigma, mode="nearest")

    small = blur(core, 4.0)
    large = blur(core, 14.0)
    smax = float(small.max()) or 1.0
    lmax = float(large.max()) or 1.0
    intensity = np.clip(0.62 * small / smax + 0.38 * large / lmax, 0.0, 1.0)

    # Colour: blur the warm plate colour weighted by the core mask, then
    # normalise by the blurred mask so the bloom keeps the lava hue.
    weight = blur(core, 5.0)
    colour = np.zeros_like(pm)
    for c in range(3):
        colour[..., c] = blur(pm[..., c] * core, 5.0) / np.maximum(weight, 1.0e-6)
    colour = np.where(weight[..., None] > 1.0e-5, colour, 0.0)
    # Lift the core toward incandescent amber.
    colour = np.clip(colour * 0.65 + np.array([255.0, 148.0, 48.0]) * 0.35, 0, 255)

    rgba = np.dstack([colour, intensity * 255.0])
    rgba8 = rgba.clip(0, 255).astype(np.uint8)
    rgba8[..., 3][rgba8[..., 3] < 3] = 0
    half8 = np.asarray(Image.fromarray(rgba8, mode="RGBA")
                       .resize((BODY_TARGET[0] // 2, BODY_TARGET[1] // 2), Image.LANCZOS)).copy()
    half8[..., 3][half8[..., 3] < 3] = 0
    # Posterise the smooth bloom to keep the RGBA PNG compact (~60-90 KB).
    half8[..., :3] &= 0xF0
    half8[..., 3] &= 0xE0
    stats = {
        "hot_pixels_full": int(hot.sum()),
        "hot_fraction": round(float(hot.mean()), 6),
        "alpha_coverage_half": round(float((half8[..., 3] > 8).mean()), 5),
        "peak_alpha_half": int(half8[..., 3].max()),
    }
    return half8, stats


def build_plate_variants() -> dict:
    """Full-plate RGB variants, same crop/size as pedal_body.png, aligned to v1."""
    frame = load_rgba(FRAME)
    ref_lum = frame[..., :3].mean(axis=2)
    ref_alpha = frame[..., 3]
    x0, y0, x1, y1 = ART_REGISTRATION_RECT

    # Static registration support: opaque plate minus the central knight (its art
    # changes between variants) and minus all baked label/logo bands.
    static = (ref_alpha > 250)
    static[y0 - 30:y1 + 30, x0 - 30:x1 + 30] = False
    static[800:850, :] = False
    static[1495:1635, :] = False

    cx0, cy0, cx1, cy1 = BODY_CROP
    crop_w, crop_h = cx1 - cx0, cy1 - cy0
    body_alpha = load_rgba(ASSETS / "pedal_body.png")[..., 3]
    registrations = {}
    plates = {}
    for name, path in VARIANTS.items():
        mov = load_rgba(path)
        mov_lum = mov[..., :3].mean(axis=2)
        dx, dy, residual = estimate_shift(ref_lum, mov_lum, static)
        shifted = np.stack([
            ndi.shift(mov[..., c], (dy, dx), order=3, mode="nearest")
            for c in range(3)
        ], axis=2)
        full = shifted[cy0:cy1, cx0:cx1]
        # Resize the whole plate exactly like pedal_body.png (opaque alpha tile).
        pm = premultiplied_resize(np.dstack([full, np.full((crop_h, crop_w), 255.0)]),
                                  BODY_TARGET, Image.LANCZOS)[..., :3]
        asset = f"pedal_{name}.jpg"
        Image.fromarray(pm.clip(0, 255).astype(np.uint8), mode="RGB").save(
            ASSETS / asset, quality=PLATE_QUALITY, subsampling=0, optimize=True)
        bloom, bloom_stats = build_emissive_bloom(pm, body_alpha)
        bloom_asset = ("pedal_boil_v2_bloom.png" if name == "boil_v2"
                       else f"pedal_emissive_{name}.png")
        Image.fromarray(bloom, mode="RGBA").save(ASSETS / bloom_asset, optimize=True,
                                                 compress_level=9)
        plates[name] = {
            "asset": asset,
            "bloom_asset": bloom_asset,
            "bloom_bytes": (ASSETS / bloom_asset).stat().st_size,
            "bloom_size": [bloom.shape[1], bloom.shape[0]],
            "bloom": bloom_stats,
            "bytes": (ASSETS / asset).stat().st_size,
            "size": list(BODY_TARGET),
            "registration": {
                "dx_px": round(dx, 4), "dy_px": round(dy, 4),
                "residual_px": round(float(math.hypot(dx, dy)), 4),
                "l1_cost": round(residual, 5),
            },
        }
        registrations[name] = plates[name]["registration"]

    return {
        "full_frame": True,
        "clip_to_body_alpha": True,
        "same_crop_as_body": list(BODY_CROP),
        "plate_size": list(BODY_TARGET),
        "quality": PLATE_QUALITY,
        "states": {"v1": None, "boil": "pedal_boil.jpg",
                   "boil_v2": "pedal_boil_v2.jpg",
                   "eclipse": "pedal_eclipse.jpg", "skull_peak": "pedal_skull.jpg"},
        "plates": plates,
        "registration_residual_max_px": round(max(r["residual_px"] for r in registrations.values()), 4),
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
# 3b. Top Bar trim toggle icon (14 px glyph in a 22x22 button)
# --------------------------------------------------------------------------- #
def build_trim_icon() -> dict:
    src = clean_alpha(load_rgba(TRIM_ICON_SRC))
    alpha = src[..., 3]
    ys, xs = np.where(alpha > 8)
    if len(xs) == 0:
        raise RuntimeError("icon_trim.png has no opaque pixels")
    crop = src[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    ch, cw = crop.shape[:2]
    scale = min(200.0 / cw, 200.0 / ch)
    nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
    resized = premultiplied_resize(crop, (nw, nh))
    # Normalise RGB to soft white so the UI can tint the alpha silhouette to
    # #F0C76E (ON) / #7A6E5C (OFF) without source colour bleed.
    out = np.zeros((256, 256, 4), dtype=np.float64)
    ox, oy = (256 - nw) // 2, (256 - nh) // 2
    out[oy:oy + nh, ox:ox + nw, :3] = 255.0
    out[oy:oy + nh, ox:ox + nw, 3] = resized[..., 3]
    out[..., 3][out[..., 3] < 8] = 0.0
    dst = ASSETS / "icon_trim.png"
    Image.fromarray(out.clip(0, 255).astype(np.uint8), mode="RGBA").save(
        dst, optimize=True)
    check = np.asarray(Image.open(dst).convert("RGBA"))
    return {
        "asset": "icon_trim.png",
        "source": str(TRIM_ICON_SRC.relative_to(ROOT)),
        "source_size": list(Image.open(TRIM_ICON_SRC).size),
        "crop_bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
        "size": [int(check.shape[1]), int(check.shape[0])],
        "glyph_bbox": [ox, oy, nw, nh],
        "glyph_aspect": round(float(nw) / float(nh), 4),
        "bytes": dst.stat().st_size,
        "display_px": 14,
        "button_px": [22, 22],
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


def flatten_knob_cap(sprite: np.ndarray, cx: float, cy: float, r: float,
                     marker_mask: np.ndarray) -> tuple[np.ndarray, dict]:
    """Replace the AI swirls inside r<0.78R with clean satin-anodised metal.

    The outer knurling and the white marker are preserved byte-for-byte; only
    the flat cap receives a uniform matte base plus deterministic micro-noise.
    """
    out = sprite.copy()
    alpha = out[..., 3]
    yy, xx = np.mgrid[0:out.shape[0], 0:out.shape[1]]
    rr = np.hypot(xx - cx, yy - cy)
    protect = ndi.binary_dilation(marker_mask, iterations=2)
    cap = (rr < 0.80 * r) & (alpha > 0) & ~protect
    if not cap.any():
        return out, {"cap_pixels": 0, "uniformity_max_minus_min": 0.0}

    lum = out[..., :3].mean(axis=2)
    base = float(np.median(lum[(rr < 0.74 * r) & (alpha > 0) & ~protect]))
    base = max(26.0, base - 5.0)
    rng = np.random.default_rng(0x4B7F1)
    noise = rng.normal(0.0, 1.15, (out.shape[0], out.shape[1]))
    radial = np.clip(1.0 - rr / (0.78 * r), 0.0, 1.0)
    target = base + noise + 2.2 * radial
    # Feathered seam: full synthetic cap for rr<0.74R, untouched knurling >0.79R.
    w = np.clip((0.79 * r - rr) / (0.05 * r), 0.0, 1.0)
    w = w * w * (3.0 - 2.0 * w)
    w[protect] = 0.0
    for c in range(3):
        out[..., c] = out[..., c] * (1.0 - w) + target * w
    out[..., 3] = alpha

    cap_lum = out[..., :3].mean(axis=2)
    ang = (np.degrees(np.arctan2(xx - cx, -(yy - cy))) + 360.0) % 360.0
    inner = (rr < 0.74 * r) & (alpha > 128) & ~protect
    medians = []
    for a0, a1 in ((0, 90), (90, 180), (180, 270), (270, 360)):
        sel = inner & (ang >= a0) & (ang < a1)
        if sel.any():
            medians.append(float(np.median(cap_lum[sel])))
    uniformity = round(max(medians) - min(medians), 4) if medians else 0.0
    return out, {
        "cap_pixels": int(cap.sum()),
        "matte_base_l": round(base, 3),
        "micro_noise_sigma": 1.15,
        "radial_lift": 2.2,
        "uniformity_max_minus_min": uniformity,
    }


def build_knob() -> dict:
    src = load_rgba(KNOB)
    src = clean_alpha(src)
    src = largest_alpha_component(src)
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
    eq = {"applied": False, "reason": "v2 source texture preserved byte-for-byte"}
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
    # Fill any transparent hole inside the solid knob (0 hole pixels), without
    # touching the original bead-blasted cap texture or the knurled rim.
    filled = ndi.binary_fill_holes(s_alpha > 128)
    s_alpha = s_alpha.copy()
    s_alpha[filled & ~(s_alpha > 128)] = 255.0
    sprite[..., 3] = s_alpha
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
        "source_asset": KNOB_SOURCE,
        "texture_preserved": True,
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
        "sector_uniformity": s_skew["max_minus_min"],
        "flat_light_uniformity_before": skew_before["max_minus_min"],
        "flat_light_uniformity_after": s_skew["max_minus_min"],
        "old_knob_black_removed": removed,
        "alpha_corners": [int(sprite[0, 0, 3]), int(sprite[0, -1, 3]),
                          int(sprite[-1, 0, 3]), int(sprite[-1, -1, 3])],
    }


# --------------------------------------------------------------------------- #
# 5. 3-position toggle sprites + wide Gaussian underglow
# --------------------------------------------------------------------------- #
def build_toggle_sprites(hw: dict) -> dict:
    """Split the 1x3 sheet into three 256x256 sprites, one nut centre/scale."""
    if not TOGGLE_SHEET.exists():
        raise RuntimeError("toggle_register_3pos.png is missing")
    sheet = clean_alpha(load_rgba(TOGGLE_SHEET))
    alpha = sheet[..., 3]
    cols = (alpha > 8).sum(axis=0)
    runs = []
    start = None
    for x in range(alpha.shape[1] + 1):
        on = x < alpha.shape[1] and cols[x] > 0
        if on and start is None:
            start = x
        elif not on and start is not None:
            if x - start > 100:
                runs.append((start, x - 1))
            start = None
    if len(runs) != 3:
        raise RuntimeError(f"expected 3 toggle sprites, found {len(runs)}")

    native_nut_d = 2.0 * fr_radius(hw["register"]["nut_outer_radius_px"])
    lever_canvas = fr_radius(LEVER_FRAME_SIZE)
    target_nut_256 = (native_nut_d + 3.0) * 256.0 / lever_canvas

    states = ("up", "center", "down")
    sprites = {}
    audits = {}
    for name, (x0, x1) in zip(states, runs):
        crop = sheet[:, x0:x1 + 1]
        crop = largest_alpha_component(crop)
        ys, xs = np.where(crop[..., 3] > 8)
        crop = crop[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        ch, cw = crop.shape[:2]
        mask = crop[..., 3] > 8
        dist = ndi.distance_transform_edt(mask)
        nut_cy, nut_cx = (float(v) for v in np.unravel_index(np.argmax(dist), dist.shape))
        widths = mask.sum(axis=1)
        y_nut = int(np.argmax(widths))
        nx = np.where(mask[y_nut])[0]
        nut_d = float(nx.max() - nx.min() + 1)
        scale = target_nut_256 / nut_d
        nw, nh = max(1, round(cw * scale)), max(1, round(ch * scale))
        resized = premultiplied_resize(crop, (nw, nh))
        out = np.zeros((256, 256, 4), dtype=np.float64)
        ox = int(round(128.0 - nut_cx * scale))
        oy = int(round(128.0 - nut_cy * scale))
        sx0, sy0 = max(0, -ox), max(0, -oy)
        dx0, dy0 = max(0, ox), max(0, oy)
        ww = min(nw - sx0, 256 - dx0)
        hh = min(nh - sy0, 256 - dy0)
        out[dy0:dy0 + hh, dx0:dx0 + ww] = resized[sy0:sy0 + hh, sx0:sx0 + ww]
        # Sub-pixel half-pixel correction puts the nut centre exactly on
        # (128, 128) in all three states.
        out = np.stack([ndi.shift(out[..., c], (0.5, 0.5), order=1, mode="constant")
                        for c in range(4)], axis=2)

        a = out[..., 3]
        a[a < 8] = 0.0
        filled = ndi.binary_fill_holes(a > 128)
        a[filled & ~(a > 128)] = 255.0
        out[..., 3] = a
        holes = int((ndi.binary_fill_holes(a > 128) & ~(a > 128)).sum())

        m = a > 8
        # Re-measure the nut centre with the same distance-transform rule used
        # on the source, so rounding in the paste step cannot bias alignment.
        d2 = ndi.distance_transform_edt(m)
        out_cy, out_cx = (float(v) for v in np.unravel_index(np.argmax(d2), d2.shape))
        lum = out[..., :3].mean(axis=2)
        bore = lum[123:134, 123:134]
        bore_mean = float(bore.mean()) if bore.size else 0.0
        asset = f"sw_pos_{name}.png"
        Image.fromarray(out.clip(0, 255).astype(np.uint8), mode="RGBA").save(
            ASSETS / asset, optimize=True)
        sprites[name] = asset
        audits[name] = {
            "asset": asset,
            "bytes": (ASSETS / asset).stat().st_size,
            "source_crop": [x0, int(ys.min()), x1 - x0 + 1, int(ys.max() - ys.min() + 1)],
            "source_nut_diameter_px": round(nut_d, 3),
            "target_nut_diameter_px_256": round(target_nut_256, 3),
            "scale": round(scale, 6),
            "nut_centre_256": [round(out_cx, 4), round(out_cy, 4)],
            "nut_centre_error_px": round(float(np.hypot(out_cx - 128.0, out_cy - 128.0)), 4),
            "hole_pixels": holes,
            "bore_luma_mean": round(bore_mean, 3),
            "bore_no_black_hole": bool(bore_mean > 20.0),
        }

    for old in ("sw_lever_up.png", "sw_lever_center.png", "sw_lever_down.png"):
        p = ASSETS / old
        if p.exists():
            p.unlink()

    alignment = max(abs(audits[s]["nut_centre_256"][0] - 128.0)
                    + abs(audits[s]["nut_centre_256"][1] - 128.0) for s in states)
    return {
        "states": sprites,
        "native_nut_outer_diameter_px": round(native_nut_d, 3),
        "lever_canvas_px": round(lever_canvas, 3),
        "nut_alignment_error": round(float(alignment), 4),
        "all_holes_filled": all(audits[s]["hole_pixels"] == 0 for s in states),
        "bore_no_black_hole": all(audits[s]["bore_no_black_hole"] for s in states),
        "sprites": audits,
    }


def build_underglow() -> dict:
    """240x180 L-mask, 48-60 px Gaussian halo in 960x720 coordinates."""
    body = load_rgba(ASSETS / "pedal_body.png")
    canvas = np.zeros((CANVAS_H, CANVAS_W), dtype=np.float64)
    bx, by, bw, bh = CANVAS_BODY_RECT
    ba = np.asarray(Image.fromarray(body[..., 3].clip(0, 255).astype(np.uint8), mode="L")
                    .resize((int(round(bw)), int(round(bh))), Image.LANCZOS), dtype=np.float64)
    x0, y0 = int(round(bx)), int(round(by))
    canvas[y0:y0 + ba.shape[0], x0:x0 + ba.shape[1]] = ba / 255.0
    canvas = ndi.binary_fill_holes(canvas > 0.5).astype(np.float64)
    quarter = np.asarray(Image.fromarray((canvas * 255).clip(0, 255).astype(np.uint8), mode="L")
                         .resize((CANVAS_W // 4, CANVAS_H // 4), Image.LANCZOS),
                         dtype=np.float64) / 255.0
    glow = ndi.gaussian_filter(quarter, sigma=14.0, mode="nearest")
    peak = float(glow.max()) or 1.0
    glow /= peak

    yy, xx = np.mgrid[0:glow.shape[0], 0:glow.shape[1]]
    dist_px = np.minimum.reduce([xx * 4.0, yy * 4.0,
                                 (glow.shape[1] - 1 - xx) * 4.0,
                                 (glow.shape[0] - 1 - yy) * 4.0])
    t = np.clip((dist_px - 10.0) / 60.0, 0.0, 1.0)
    fade = t * t * (3.0 - 2.0 * t)
    glow *= fade
    glow[dist_px <= 10.0] = 0.0
    glow = np.clip(glow, 0.0, 1.0)
    mask = (glow * 255.0 + 0.5).astype(np.uint8)
    Image.fromarray(mask, mode="L").save(ASSETS / "pedal_underglow.png", optimize=True)

    dx = np.abs(np.diff(glow, axis=1))
    dy = np.abs(np.diff(glow, axis=0))
    border = max(float(glow[0].max()), float(glow[-1].max()),
                 float(glow[:, 0].max()), float(glow[:, -1].max()))
    up = np.asarray(Image.fromarray(mask, mode="L").resize((CANVAS_W, CANVAS_H),
                                                           Image.LANCZOS),
                    dtype=np.float64) / 255.0
    up_dx = np.abs(np.diff(up, axis=1))
    up_dy = np.abs(np.diff(up, axis=0))
    max_step_canvas = float(max(up_dx.max(), up_dy.max()))
    return {
        "asset": "pedal_underglow.png",
        "bytes": (ASSETS / "pedal_underglow.png").stat().st_size,
        "size": [CANVAS_W // 4, CANVAS_H // 4],
        "mode": "L",
        "sigma_quarter_px": 14.0,
        "sigma_canvas_px": 56.0,
        "peak": round(float(glow.max()), 5),
        "border_max": round(border, 6),
        "max_step_quarter": round(float(max(dx.max(), dy.max())), 6),
        "max_step_canvas": round(max_step_canvas, 6),
        "underglow_smooth_falloff": bool(border == 0.0 and max_step_canvas < 0.02),
    }


# --------------------------------------------------------------------------- #
# 6. hardware measurements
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
    alpha = frame[..., 3]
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

    # Three white round indicator dots on the upper arc of FUZZ MODE. Earlier
    # Iteration-4A code looked at r~109 px and latched onto the letters of the
    # baked "BOIL / SUB / FOLD" labels, producing a bogus +/-8 deg. The real dots
    # are compact 10x10 px discs at r~83 px.
    yy, xx = np.mgrid[0:lum.shape[0], 0:lum.shape[1]]
    dot_radius = np.hypot(xx - fx, yy - fy)
    dot_angle = np.degrees(np.arctan2(xx - fx, -(yy - fy)))
    bright = ((lum > 150) & (dot_radius >= 70.0) & (dot_radius <= 120.0)
              & (np.abs(dot_angle) <= 65.0))
    lab, n = ndi.label(bright, structure=np.ones((3, 3)))
    sectors = {"left": (-65.0, -18.0), "center": (-12.0, 12.0), "right": (18.0, 65.0)}
    found = {k: [] for k in sectors}
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(ys) < 30 or len(ys) > 400:
            continue
        w = xs.max() - xs.min() + 1
        h = ys.max() - ys.min() + 1
        fill = len(ys) / float(w * h)
        aspect = min(w, h) / float(max(w, h))
        if not (6 <= w <= 14 and 6 <= h <= 14 and fill >= 0.6 and aspect >= 0.7):
            continue
        cx, cy = float(xs.mean()), float(ys.mean())
        ang = math.degrees(math.atan2(cx - fx, -(cy - fy)))
        for key, (a0, a1) in sectors.items():
            if a0 <= ang <= a1:
                found[key].append({"cx": cx, "cy": cy,
                                   "r": float(np.hypot(cx - fx, cy - fy)),
                                   "angle_deg": round(ang, 3), "area": int(len(ys)),
                                   "fill": round(fill, 3)})
    dots = []
    for key in ("left", "center", "right"):
        if not found[key]:
            raise RuntimeError(f"no FUZZ MODE dot in {key} sector")
        dots.append(sorted(found[key], key=lambda d: -d["area"])[0])

    # Baked BOIL / SUB / FOLD words around the FUZZ MODE knob (frame coords).
    # Exclude the knob socket and the three white indicator dots above it.
    word_ink = ((lum > 110.0) & (alpha >= 200.0)
                & (dot_radius > 70.0) & (dot_radius < 165.0)
                & (np.abs(dot_angle) <= 65.0))
    for d in dots:
        word_ink &= np.hypot(xx - d["cx"], yy - d["cy"]) > 9.0
    word_grouped = ndi.binary_dilation(word_ink, structure=np.ones((3, 9)))
    wlab, wn = ndi.label(word_grouped)
    word_boxes = []
    for i in range(1, wn + 1):
        wys, wxs = np.where((wlab == i) & word_ink)
        if len(wys) < 120:
            continue
        ww = int(wxs.max() - wxs.min() + 1)
        wh = int(wys.max() - wys.min() + 1)
        if ww < 25 or wh < 10:
            continue
        word_boxes.append({
            "x0": int(wxs.min()), "x1": int(wxs.max()),
            "y0": int(wys.min()), "y1": int(wys.max()),
            "pixels": int(len(wys)),
        })
    word_boxes = sorted(word_boxes, key=lambda b: b["x0"])
    if len(word_boxes) != 3:
        raise RuntimeError(f"expected 3 FUZZ MODE words, found {len(word_boxes)}")
    for label, box in zip(("BOIL", "SUB", "FOLD"), word_boxes):
        box["label"] = label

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
                      "dots": dots, "angles_deg": [d["angle_deg"] for d in dots],
                      "word_rects_frame": word_boxes},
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
    visible_d = KNOB_VISIBLE_FRAME_D * UI_SCALE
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
    fuzz_visible_d = FUZZ_VISIBLE_FRAME_D * UI_SCALE
    fuzz_angles = [round(a, 3) for a in fuzz["angles_deg"]]
    fuzz_word_rects = []
    for box in fuzz["word_rects_frame"]:
        x0, y0 = frame_to_canvas(float(box["x0"]), float(box["y0"]))
        x1, y1 = frame_to_canvas(float(box["x1"] + 1), float(box["y1"] + 1))
        fuzz_word_rects.append([round(x0, 3), round(y0, 3),
                                round(x1 - x0, 3), round(y1 - y0, 3)])
    fuzz_dot_centers = [
        [round(frame_to_canvas(d["cx"], d["cy"])[0], 3),
         round(frame_to_canvas(d["cx"], d["cy"])[1], 3)]
        for d in fuzz["dots"]
    ]

    fsw = []
    for name, fs in zip(("clank", "boil"), hw["footswitch_holes"]):
        cx, cy = frame_to_canvas(fs["cx"], fs["cy"])
        fsw.append({
            "id": f"CORE_{name.upper()}_ON", "label": name.upper(),
            "center": [round(cx, 3), round(cy, 3)],
            "native_ring_outer_diameter": round(2 * fr_radius(84.0), 3),
            "native_hole_diameter": round(2 * fr_radius(fs["r_eq"]), 3),
            "button_visible_diameter": round(fr_radius(FOOTSWITCH_FRAME_D), 3),
            "sprite_size": round(fr_radius(FOOTSWITCH_FRAME_D) / (228.5 / 256.0), 3),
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
            # 4B-fix2: vst_glitch_knight grid with the brand tightened to text.
            "logo": {"rect": [12, 10, 84, 28], "text": "FEDOROV / TENEBRAE"},
            "div_brand": {"rect": [102, 14, 1, 20]},
            "undo": {"rect": [112, 10, 28, 28], "icon": "icon_undo.png"},
            "redo": {"rect": [148, 10, 28, 28], "icon": "icon_redo.png"},
            "ab": {"rect": [186, 10, 58, 28], "text": "A > B"},
            "div_history": {"rect": [254, 14, 1, 20]},
            "prev": {"rect": [264, 10, 22, 28], "text": "<"},
            "preset": {"rect": [294, 10, 158, 28], "text": "Preset"},
            "next": {"rect": [460, 10, 22, 28], "text": ">"},
            "save": {"rect": [490, 10, 28, 28], "text": "Save"},
            "div_preset": {"rect": [528, 14, 1, 20]},
            "advanced": {"rect": [538, 10, 76, 28], "text": "ADVANCED"},
            "div_adv": {"rect": [624, 14, 1, 20]},
            "mix_label": {"rect": [634, 16, 24, 16], "text": "MIX"},
            "mix_knob": {"rect": [666, 10, 28, 28]},
            "mix_lock": {"rect": [702, 10, 22, 28], "icon": "icon_lock_closed.png"},
            "out_label": {"rect": [732, 16, 24, 16], "text": "OUT"},
            "out_knob": {"rect": [764, 10, 28, 28]},
            "out_trim": {"rect": [800, 10, 22, 28], "icon": "icon_trim.png"},
            "meter": {"rect": [831, 10, 86, 28]},
            "menu": {"rect": [934, 10, 20, 28], "text": "..."},
        },
        "preset_slots": {"pad": 6, "name_pad": 8, "star_w": 12, "star_gap": 4,
                         "arrow_w": 18, "star": "*", "arrow": "v"},
        "grid": {
            "source": "vst_glitch_knight",
            "control_height": 28,
            "icon_px": 16,
            "lock_icon_px": 14,
            "trim_icon_px": 14,
            "trim_button_px": [22, 28],
            "font_floor_px": 11.5,
            "preset_width": 158,
            "fits_960": True,
        },
        "menu_items": {
            "scales": [85, 100, 115, 130, 150],
            "tooltips": True,
            "reactive_artwork": True,
            "midi": True,
        },
    }

    # Advanced drawer sits strictly below the freshly scaled baked labels with
    # at least 10 px of air, never touching them.
    drawer_top = float(math.ceil((label_bottom_y + 10.0) / 2.0) * 2.0)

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
        "plate_states": {
            "full_frame": True,
            "clip_to_body_alpha": True,
            "asset_mask": None,
            "states": art["states"],
            "plate_size": art["plate_size"],
            "transition_ms": 380,
            "backlight": {
                "mode": "silhouette_edge_outside",
                "max_alpha": 0.14,
                "interior_alpha": 0.0,
                "band_px": 26.0,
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
            "lever_sprite_size": round(fr_radius(LEVER_FRAME_SIZE), 3),
            "positions": {"RAW": "sw_pos_up.png", "SMART": "sw_pos_center.png",
                          "CHORD": "sw_pos_down.png"},
            "label_hitboxes": register_labels,
        },
        "fuzz_mode_word_rects": fuzz_word_rects,
        "fuzz_mode_dot_centers": fuzz_dot_centers,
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
            "labels_top_y": round(frame_to_canvas(0, 1118)[1], 3),
        },
        "footswitches": fsw,
        "leds": leds,
        "advanced_drawer": {
            "top_y": drawer_top,
            "height": round(CANVAS_H - drawer_top, 3),
            "bottom_y": CANVAS_H,
            "air_below_labels_px": round(drawer_top - label_bottom_y, 3),
            "keeps_visible": ["top_bar", "6 knobs", "baked labels"],
            "spotlight_knobs": True,
        },
    }


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    body = build_pedal_body()
    art = build_plate_variants()
    background = build_background()
    trim_icon = build_trim_icon()
    knob = build_knob()
    frame = load_rgba(FRAME)
    hw = measure_hardware(frame)
    toggle = build_toggle_sprites(hw)
    underglow = build_underglow()
    layout = build_layout(hw, art)
    save_json(ASSETS / "layout.json", layout)

    # The measured fit variants use the baked chrome nut/ring directly. The
    # donor fs_base.png / sw_base.png would create a second contour and are no
    # longer referenced by the layout; dropping them keeps the budget honest.
    removed_unused = []
    for name in ("fs_base.png", "sw_base.png", "art_boil.jpg", "art_eclipse.jpg",
                 "art_skull.jpg", "art_mask.png"):
        p = ASSETS / name
        if p.exists():
            p.unlink()
            removed_unused.append(name)

    asset_files = sorted(p for p in ASSETS.iterdir() if p.is_file())
    total_bytes = sum(p.stat().st_size for p in asset_files)
    bloom_paths = [ASSETS / f"pedal_emissive_{n}.png" for n in ("boil", "eclipse", "skull")]
    bloom_paths.append(ASSETS / "pedal_boil_v2_bloom.png")
    bloom_ok = all(p.exists() for p in bloom_paths) and len(bloom_paths) == 4
    for p in bloom_paths:
        if not p.exists():
            bloom_ok = False
            continue
        with Image.open(p) as im:
            bloom_ok = bloom_ok and im.size == (BODY_TARGET[0] // 2, BODY_TARGET[1] // 2) \
                and p.stat().st_size <= 220_000
    elements = layout["top_bar"]["elements"]
    grid_ok = all(0 <= e["rect"][0] and e["rect"][0] + e["rect"][2] <= CANVAS_W
                  and e["rect"][1] >= 0 and e["rect"][1] + e["rect"][3] <= TOP_BAR_H
                  for e in elements.values())
    grid_ok = grid_ok and all(elements[k]["rect"][2] == elements[k]["rect"][3]
                              for k in ("undo", "redo", "save"))
    grid_ok = grid_ok and elements["preset"]["rect"][2] >= 150
    trim_el = elements.get("out_trim")
    out_k = elements["out_knob"]["rect"]
    meter_rect = elements["meter"]["rect"]
    trim_ok = (trim_el is not None
               and trim_el["rect"][2:] == elements["mix_lock"]["rect"][2:]
               and trim_el["rect"][0] == out_k[0] + out_k[2] + 8
               and trim_el["rect"][1] == out_k[1]
               and meter_rect[0] >= trim_el["rect"][0] + trim_el["rect"][2] + 8
               and (ASSETS / "icon_trim.png").exists())
    slots = layout["top_bar"]["preset_slots"]
    p = elements["preset"]["rect"]
    arrow_x = p[0] + p[2] - slots["pad"] - slots["arrow_w"]
    star_x = arrow_x - slots["star_gap"] - slots["star_w"]
    slots_ok = (arrow_x >= p[0] + slots["name_pad"] + 20
                and star_x >= p[0] + slots["name_pad"] + 20
                and star_x + slots["star_w"] <= arrow_x - slots["star_gap"])
    fz_angles = layout["fuzz_mode"]["fuzz_mode_angles_deg"]
    fz_ok = (len(fz_angles) == 3
             and -55.0 <= fz_angles[0] <= -25.0
             and abs(fz_angles[1]) <= 3.0
             and 25.0 <= fz_angles[2] <= 55.0
             and abs(abs(fz_angles[0]) - abs(fz_angles[2])) < 4.0)
    word_rects = layout["fuzz_mode_word_rects"]
    dot_centers = layout["fuzz_mode_dot_centers"]
    wfz = layout["fuzz_mode"]
    knob_cx, knob_cy = wfz["center"]
    knob_r = float(wfz["visible_diameter"]) * 0.5

    def rects_overlap(a, b, eps=1e-6):
        return (a[0] < b[0] + b[2] - eps and a[0] + a[2] > b[0] + eps
                and a[1] < b[1] + b[3] - eps and a[1] + a[3] > b[1] + eps)

    def rect_hits_circle(r, cx, cy, radius):
        nx = min(max(cx, r[0]), r[0] + r[2])
        ny = min(max(cy, r[1]), r[1] + r[3])
        return math.hypot(nx - cx, ny - cy) < radius

    words_ok = (len(word_rects) == 3 and len(dot_centers) == 3)
    if words_ok:
        for i in range(3):
            for j in range(i + 1, 3):
                words_ok = words_ok and not rects_overlap(word_rects[i], word_rects[j])
            words_ok = words_ok and not rect_hits_circle(word_rects[i], knob_cx, knob_cy, knob_r)
            words_ok = words_ok and word_rects[i][2] > 15.0 and word_rects[i][3] > 6.0
        words_ok = words_ok and (word_rects[0][0] + word_rects[0][2] <= knob_cx
                                 and abs((word_rects[1][0] + word_rects[1][2] * 0.5) - knob_cx) < 8.0
                                 and word_rects[2][0] >= knob_cx)
    gates = {
        "trim_button_22x22_right_of_out": bool(trim_ok),
        "pedal_alpha_clean": body["stray_matte_px"] == 0,
        "plate_registration_residual_lt_0p1": art["registration_residual_max_px"] < 0.1,
        "boil_v2_registration_residual_lt_0p1":
            art["plates"]["boil_v2"]["registration"]["residual_px"] < 0.1,
        "plate_size_matches_body": all(p["size"] == list(BODY_TARGET) for p in art["plates"].values()),
        "knob_centering_and_flatness": (knob["hole_pixels"] == 0
                                        and knob["centering"]["center_offset_px_512"] < 1.0
                                        and knob["angle_error_deg"] < 0.3),
        "knob_texture_preserved": bool(knob["texture_preserved"]),
        "emissive_bloom_4_states": bloom_ok,
        "toggle_3pos_nut_alignment": (toggle["nut_alignment_error"] < 1.0
                                      and toggle["all_holes_filled"]
                                      and toggle["bore_no_black_hole"]),
        "underglow_smooth_falloff": bool(underglow["underglow_smooth_falloff"]),
        "topbar_reference_grid_fits_960": bool(grid_ok and slots_ok),
        "fuzz_mode_3_dot_arc": fz_ok,
        "fuzz_mode_word_rects_valid": bool(words_ok),
        "assets_budget_le_5p0mb": total_bytes <= int(5.0 * 1024 * 1024),
        "background_1440x1080": background["size"] == [1440, 1080],
    }
    report = {
        "schema": "tenebrae.iter4a.calibration/1",
        "vision_used": False,
        "body": body,
        "trim_icon": trim_icon,
        "art": art,
        "background": background,
        "knob": knob,
        "toggle_3pos": toggle,
        "underglow": underglow,
        "hardware": hw,
        "removed_unused_sprites": removed_unused,
        "layout_summary": {
            "knobs": len(layout["knobs"]),
            "knob_gaps_px": layout["knob_gaps"],
            "fuzz_mode_angles_deg": layout["fuzz_mode"]["fuzz_mode_angles_deg"],
            "fuzz_mode_word_rects": layout["fuzz_mode_word_rects"],
            "fuzz_mode_dot_centers": layout["fuzz_mode_dot_centers"],
            "boil_v2_registration": art["plates"]["boil_v2"]["registration"],
            "drawer_top_y": layout["advanced_drawer"]["top_y"],
            "labels_bottom_y": layout["top_row_labels"]["bottom_y"],
            "drawer_air_px": layout["advanced_drawer"]["air_below_labels_px"],
            "body_bounds": layout["pedal_body"]["bounds"],
            "knob_visible_diameter_px": [k["visible_diameter"] for k in layout["knobs"]],
            "fuzz_visible_diameter_px": layout["fuzz_mode"]["visible_diameter"],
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
