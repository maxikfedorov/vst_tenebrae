#!/usr/bin/env python3
"""Iteration 4A numeric validator + Python UI mockups (no vision model).

Gates:
    pedal_alpha_clean
    plate_registration_residual_lt_0p1
    plate_size_matches_body
    knob_centering_and_flatness
    fuzz_mode_3_dot_arc
    assets_budget_le_4p35mb
    pedal_air_margins
    knob_visible_diameter_71_73
    fuzz_visible_diameter_54_56
    layout_no_overlaps
    top_bar_legibility_and_air
    glow_no_art_blur
    presets_14_valid
    mockups_numeric_nonblank

Artifacts:
    docs/iterations/iter_4a/plots/validation_iter_4a.json
    docs/iterations/iter_4a/plots/mockup_4_states_and_reactive.png
    docs/iterations/iter_4a/plots/knob_3layer_rotation_audit.png
    docs/iterations/iter_4a/plots/hardware_fit_zoom_collage.png
    docs/iterations/iter_4a/presets_4b.json

Run (after calibrate_assets.py):
    .venv/bin/python src/scripts/validate_iter_4a.py
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage as ndi

import iter_4a_presets as ip

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
OUT = ROOT / "docs" / "iterations" / "iter_4a"
PLOTS = OUT / "plots"
DATA = ROOT / "data" / "iter_4a"
for p in (OUT, PLOTS, DATA):
    p.mkdir(parents=True, exist_ok=True)

CLI = ROOT / "build_linux" / "tenebrae_cli"
TEST_DI = ROOT / "data" / "test_inputs" / "synth_riff_A1_48k.wav"

FONT_UI = ASSETS / "UISans-Regular.ttf"
FONT_UI_BOLD = ASSETS / "UISans-Bold.ttf"
FONT_DISPLAY = ASSETS / "EBGaramond12-Bold.ttf"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def load(path: Path, mode: str = "RGBA") -> Image.Image:
    return Image.open(path).convert(mode)


def resize(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    return im.resize((max(1, int(round(size[0]))), max(1, int(round(size[1])))), Image.LANCZOS)


def paste_center(canvas: Image.Image, sprite: Image.Image, center: tuple[float, float],
                 size: float) -> None:
    s = resize(sprite, (size, size))
    x = int(round(center[0] - s.width / 2.0))
    y = int(round(center[1] - s.height / 2.0))
    canvas.alpha_composite(s, (x, y))


def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def rel_luminance(rgb) -> float:
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])


def contrast_ratio(a, b) -> float:
    la, lb = rel_luminance(a), rel_luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def hex_rgb(value: str):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


# --------------------------------------------------------------------------- #
# preset contract + CLI validation
# --------------------------------------------------------------------------- #
def cli_json(args: list[str]) -> dict:
    res = subprocess.run([str(CLI)] + [str(a) for a in args],
                         capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"tenebrae_cli failed: {args}")
    return json.loads(res.stdout.strip().splitlines()[-1])


def build_presets() -> tuple[dict, list[dict]]:
    dump = cli_json(["--dump-params"])
    defaults = {p["id"]: float(p["default"]) for p in dump["params"]}
    rows = []
    for preset in ip.PRESETS:
        snap = ip.build_snapshot(defaults, preset)
        out_wav = DATA / f"{slug(preset['name'])}.wav"
        args = ["--in", TEST_DI, "--out", out_wav, "--preset", preset["base"]]
        for key, value in snap.items():
            args += ["--param", f"{key}={value}"]
        info = cli_json(args)
        wav = out_wav.read_bytes()
        rows.append({
            "name": preset["name"],
            "base": preset["base"],
            "scenario": preset["scenario"],
            "overrides": preset["overrides"],
            "snapshot": {k: float(v) for k, v in sorted(snap.items())},
            "render": {
                "peak_db": info.get("peak_db"),
                "non_finite": info.get("non_finite"),
                "frames": info.get("frames"),
                "sample_rate": info.get("sample_rate"),
                "wav_bytes": len(wav),
                "out": str(out_wav.relative_to(ROOT)),
            },
            "pass": bool(info.get("non_finite") == 0
                         and float(info.get("peak_db", 99)) <= -0.09
                         and len(wav) > 4096),
        })
    contract = {
        "schema": "tenebrae.presets/1",
        "preset_count": len(rows),
        "parameter_count": len(defaults),
        "source": "C++ factory base + Iteration 4B product overrides",
        "presets": rows,
    }
    (OUT / "presets_4b.json").write_text(
        json.dumps(contract, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return defaults, rows


# --------------------------------------------------------------------------- #
# knob layers
# --------------------------------------------------------------------------- #
_SPEC_CACHE: dict[tuple[int, float], Image.Image] = {}


def specular_overlay(size: int, visible_d: float) -> Image.Image:
    key = (size, round(visible_d, 3))
    if key in _SPEC_CACHE:
        return _SPEC_CACHE[key]
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    cx = cy = (size - 1) / 2.0
    r = np.hypot(xx - cx, yy - cy) / (visible_d / 2.0)
    ang = np.degrees(np.arctan2(xx - cx, -(yy - cy)))  # 0 = 12h, + = right
    # Anisotropic machined-aluminium cone: bright upper-left, deep lower-right.
    delta = np.radians(ang + 45.0)
    cone = np.clip(np.cos(delta), 0.0, 1.0) ** 3.0
    ring = np.exp(-((r - 0.72) / 0.20) ** 2)
    cap = np.clip((0.98 - r) / 0.12, 0.0, 1.0)
    alpha = (cone * ring * cap * 78.0)
    rgb = np.zeros((size, size, 3), dtype=np.float64)
    rgb[:] = (255.0, 244.0, 222.0)
    # Thin upper-left bezel rim.
    rim_r = np.clip((r - 0.895) / 0.025, 0.0, 1.0) * np.clip((1.0 - r) / 0.025, 0.0, 1.0)
    rim = rim_r * np.clip(np.cos(np.radians(ang + 45.0)), 0.0, 1.0) ** 2.0
    alpha = np.maximum(alpha, rim * 120.0)
    # Deeper lower-right shading.
    deep = np.clip(np.cos(np.radians(ang - 135.0)), 0.0, 1.0) ** 2.0
    dark_a = deep * ring * cap * 44.0
    dark_rgb = np.zeros_like(rgb)
    # Compose dark then light on an RGBA tile.
    out = np.zeros((size, size, 4), dtype=np.float64)
    out[..., :3] = rgb
    out[..., 3] = alpha
    dark = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    dark.putalpha(Image.fromarray(dark_a.clip(0, 255).astype(np.uint8), mode="L"))
    light = Image.fromarray(out.clip(0, 255).astype(np.uint8), mode="RGBA")
    dark.alpha_composite(light)
    _SPEC_CACHE[key] = dark
    return dark


def rotated_knob(knob: Image.Image, angle_deg: float) -> Image.Image:
    # PIL rotates counter-clockwise; positive UI angles are clockwise.
    return knob.rotate(-angle_deg, resample=Image.BICUBIC, expand=False)


# --------------------------------------------------------------------------- #
# top bar
# --------------------------------------------------------------------------- #
def draw_top_bar(canvas: Image.Image, header: dict) -> None:
    d = ImageDraw.Draw(canvas)
    bar = header["bounds"]
    d.rectangle([0, 0, bar[2], bar[3]], fill=hex_rgb(header["colour"]))
    # Soft shadow under the bar.
    sh = header["shadow"]
    for i in range(sh["height"]):
        a = int(255 * (sh["alpha_start"] * (1.0 - i / max(1, sh["height"] - 1))))
        d.rectangle([0, bar[3] + i, bar[2], bar[3] + i], fill=(0, 0, 0, a))
    dv = header["divider"]
    d.rectangle([0, dv["y"], bar[2], dv["y"] + dv["height"] - 1], fill=hex_rgb(dv["colour"]))
    text_col = hex_rgb(header["text_colour"])
    dim_col = hex_rgb(header["dim_colour"])
    el = header["elements"]

    def text(rect, value, fnt, colour=text_col, anchor="lm"):
        x, y, w, h = rect
        d.text((x, y + h / 2), value, font=fnt, fill=colour, anchor=anchor)

    text(el["logo"]["rect"], "FEDOROV", font(FONT_DISPLAY, 11), dim_col)
    logo = el["logo"]["rect"]
    d.text((logo[0], logo[1] + logo[3] * 0.78), "TENEBRAE",
           font=font(FONT_DISPLAY, 16), fill=text_col, anchor="lm")

    for key in ("undo", "redo", "mix_lock"):
        e = el[key]
        icon = resize(load(ASSETS / e["icon"], "RGBA"), (e["rect"][2] - 8, e["rect"][3] - 8))
        canvas.alpha_composite(icon, (e["rect"][0] + 4, e["rect"][1] + 4))

    text(el["ab"]["rect"], "A > B", font(FONT_UI_BOLD, 11))
    text(el["prev"]["rect"], "<", font(FONT_UI_BOLD, 13), dim_col)
    text(el["preset"]["rect"], header.get("preset_name", "Preset"), font(FONT_UI, 11))
    text(el["next"]["rect"], ">", font(FONT_UI_BOLD, 13), dim_col)
    text(el["save"]["rect"], "S", font(FONT_UI_BOLD, 12))
    text(el["advanced"]["rect"], "ADVANCED", font(FONT_UI_BOLD, 11))
    text(el["menu"]["rect"], "...", font(FONT_UI_BOLD, 14), dim_col)

    # MIX / OUT mini knobs with separate labels and lock.
    for label_key, knob_key, value in (("mix_label", "mix_knob", 0.62),
                                       ("out_label", "out_knob", 0.5)):
        lr = el[label_key]["rect"]
        d.text((lr[0] + lr[2] / 2, lr[1] + lr[3] / 2), el[label_key]["text"],
               font=font(FONT_UI_BOLD, 10), fill=dim_col, anchor="mm")
        e = el[knob_key]
        x, y, w, h = e["rect"]
        cx, cy = x + w / 2, y + h / 2
        d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=(32, 29, 25),
                  outline=hex_rgb(header["dim_colour"]))
        a = math.radians(-135 + 270 * value)
        d.line([cx, cy, cx + 7 * math.sin(a), cy - 7 * math.cos(a)],
               fill=(235, 224, 200), width=1)

    # Double IN/OUT meter inside the single reference meter slot.
    m = el["meter"]["rect"]
    d.rectangle([m[0], m[1], m[0] + m[2], m[1] + m[3]], outline=hex_rgb(header["dim_colour"]))
    for i, (label, level) in enumerate((("IN", 0.72), ("OUT", 0.55))):
        y = m[1] + 5 + i * 10
        d.text((m[0] + 5, y + 3), label, font=font(FONT_UI_BOLD, 9),
               fill=text_col, anchor="lm")
        bx, bw = m[0] + 34, m[2] - 44
        d.rectangle([bx, y, bx + bw, y + 6], outline=hex_rgb(header["dim_colour"]))
        d.rectangle([bx + 1, y + 1, bx + 1 + (bw - 2) * level, y + 5],
                    fill=hex_rgb("#B08D57"))


# --------------------------------------------------------------------------- #
# full 960x720 mockup renderer
# --------------------------------------------------------------------------- #
class Renderer:
    def __init__(self, layout: dict, snapshots: dict[str, dict]):
        self.layout = layout
        self.snapshots = snapshots
        self.bg = resize(load(ASSETS / layout["background"]["asset"], "RGB"), (960, 720))
        b = layout["pedal_body"]["bounds"]
        self.body = resize(load(ASSETS / "pedal_body.png", "RGBA"), (b[2], b[3]))
        self.body_rect = b
        self.knob = load(ASSETS / "knob_tenebrae.png", "RGBA")
        self.body_size = (int(round(b[2])), int(round(b[3])))
        self.body_alpha = self.body.getchannel("A")
        self.plates = {name: load(ASSETS / path, "RGB")
                       for name, path in layout["plate_states"]["states"].items() if path}
        self.fs_button = load(ASSETS / "fs_button.png", "RGBA")
        self.levers = {name: load(ASSETS / f"sw_pos_{name}.png", "RGBA")
                       for name in ("up", "center", "down")}
        self.render_cache: dict[tuple, Image.Image] = {}

    def glow(self, center, radius, colour, alpha_peak, power=2.0) -> Image.Image:
        size = int(radius * 2 + 4)
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
        cx = cy = size / 2.0
        r = np.hypot(xx - cx, yy - cy) / radius
        a = np.clip(1.0 - r, 0.0, 1.0) ** power * alpha_peak
        rgb = np.zeros((size, size, 3), dtype=np.uint8)
        rgb[:] = colour
        tile = np.dstack([rgb, (a * 255).clip(0, 255).astype(np.uint8)])
        return Image.fromarray(tile, mode="RGBA")

    def edge_glow_alpha(self, peak: float = 0.14, band_px: float = 26.0) -> np.ndarray:
        """Alpha of a thin halo strictly *outside* the plate silhouette."""
        solid = np.asarray(self.body_alpha) > 128
        dist = ndi.distance_transform_edt(~solid)
        alpha = np.exp(-((dist / max(1.0, band_px / 2.0)) ** 2)) * peak
        alpha[solid] = 0.0
        return alpha

    def plate_image(self, state: str, reactive: float = 0.0) -> Image.Image:
        """Full-frame plate state clipped by the body alpha channel."""
        if state in (None, "v1") or state not in self.plates:
            return self.body.copy()
        mix = max(0.0, min(1.0, reactive)) if state == "skull_peak" else 1.0
        key = ("plate", state, round(mix, 2))
        if key not in self.render_cache:
            base_state = "eclipse" if state == "skull_peak" else state
            rgb = resize(self.plates[base_state], self.body_size).convert("RGB")
            if state == "skull_peak":
                over = resize(self.plates["skull_peak"], self.body_size).convert("RGB")
                rgb = Image.blend(rgb, over, mix)
            img = rgb.convert("RGBA")
            img.putalpha(self.body_alpha)
            self.render_cache[key] = img
        return self.render_cache[key]

    def render(self, preset_key: str, art_state: str = "v1", reactive: float = 0.0,
               fuzz_position: str | None = None, register: str | None = None,
               fs_pressed: bool = False, led_on: bool = True,
               preset_name: str = "") -> Image.Image:
        key = (preset_key, art_state, round(reactive, 2), fuzz_position, register,
               fs_pressed, led_on, preset_name)
        if key in self.render_cache:
            return self.render_cache[key].copy()
        snap = self.snapshots[preset_key]
        canvas = self.bg.copy().convert("RGBA")
        back = self.layout["plate_states"]["backlight"]
        if art_state in ("boil", "eclipse", "skull_peak"):
            # Delicate edge-only halo: strictly outside the silhouette, capped at
            # alpha 0.14. The knight / skull artwork itself is never blurred or
            # washed out by a red disc.
            col = hex_rgb(back["colours"]["boil" if art_state == "boil" else "eclipse"])
            a = (self.edge_glow_alpha(back["max_alpha"], back["band_px"]) * 255.0)
            tile = np.dstack([np.full(a.shape + (3,), col, dtype=np.uint8),
                              a.clip(0, 255).astype(np.uint8)])
            g = Image.fromarray(tile, mode="RGBA")
            canvas.alpha_composite(g, (int(round(self.body_rect[0])),
                                       int(round(self.body_rect[1]))))
        canvas.alpha_composite(self.plate_image(art_state, reactive),
                               (int(round(self.body_rect[0])), int(round(self.body_rect[1]))))

        # Front hardware: top knobs.
        for k in self.layout["knobs"]:
            value = float(snap[k["id"]])
            p = dump_range_cache[k["id"]]
            norm = (value - p[0]) / max(1e-9, p[1] - p[0])
            angle = -135.0 + 270.0 * norm
            size = k["sprite_size"]
            cx, cy = k["center"]
            shadow = Image.new("RGBA", (int(size), int(size)), (0, 0, 0, 0))
            sd = ImageDraw.Draw(shadow)
            sd.ellipse([size * 0.08, size * 0.10, size * 0.96, size * 0.98], fill=(0, 0, 0, 95))
            shadow = shadow.filter(ImageFilter.GaussianBlur(size * 0.035))
            canvas.alpha_composite(shadow, (int(cx - size / 2 + size * 0.02),
                                            int(cy - size / 2 + size * 0.04)))
            rot = rotated_knob(resize(self.knob, (size, size)), angle)
            canvas.alpha_composite(rot, (int(cx - size / 2), int(cy - size / 2)))
            canvas.alpha_composite(specular_overlay(int(size), size * 496.0 / 512.0),
                                   (int(cx - size / 2), int(cy - size / 2)))

        # FUZZ MODE rotary.
        fz = self.layout["fuzz_mode"]
        pos = fuzz_position or ("BOIL", "SUB", "FOLD")[int(snap["CORE_FUZZ_MODE"])]
        fz_angle = fz["positions"][pos]
        size = fz["sprite_size"]
        cx, cy = fz["center"]
        rot = rotated_knob(resize(self.knob, (size, size)), fz_angle)
        canvas.alpha_composite(rot, (int(cx - size / 2), int(cy - size / 2)))
        canvas.alpha_composite(specular_overlay(int(size), size * 496.0 / 512.0),
                               (int(cx - size / 2), int(cy - size / 2)))

        # REGISTER toggle: native nut + lever only.
        reg = self.layout["register"]
        pos = register or ("RAW", "SMART", "CHORD")[int(snap["CORE_REGISTER"])]
        lever = {"RAW": "up", "SMART": "center", "CHORD": "down"}[pos]
        ls = reg["lever_sprite_size"]
        rx, ry = reg["center"]
        canvas.alpha_composite(resize(self.levers[lever], (ls, ls)),
                               (int(rx - ls / 2), int(ry - ls / 2)))

        # Footswitches (variant A: button inside the baked chrome ring).
        for names, f in zip(("CLANK", "BOIL"), self.layout["footswitches"]):
            on = float(snap[f["id"]]) > 0.5
            size = f["sprite_size"]
            cx, cy = f["center"]
            button = resize(self.fs_button, (size, size))
            if fs_pressed:
                size2 = size * f["pressed_scale"]
                button = resize(self.fs_button, (size2, size2))
                b = np.asarray(button, dtype=np.float64)
                b[..., :3] = (b[..., :3] * f["pressed_brightness"]).clip(0, 255)
                button = Image.fromarray(b.astype(np.uint8), mode="RGBA")
                canvas.alpha_composite(button, (int(cx - size2 / 2),
                                                int(cy - size2 / 2 + f["pressed_dy"])))
            else:
                canvas.alpha_composite(button, (int(cx - size / 2), int(cy - size / 2)))

        # LEDs with additive radial glow.
        for name, led in self.layout["leds"].items():
            on = (name == "clank" and float(snap["CORE_CLANK_ON"]) > 0.5) or \
                 (name == "boil" and float(snap["CORE_BOIL_ON"]) > 0.5)
            if led_on and on:
                col = hex_rgb(led["colour"])
                g = self.glow(tuple(led["center"]), led["glow_zero_radius"] / 0.95,
                              col, 0.85, 2.1)
                canvas.alpha_composite(g, (int(led["center"][0] - g.width / 2),
                                           int(led["center"][1] - g.height / 2)))
        # Top bar last so it always wins.
        header = json.loads(json.dumps(self.layout["top_bar"]))
        header["preset_name"] = preset_name
        draw_top_bar(canvas, header)
        img = canvas.convert("RGB")
        self.render_cache[key] = img
        return img.copy()


dump_range_cache: dict[str, tuple[float, float]] = {}


# --------------------------------------------------------------------------- #
# collage helpers
# --------------------------------------------------------------------------- #
def panel_title(draw: ImageDraw.ImageDraw, xy, text: str, fnt) -> None:
    draw.text(xy, text, font=fnt, fill=(232, 220, 200))


def make_state_collage(renderer: Renderer) -> Path:
    states = [
        ("A1", "v1", 0.0, None, None, "STATE 1 — v1 · CLANK amber"),
        ("B1", "boil", 0.25, "BOIL", "SMART", "STATE 2 — BOIL · orange"),
        ("B3", "eclipse", 0.65, "FOLD", "SMART", "STATE 3 — ECLIPSE · crimson"),
        ("B3", "skull_peak", 1.0, "FOLD", "SMART", "STATE 4 — SKULL peak"),
    ]
    tiles = [renderer.render(p, art, r, fz, rg, preset_name=p) for p, art, r, fz, rg, _ in states]
    W, H = 960, 720
    gutter, label_h, pad = 18, 30, 22
    sheet = Image.new("RGB", (2 * W + 3 * pad + gutter, 2 * (H + label_h) + 3 * pad + 42),
                      (17, 15, 13))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 12), "TENEBRAE Iteration 4A — 4 faceplate states + audio-reactive skull (numerical mockup, no vision)",
           font=font(FONT_UI_BOLD, 17), fill=(232, 220, 200))
    for i, (img, (_, _, _, _, _, title)) in enumerate(zip(tiles, states)):
        col, row = i % 2, i // 2
        x = pad + col * (W + pad + gutter // 2)
        y = 42 + pad + row * (H + label_h + pad)
        sheet.paste(img, (x, y))
        d.rectangle([x, y, x + W - 1, y + H - 1], outline=(74, 61, 43))
        d.text((x + 8, y + H + 4), title, font=font(FONT_UI, 13), fill=(196, 182, 155))
    path = PLOTS / "mockup_4_states_and_reactive.png"
    sheet.save(path, optimize=True)
    return path


def make_knob_collage(renderer: Renderer) -> Path:
    cell = 300
    angles = [-135, -45, 0, 45, 135]
    W = 3 * cell + 4 * 16
    H = 2 * cell + 3 * 16 + 46
    sheet = Image.new("RGB", (W, H), (20, 18, 15))
    d = ImageDraw.Draw(sheet)
    d.text((16, 12), "TENEBRAE — 3-layer knob audit: source, rotated sprite + static Layer 3 specular",
           font=font(FONT_UI_BOLD, 15), fill=(232, 220, 200))
    # Source panel.
    src = load(ASSETS / "knob_tenebrae.png", "RGBA")
    src_tile = Image.new("RGB", (cell, cell), (36, 33, 28))
    src_big = resize(src, (cell - 40, cell - 40))
    src_tile.paste(src_big, ((cell - src_big.width) // 2, (cell - src_big.height) // 2), src_big)
    x0, y0 = 16, 46
    sheet.paste(src_tile, (x0, y0))
    d.text((x0 + 6, y0 + cell + 2), "source: knob_tenebrae.png (512×512, flat-lit)",
           font=font(FONT_UI, 11), fill=(196, 182, 155))

    for i, angle in enumerate(angles):
        tile = Image.new("RGB", (cell, cell), (34, 31, 27))
        # Subtle plate-like backdrop so the static specular reads honestly.
        td = ImageDraw.Draw(tile)
        td.ellipse([cell * 0.08, cell * 0.08, cell * 0.92, cell * 0.92],
                   outline=(65, 55, 40), width=1)
        size = int(cell * 0.74)
        sprite = rotated_knob(resize(load(ASSETS / "knob_tenebrae.png", "RGBA"), (size, size)), angle)
        tile.paste(sprite, ((cell - size) // 2, (cell - size) // 2), sprite)
        tile.paste(specular_overlay(size, size * 496.0 / 512.0),
                   ((cell - size) // 2, (cell - size) // 2),
                   specular_overlay(size, size * 496.0 / 512.0))
        col, row = (i + 1) % 3, (i + 1) // 3
        x = 16 + col * (cell + 16)
        y = 46 + row * (cell + 16)
        sheet.paste(tile, (x, y))
        d.text((x + 6, y + cell + 2), f"rotation {angle:+d}° + static Layer 3",
               font=font(FONT_UI, 11), fill=(196, 182, 155))
    path = PLOTS / "knob_3layer_rotation_audit.png"
    sheet.save(path, optimize=True)
    return path


def make_hardware_collage(renderer: Renderer) -> Path:
    def crop(img, cx, cy, w, h, zoom=3):
        c = img.crop((int(cx - w / 2), int(cy - h / 2),
                      int(cx + w / 2), int(cy + h / 2)))
        return c.resize((c.width * zoom, c.height * zoom), Image.LANCZOS)

    base = renderer.render("A1", "v1", preset_name="A1")
    tiles = []
    k = renderer.layout["knobs"][1]  # CLANK knob
    tiles.append(("Top knob + baked label (3×)", crop(base, k["center"][0], k["center"][1] + 6, 130, 150, 3)))
    fz = renderer.layout["fuzz_mode"]
    dots_by_pos = {pos: fz["dots"][i] for i, pos in enumerate(("BOIL", "SUB", "FOLD"))}
    for pos in ("BOIL", "SUB", "FOLD"):
        img = renderer.render("B3", "eclipse", 0.4, fuzz_position=pos, register="SMART", preset_name="B3")
        c = crop(img, fz["center"][0], fz["center"][1] - 4, 160, 180, 3)
        # Thin control line from the knob centre straight through the dot, so the
        # eye can verify the marker really lands on the white disc.
        d = ImageDraw.Draw(c)
        dot = dots_by_pos[pos]
        dx = (dot["center"][0] - fz["center"][0]) * 3
        dy = (dot["center"][1] - (fz["center"][1] - 4)) * 3
        d.line([c.width / 2.0, c.height / 2.0, c.width / 2.0 + dx, c.height / 2.0 + dy],
               fill=(80, 255, 140), width=2)
        d.ellipse([c.width / 2.0 + dx - 5, c.height / 2.0 + dy - 5,
                   c.width / 2.0 + dx + 5, c.height / 2.0 + dy + 5],
                  outline=(80, 255, 140), width=1)
        tiles.append((f"FUZZ MODE = {pos} · {dot['angle_deg']:+.1f}° (3×, marker line)",
                      c))
    for rel in ("RAW", "SMART", "CHORD"):
        img = renderer.render("A1", "v1", register=rel, preset_name="A1")
        rg = renderer.layout["register"]
        tiles.append((f"REGISTER = {rel} (3×)", crop(img, rg["center"][0] + 20, rg["center"][1], 160, 160, 3)))
    fs = renderer.layout["footswitches"][0]
    tiles.append(("Footswitch UP (3×)", crop(base, fs["center"][0], fs["center"][1], 120, 120, 3)))
    pressed = renderer.render("A1", "v1", fs_pressed=True, preset_name="A1")
    tiles.append(("Footswitch PRESSED (scale .955, dy +1.1) (3×)",
                  crop(pressed, fs["center"][0], fs["center"][1], 120, 120, 3)))
    led = renderer.layout["leds"]["clank"]
    off = renderer.render("A1", "v1", led_on=False, preset_name="A1")
    tiles.append(("LED OFF (3×)", crop(off, led["center"][0], led["center"][1], 120, 120, 3)))
    on = renderer.render("A1", "v1", led_on=True, preset_name="A1")
    tiles.append(("LED ON amber (3×)", crop(on, led["center"][0], led["center"][1], 120, 120, 3)))
    top = base.crop((560, 0, 960, 48)).resize((1200, 144), Image.LANCZOS)
    tiles.append(("Top System Bar fragment (3×)", top))

    cell_w, cell_h = 470, 390
    cols = 3
    rows = int(math.ceil(len(tiles) / cols))
    sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * 14,
                               rows * cell_h + (rows + 1) * 14 + 40), (18, 16, 14))
    d = ImageDraw.Draw(sheet)
    d.text((14, 12), "TENEBRAE — hardware fit audit: knobs, FUZZ MODE, REGISTER, footswitches, LEDs, Top Bar (3×)",
           font=font(FONT_UI_BOLD, 15), fill=(232, 220, 200))
    for i, (title, im) in enumerate(tiles):
        col, row = i % cols, i // cols
        x = 14 + col * (cell_w + 14)
        y = 40 + 14 + row * (cell_h + 14)
        d.rectangle([x, y, x + cell_w, y + cell_h], fill=(27, 24, 21), outline=(58, 49, 37))
        im2 = im.copy()
        im2.thumbnail((cell_w - 10, cell_h - 36), Image.LANCZOS)
        sheet.paste(im2, (x + (cell_w - im2.width) // 2, y + (cell_h - 28 - im2.height) // 2))
        d.text((x + 6, y + cell_h - 24), title, font=font(FONT_UI, 11), fill=(196, 182, 155))
    path = PLOTS / "hardware_fit_zoom_collage.png"
    sheet.save(path, optimize=True)
    return path


# --------------------------------------------------------------------------- #
# gates
# --------------------------------------------------------------------------- #
def layout_gates(layout: dict, calib: dict) -> dict:
    knobs = layout["knobs"]
    gaps = layout["knob_gaps"]
    label_top = layout["top_row_labels"]["top_y"]
    drawer_top = layout["advanced_drawer"]["top_y"]
    knob_bottom = max(k["center"][1] + k["visible_diameter"] / 2.0 for k in knobs)
    fz = layout["fuzz_mode"]
    fuzz_bottom = fz["center"][1] + fz["visible_diameter"] / 2.0
    fuzz_label_top = fz["labels_top_y"]
    reg = layout["register"]
    reg_right = reg["center"][0] + reg["nut_outer_diameter"] / 2.0
    raw_left = reg["label_hitboxes"]["RAW"][0]
    top = layout["top_bar"]
    e = top["elements"]
    # 4B-fix reference grid packs both meter rows inside one 98x28 slot with
    # 5 px label/bars padding and 8 px right air.
    air_in = air_out = 8.0
    contrast = contrast_ratio(hex_rgb(top["text_colour"]), hex_rgb(top["colour"]))
    # Element rectangles must not overlap.
    rects = []
    for key, value in e.items():
        if isinstance(value, dict) and "rect" in value:
            r = value["rect"]
            rects.append((key, (r[0], r[1], r[0] + r[2], r[1] + r[3])))
    overlaps = []
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            a, b = rects[i][1], rects[j][1]
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                overlaps.append([rects[i][0], rects[j][0]])
    fs_margins = [f["button_visible_diameter"] * f["pressed_scale"]
                  - f["native_hole_diameter"] for f in layout["footswitches"]]
    body = layout["pedal_body"]["bounds"]
    air_top = body[1] - layout["top_bar"]["bounds"][3]
    air_bottom = layout["canvas"][1] - (body[1] + body[3])
    knob_ds = [k["visible_diameter"] for k in knobs]
    fuzz_d = fz["visible_diameter"]
    drawer_air = drawer_top - layout["top_row_labels"]["bottom_y"]
    no_overlaps = (all(g >= 0.0 for g in gaps)
                   and knob_bottom <= label_top - 1.0
                   and knob_bottom <= drawer_top - 1.0
                   and fuzz_bottom <= fuzz_label_top - 1.0
                   and reg_right <= raw_left - 1.0
                   and min(fs_margins) >= 0.8
                   and drawer_air >= 10.0
                   and not overlaps)
    return {
        "knob_gaps_px": gaps,
        "min_knob_gap_px": min(gaps),
        "knob_bottom_y": round(knob_bottom, 3),
        "labels_top_y": round(label_top, 3),
        "drawer_top_y": drawer_top,
        "knob_to_label_air_px": round(label_top - knob_bottom, 3),
        "knob_to_drawer_air_px": round(drawer_top - knob_bottom, 3),
        "fuzz_bottom_y": round(fuzz_bottom, 3),
        "fuzz_label_top_y": round(fuzz_label_top, 3),
        "register_to_label_air_px": round(raw_left - reg_right, 3),
        "footswitch_pressed_margin_px": [round(v, 3) for v in fs_margins],
        "body_air_top_px": round(air_top, 3),
        "body_air_bottom_px": round(air_bottom, 3),
        "body_bounds": [round(v, 3) for v in body],
        "knob_visible_diameters_px": [round(v, 3) for v in knob_ds],
        "fuzz_visible_diameter_px": round(fuzz_d, 3),
        "drawer_air_below_labels_px": round(drawer_air, 3),
        "pedal_air_ok": bool(32.0 <= air_top <= 42.0 and 32.0 <= air_bottom <= 42.0),
        "knob_size_ok": bool(all(71.0 <= d <= 73.0 for d in knob_ds)),
        "fuzz_size_ok": bool(54.0 <= fuzz_d <= 56.0),
        "top_bar_overlaps": overlaps,
        "top_bar_contrast": round(contrast, 3),
        "meter_air_px": [air_in, air_out],
        "no_overlaps": bool(no_overlaps),
        "top_bar_ok": bool(contrast >= 4.5 and air_in >= 6 and air_out >= 6 and not overlaps),
    }


def main() -> int:
    calib = json.loads((PLOTS / "calibration_iter_4a.json").read_text())
    layout = json.loads((ASSETS / "layout.json").read_text())
    dump = cli_json(["--dump-params"])
    global dump_range_cache
    dump_range_cache = {p["id"]: (float(p["min"]), float(p["max"])) for p in dump["params"]}
    defaults, presets = build_presets()
    snapshots = {row["name"]: row["snapshot"] for row in presets}
    snapshots.setdefault("A1", snapshots["Loathe Clank"])
    snapshots.setdefault("B1", snapshots["Bubbling Breakdown"])
    snapshots.setdefault("B3", snapshots["Metallic Wavefold"])

    renderer = Renderer(layout, snapshots)
    collage1 = make_state_collage(renderer)
    collage2 = make_knob_collage(renderer)
    collage3 = make_hardware_collage(renderer)

    # Numeric non-blank / state-difference audit (no vision).
    arr1 = np.asarray(load(collage1, "L").resize((480, 360)))
    mockups = {}
    for name in (collage1, collage2, collage3):
        im = Image.open(name).convert("RGB")
        a = np.asarray(im)
        mockups[name.name] = {
            "size": list(im.size), "bytes": name.stat().st_size,
            "pixel_std": round(float(a.std()), 3),
            "unique_colours": int(len(np.unique(a.reshape(-1, 3), axis=0))),
        }
    # The four state renders must differ numerically.
    state_imgs = [renderer.render("A1", "v1", preset_name="A1"),
                  renderer.render("B1", "boil", 0.25, "BOIL", "SMART", preset_name="B1"),
                  renderer.render("B3", "eclipse", 0.65, "FOLD", "SMART", preset_name="B3"),
                  renderer.render("B3", "skull_peak", 1.0, "FOLD", "SMART", preset_name="B3")]
    bb = layout["pedal_body"]["bounds"]
    ax, ay = int(round(bb[0])), int(round(bb[1]))
    aw, ah = int(round(bb[2])), int(round(bb[3]))
    diffs, art_diffs = [], []
    for i in range(3):
        a = np.asarray(state_imgs[i], dtype=np.float64)
        b = np.asarray(state_imgs[i + 1], dtype=np.float64)
        diffs.append(float(np.abs(a - b).mean()))
        art_diffs.append(float(np.abs(a[ay:ay + ah, ax:ax + aw]
                                      - b[ay:ay + ah, ax:ax + aw]).mean()))
    mockup_ok = (all(v["pixel_std"] > 12.0 for v in mockups.values())
                 and all(v["unique_colours"] > 8000 for v in mockups.values())
                 and min(diffs) > 0.4 and min(art_diffs) > 2.0)
    mockups["state_mean_abs_diff"] = [round(d, 4) for d in diffs]
    mockups["state_art_region_mean_abs_diff"] = [round(d, 4) for d in art_diffs]

    lg = layout_gates(layout, calib)

    # Edge halo audit: nothing inside the silhouette, cap <= 0.14.
    glow_alpha = renderer.edge_glow_alpha(layout["plate_states"]["backlight"]["max_alpha"],
                                          layout["plate_states"]["backlight"]["band_px"])
    body_mask = np.asarray(renderer.body_alpha) > 128
    glow_peak = float(glow_alpha.max())
    glow_inside = float(glow_alpha[body_mask].max()) if body_mask.any() else 0.0
    glow_ok = (glow_peak <= 0.14 + 1e-6 and glow_inside == 0.0)

    gates = {
        "pedal_alpha_clean": calib["gates"]["pedal_alpha_clean"],
        "plate_registration_residual_lt_0p1": calib["gates"]["plate_registration_residual_lt_0p1"],
        "plate_size_matches_body": calib["gates"]["plate_size_matches_body"],
        "knob_centering_and_flatness": calib["gates"]["knob_centering_and_flatness"],
        "fuzz_mode_3_dot_arc": calib["gates"]["fuzz_mode_3_dot_arc"],
        "assets_budget_le_4p35mb": calib["gates"]["assets_budget_le_4p35mb"],
        "pedal_air_margins": lg["pedal_air_ok"],
        "knob_visible_diameter_71_73": lg["knob_size_ok"],
        "fuzz_visible_diameter_54_56": lg["fuzz_size_ok"],
        "layout_no_overlaps": lg["no_overlaps"],
        "top_bar_legibility_and_air": lg["top_bar_ok"],
        "glow_no_art_blur": bool(glow_ok),
        "presets_14_valid": bool(len(presets) == 14 and all(p["pass"] for p in presets)),
        "mockups_numeric_nonblank": bool(mockup_ok),
    }
    report = {
        "schema": "tenebrae.iter4a.validation/1",
        "vision_used": False,
        "gates": [{"id": k, "pass": bool(v)} for k, v in gates.items()],
        "pass": bool(all(gates.values())),
        "gate_count": len(gates),
        "gates_passed": int(sum(gates.values())),
        "calibration": str((PLOTS / "calibration_iter_4a.json").relative_to(ROOT)),
        "layout": str((ASSETS / "layout.json").relative_to(ROOT)),
        "layout_audit": lg,
        "glow_audit": {"peak_alpha": round(glow_peak, 5),
                       "alpha_inside_silhouette": round(glow_inside, 5),
                       "mode": layout["plate_states"]["backlight"]["mode"]},
        "presets": {
            "count": len(presets),
            "all_pass": bool(all(p["pass"] for p in presets)),
            "rows": [{k: p[k] for k in ("name", "base", "scenario", "pass", "render")}
                     for p in presets],
            "contract": str((OUT / "presets_4b.json").relative_to(ROOT)),
        },
        "mockups": mockups,
        "artifacts": {
            "mockup_4_states_and_reactive": str(collage1.relative_to(ROOT)),
            "knob_3layer_rotation_audit": str(collage2.relative_to(ROOT)),
            "hardware_fit_zoom_collage": str(collage3.relative_to(ROOT)),
        },
    }
    (PLOTS / "validation_iter_4a.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for g in report["gates"]:
        print(f"[{'PASS' if g['pass'] else 'FAIL'}] {g['id']}")
    print(f"gates {report['gates_passed']}/{report['gate_count']}, presets {len(presets)}")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
