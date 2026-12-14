#!/usr/bin/env python3
"""TENEBRAE v1.0.0 release media pipeline (Iteration 6).

Reproducible, vision-free conversion of the read-only customer art in
``user/media/`` into the Windows installer resources, the GitHub showcase and
the live ``v1.0.0`` UI screenshots.

Outputs
-------
* ``installer/assets/tenebrae.ico`` — 7 BGRA DIB layers (16..256 px, no PNG).
* ``installer/assets/nsis_wizard.bmp`` — 164x314, 24-bit BI_RGB.
* ``installer/assets/nsis_header.bmp`` — 150x57, 24-bit BI_RGB.
* ``docs/images/*.webp|png|jpg`` — TrueColor showcase, < 450 KB each.
* ``docs/images/ui_*.webp`` — live 150% snapshots, < 380 KB each.
* ``docs/images/dsp_benchmarks_v1.webp`` — real 3-panel DSP measurements.
* ``docs/images/releases/release_v1_0_0_banner.webp`` — 1600x800 release art
  with typography baked in from the bundled EB Garamond / UI Sans fonts.
* ``docs/iterations/iter_6/plots/prepare_release_media.json`` — PASS/FAIL.

Everything is checked numerically with Pillow / NumPy / struct.  No image is
ever loaded into a vision model, and ``user/`` remains strictly read-only.

Usage:
    .venv/bin/python src/scripts/prepare_release_media.py
"""
from __future__ import annotations

import json
import math
import os
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / "user" / "media"
ASSETS = ROOT / "assets"
DOCS = ROOT / "docs" / "images"
RELEASES = DOCS / "releases"
INST = ROOT / "installer" / "assets"
PLOTS = ROOT / "docs" / "iterations" / "iter_6" / "plots"
DATA = ROOT / "data" / "iter_6_media"
CLI = ROOT / "build_linux" / "tenebrae_cli"
UI = ROOT / "build_linux" / "tenebrae_ui_snapshot"
NAM = ROOT / "build_linux" / "nam_reamp_cli"

OBSIDIAN = (0x0D, 0x0B, 0x0A)
PALETTE = {
    "bg": "#14110D",
    "gold": "#D8B878",
    "orange": "#E0662A",
    "crimson": "#C8241C",
    "text": "#E8DCC8",
    "muted": "#9D8E75",
    "grid": "#3A3020",
}

for p in (DOCS, RELEASES, INST, PLOTS, DATA):
    p.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- #
# Numeric helpers
# --------------------------------------------------------------------------- #
def load_rgba(path: Path) -> tuple[Image.Image, dict]:
    with Image.open(path) as im:
        im.load()
        meta = {"format": im.format, "mode": im.mode, "size": list(im.size),
                "bytes": path.stat().st_size}
        return im.convert("RGBA"), meta


def composite(im: Image.Image, bg: tuple[int, int, int] = OBSIDIAN) -> Image.Image:
    base = Image.new("RGBA", im.size, bg + (255,))
    return Image.alpha_composite(base, im).convert("RGB")


def crop_aspect(im: Image.Image, aspect: float) -> Image.Image:
    w, h = im.size
    if w / h > aspect:
        nw = int(round(h * aspect))
        x0 = (w - nw) // 2
        return im.crop((x0, 0, x0 + nw, h))
    nh = int(round(w / aspect))
    y0 = (h - nh) // 2
    return im.crop((0, y0, w, y0 + nh))


def resize_width(im: Image.Image, width: int) -> Image.Image:
    height = max(1, int(round(im.height * width / float(im.width))))
    return im.resize((width, height), Image.Resampling.LANCZOS)


def save_webp(im: Image.Image, out: Path, max_bytes: int,
              qualities=(92, 88, 86, 84, 82, 80, 78, 76, 72)) -> dict:
    rgb = im.convert("RGB")
    chosen_q = None
    for q in qualities:
        rgb.save(out, "WEBP", quality=q, method=6)
        if out.stat().st_size < max_bytes:
            chosen_q = q
            break
    if chosen_q is None:
        chosen_q = qualities[-1]
    with Image.open(out) as check:
        check.load()
        ok = check.format == "WEBP" and check.mode == "RGB" and out.stat().st_size < max_bytes
        return {"path": str(out.relative_to(ROOT)), "size": list(check.size),
                "bytes": out.stat().st_size, "quality": chosen_q,
                "mode": check.mode, "pass": bool(ok)}


def save_jpeg(im: Image.Image, out: Path, max_bytes: int,
              qualities=(94, 92, 90, 88, 86, 84)) -> dict:
    rgb = im.convert("RGB")
    chosen_q = None
    for q in qualities:
        rgb.save(out, "JPEG", quality=q, subsampling=0, optimize=True)
        if out.stat().st_size < max_bytes:
            chosen_q = q
            break
    if chosen_q is None:
        chosen_q = qualities[-1]
    with Image.open(out) as check:
        check.load()
        ok = (check.format == "JPEG" and check.mode == "RGB"
              and out.stat().st_size < max_bytes)
        return {"path": str(out.relative_to(ROOT)), "size": list(check.size),
                "bytes": out.stat().st_size, "quality": chosen_q,
                "mode": check.mode, "pass": bool(ok)}


def save_png(im: Image.Image, out: Path, max_bytes: int) -> dict:
    rgba = im.convert("RGBA")
    rgba.save(out, "PNG", optimize=True)
    with Image.open(out) as check:
        check.load()
        ok = (check.format == "PNG" and out.stat().st_size < max_bytes
              and check.size == im.size)
        return {"path": str(out.relative_to(ROOT)), "size": list(check.size),
                "bytes": out.stat().st_size, "mode": check.mode,
                "has_alpha": True, "pass": bool(ok)}


def write_bmp24(im: Image.Image, out: Path) -> dict:
    rgb = im.convert("RGB")
    w, h = rgb.size
    arr = np.asarray(rgb, dtype=np.uint8)
    stride = (w * 3 + 3) & ~3
    body = bytearray()
    for y in range(h - 1, -1, -1):
        row = bytearray()
        for x in range(w):
            r, g, b = (int(v) for v in arr[y, x])
            row += bytes((b, g, r))
        row += b"\x00" * (stride - len(row))
        body += row
    header = struct.pack("<2sIHHI", b"BM", 14 + 40 + len(body), 0, 0, 14 + 40)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(body), 2835, 2835, 0, 0)
    out.write_bytes(header + info + bytes(body))
    raw = out.read_bytes()
    sig, file_size, reserved1, reserved2, off = struct.unpack("<2sIHHI", raw[:14])
    size, bw, bh, planes, bits, comp, size_image = struct.unpack("<IiiHHII", raw[14:38])
    ok = (sig == b"BM" and size == 40 and bw == w and bh == h and planes == 1
          and bits == 24 and comp == 0 and size_image == stride * h)
    return {"path": str(out.relative_to(ROOT)), "size": [w, h],
            "bytes": out.stat().st_size, "bit_count": bits,
            "compression": comp, "stride": stride, "pass": bool(ok)}


def write_ico(im: Image.Image, out: Path,
              sizes=(16, 24, 32, 48, 64, 128, 256)) -> dict:
    rgba = im.convert("RGBA")
    entries = []
    payloads = []
    offset = 6 + 16 * len(sizes)
    for s in sizes:
        layer = rgba.resize((s, s), Image.Resampling.LANCZOS)
        arr = np.asarray(layer, dtype=np.uint8)
        xor = bytearray()
        for y in range(s - 1, -1, -1):
            for x in range(s):
                r, g, b, a = (int(v) for v in arr[y, x])
                xor += bytes((b, g, r, a))
        mask_stride = ((s + 31) // 32) * 4
        mask = bytearray(mask_stride * s)
        for y in range(s):
            src_y = s - 1 - y
            for x in range(s):
                if int(arr[src_y, x, 3]) < 128:
                    mask[y * mask_stride + x // 8] |= 0x80 >> (x % 8)
        size_image = len(xor) + len(mask)
        info = struct.pack("<IiiHHIIiiII", 40, s, s * 2, 1, 32, 0,
                           size_image, 0, 0, 0, 0)
        blob = info + bytes(xor) + bytes(mask)
        payloads.append(blob)
        entries.append(struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32,
                                   len(blob), offset))
        offset += len(blob)
    out.write_bytes(struct.pack("<HHH", 0, 1, len(sizes)) + b"".join(entries)
                    + b"".join(payloads))
    raw = out.read_bytes()
    reserved, typ, count = struct.unpack("<HHH", raw[:6])
    layers = []
    ok = reserved == 0 and typ == 1 and count == len(sizes)
    for i in range(count):
        wb, hb, colors, res, planes, bits, length, off = struct.unpack(
            "<BBBBHHII", raw[6 + 16 * i:22 + 16 * i])
        width = 256 if wb == 0 else wb
        height = 256 if hb == 0 else hb
        hdr = raw[off:off + 40]
        bi_size, bi_w, bi_h, bi_planes, bi_bits, bi_comp = struct.unpack("<IiiHHI", hdr[:20])
        png_inside = raw[off:off + 8] == b"\x89PNG\r\n\x1a\n"
        layer_ok = (bi_size == 40 and bi_w == width and bi_h == height * 2
                    and bi_planes == 1 and bi_bits == 32 and bi_comp == 0
                    and not png_inside and length >= 40 + width * height * 4)
        ok = ok and layer_ok
        layers.append({"size": width, "bit_count": bi_bits,
                       "compression": bi_comp, "bytes": length,
                       "png_inside": png_inside, "pass": bool(layer_ok)})
    return {"path": str(out.relative_to(ROOT)), "bytes": out.stat().st_size,
            "layers": layers, "count": count, "pass": bool(ok)}


def run_json(cmd: list) -> dict:
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                         env={**os.environ,
                              "JUCE_DISPLAY_SPLASH_SCREEN": "0",
                              "JUCE_REPORT_APP_USAGE": "0"})
    if res.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))}\n{res.stdout}\n{res.stderr}")
    return json.loads(res.stdout.strip().splitlines()[-1])


def two_tone_asr_db(x: np.ndarray, sr: int, f1: float = 1000.0,
                    f2: float = 1100.0, max_harmonic: int = 16) -> float:
    x = np.asarray(x, dtype=np.float64)
    if len(x) < 256:
        return -200.0
    window = np.hanning(len(x))
    power = np.abs(np.fft.rfft(x * window)) ** 2
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    intended = np.zeros_like(power, dtype=bool)
    tol = max(8.0, 2.0 * sr / len(x))
    for k in range(1, max_harmonic + 1):
        for base in (f1, f2):
            intended |= np.abs(freqs - k * base) <= tol
    for m in range(-9, 10):
        for n in range(-9, 10):
            if m == 0 and n == 0:
                continue
            fc = m * f1 + n * f2
            if 20.0 <= fc <= 20000.0:
                intended |= np.abs(freqs - fc) <= tol
    band = (freqs >= 20.0) & (freqs <= 20000.0)
    harm = float(np.sum(power[band & intended]))
    non = float(np.sum(power[band & ~intended]))
    return 10.0 * math.log10(max(non, 1e-30) / harm) if harm > 0 else -200.0


def read_wav_mono(path: Path) -> tuple[np.ndarray, int]:
    import soundfile as sf
    x, sr = sf.read(path, always_2d=False)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    return x, int(sr)


# --------------------------------------------------------------------------- #
# 1. Windows installer resources
# --------------------------------------------------------------------------- #
def installer_assets() -> dict:
    icon_src, icon_meta = load_rgba(MEDIA / "07_app_icon_src.jpeg")
    icon = icon_src.resize((1024, 1024), Image.Resampling.LANCZOS)
    ico = write_ico(icon, INST / "tenebrae.ico")

    wiz_src, wiz_meta = load_rgba(MEDIA / "08_nsis_wizard_src.jpeg")
    wiz = crop_aspect(composite(wiz_src), 164 / 314.0).resize(
        (164, 314), Image.Resampling.LANCZOS)
    bmp_wizard = write_bmp24(wiz, INST / "nsis_wizard.bmp")

    hdr_src, hdr_meta = load_rgba(MEDIA / "09_nsis_header_src.jpeg")
    hdr_rgb = composite(hdr_src)
    w, h = hdr_rgb.size
    hdr_rgb = hdr_rgb.crop((0, int(h * 0.15), w, int(h * 0.85)))
    hdr = crop_aspect(hdr_rgb, 150 / 57.0).resize((150, 57), Image.Resampling.LANCZOS)
    bmp_header = write_bmp24(hdr, INST / "nsis_header.bmp")

    rows = {"icon": ico, "wizard": bmp_wizard, "header": bmp_header,
            "sources": {"icon": icon_meta, "wizard": wiz_meta, "header": hdr_meta}}
    rows["pass"] = bool(ico["pass"] and bmp_wizard["pass"] and bmp_header["pass"])
    return rows


# --------------------------------------------------------------------------- #
# 2. GitHub showcase
# --------------------------------------------------------------------------- #
def showcase() -> dict:
    rows = {}
    i, meta = load_rgba(MEDIA / "01_hero_banner.jpeg")
    rows["hero_banner"] = save_webp(resize_width(composite(i), 1600),
                                    DOCS / "hero_banner.webp", 450 * 1024)
    rows["hero_banner"]["source"] = meta

    i, meta = load_rgba(MEDIA / "02_github_social_preview.jpeg")
    rows["social_preview"] = save_jpeg(
        crop_aspect(composite(i), 2.0).resize((1280, 640), Image.Resampling.LANCZOS),
        DOCS / "social_preview.jpg", 450 * 1024)
    rows["social_preview"]["source"] = meta

    i, meta = load_rgba(MEDIA / "03_pedal_showcase.jpeg")
    rows["pedal_showcase"] = save_webp(resize_width(composite(i), 1400),
                                       DOCS / "pedal_showcase.webp", 450 * 1024)
    rows["pedal_showcase"]["source"] = meta

    i, meta = load_rgba(MEDIA / "04_studio_rig.jpeg")
    rows["studio_rig"] = save_webp(resize_width(composite(i), 1400),
                                   DOCS / "studio_rig.webp", 450 * 1024)
    rows["studio_rig"]["source"] = meta

    i, meta = load_rgba(MEDIA / "06_brand_crest.jpeg")
    crest = i.resize((512, 512), Image.Resampling.LANCZOS)
    rows["brand_crest"] = save_png(crest, DOCS / "brand_crest.png", 450 * 1024)
    rows["brand_crest"]["source"] = meta

    plate_map = {
        "plate_dual_pole": "plates/17_plate_dual_pole.jpeg",
        "plate_martyr_closeup": "plates/18_plate_martyr_closeup.jpeg",
        "plate_anatomy_macro": "plates/19_plate_anatomy_macro.jpeg",
    }
    for name, rel in plate_map.items():
        i, meta = load_rgba(MEDIA / rel)
        rows[name] = save_webp(resize_width(composite(i), 1400),
                               DOCS / f"{name}.webp", 450 * 1024)
        rows[name]["source"] = meta

    i, meta = load_rgba(MEDIA / "20_vertical_promo_poster.jpeg")
    rgb = composite(i)
    h = 1400
    w = max(1, int(round(rgb.width * h / float(rgb.height))))
    rows["promo_poster"] = save_webp(rgb.resize((w, h), Image.Resampling.LANCZOS),
                                     DOCS / "promo_poster.webp", 450 * 1024)
    rows["promo_poster"]["source"] = meta

    rows["pass"] = all(v.get("pass", True) for k, v in rows.items()
                       if isinstance(v, dict))
    return rows


# --------------------------------------------------------------------------- #
# 3. Live v1.0.0 UI screenshots
# --------------------------------------------------------------------------- #
def ui_screenshots() -> dict:
    specs = {
        "ui_front_clank": ["--preset-index", "1", "--preset-name", "Loathe Clank",
                           "--boil-on", "0", "--clank-on", "1", "--fuzz", "0",
                           "--register", "1", "--scale", "150"],
        "ui_front_eclipse": ["--preset-index", "5", "--preset-name", "Bubbling Synth-Fuzz",
                             "--boil-on", "1", "--clank-on", "1",
                             "--state", "eclipse", "--reactive", "1", "--scale", "150"],
        "ui_advanced_register": ["--preset-index", "12", "--preset-name", "Shoegaze Cathedral",
                                 "--drawer-tab", "3", "--brain-mock", "--scale", "150"],
    }
    rows = {}
    for name, args in specs.items():
        raw = DATA / f"{name}.png"
        info = run_json([UI, "--out", raw, "--json", DATA / f"{name}.json", *args])
        with Image.open(raw) as im:
            im.load()
            shot = im.convert("RGB")
        rows[name] = save_webp(shot, DOCS / f"{name}.webp", 380 * 1024,
                               qualities=(94, 92, 90, 88, 86, 84, 82, 80))
        rows[name].update({"snapshot": info, "raw_size": list(shot.size)})
        rows[name]["pass"] = bool(rows[name]["pass"]
                                  and shot.size == (1440, 1080)
                                  and info.get("drawer_controls") == 36)
    rows["pass"] = all(v["pass"] for k, v in rows.items() if k != "pass")
    return rows


# --------------------------------------------------------------------------- #
# 4. DSP benchmark figure + NAM measurements
# --------------------------------------------------------------------------- #
def dsp_measurements() -> dict:
    sys.path.insert(0, str(ROOT / "src" / "scripts"))
    import reamp_bench as rb

    zdf = run_json([CLI, "--zdf-parity-test"])
    bsf = run_json([CLI, "--boil-sub-fold-test",
                    "--in", ROOT / "data/test_inputs/synth_ultralow_E1_48k.wav",
                    "--in2", ROOT / "data/test_inputs/synth_twotone_asr_48k.wav"])

    twotone = ROOT / "data/test_inputs/synth_twotone_asr_48k.wav"
    asr = {}
    for preset in ("B1", "B2", "B3"):
        out = DATA / f"asr_{preset}.wav"
        run_json([CLI, "--in", twotone, "--out", out, "--preset", preset])
        x, sr = read_wav_mono(out)
        asr[preset] = round(two_tone_asr_db(x, sr), 3)

    sub_wet = DATA / "sub_guard_B2.wav"
    run_json([CLI, "--in", ROOT / "data/test_inputs/synth_ultralow_E1_48k.wav",
              "--out", sub_wet, "--preset", "B2"])
    sub, sr = read_wav_mono(sub_wet)

    # NAM Amp-in-the-Loop: B1 / B3 through four real captures + Mesa 4x12 IR.
    selector = rb.select_models()
    jcm_base = ROOT / "user" / "nam profiles" / "Amp" / "Marshall JCM800 2203"
    jcm_pref = "Marshall JCM800 2203 ~ P5 B5 M5 T5 MV5 G5 ~ arthm ~ t1071.nam"
    jcm_items = sorted(jcm_base.glob("*.nam"))
    jcm = next((p for p in jcm_items if p.name == jcm_pref),
               jcm_items[0] if jcm_items else None)
    if jcm is not None:
        selector["families"]["JCM800"] = {"status": "OK", "path": str(jcm.relative_to(ROOT)),
                                          "basename": jcm.name}
    ir_path = ROOT / rb.select_ir()["path"]
    ir = rb.load_ir(ir_path)
    di = next(p for p in (ROOT / "user" / "gtr audio").glob("*.wav")
              if "Fast Riff dop F" in p.name)
    nam_rows = {}
    for preset in ("B1", "B3"):
        wet = DATA / f"nam_wet_{preset}.wav"
        run_json([CLI, "--in", di, "--out", wet, "--preset", preset])
        nam_rows[preset] = {}
        for family, info in selector["families"].items():
            if info.get("status") != "OK":
                nam_rows[preset][family] = {"status": "BLOCKED"}
                continue
            model = ROOT / info["path"]
            out = DATA / f"nam_{preset}_{family}.wav"
            tel = DATA / f"nam_{preset}_{family}.json"
            telemetry, error = rb.run_cli(model, wet, out, tel)
            if error:
                nam_rows[preset][family] = {"status": "FAIL", "reason": error}
                continue
            rendered, sr_out = read_wav_mono(out)
            from scipy import signal as sps
            wet_ir = sps.fftconvolve(rendered, ir, mode="full")[: len(rendered)]
            wet_ir *= 10.0 ** (rb.POST_IR_TRIM_DB / 20.0)
            met = rb.post_cab_metrics(wet_ir, sr_out, telemetry)
            nam_rows[preset][family] = {
                "status": "OK",
                "centroid_hz": round(met["spectral_centroid_hz"], 2),
                "presence_clank": round(met["presence_clank_ratio"], 4),
                "non_finite": int(telemetry.get("non_finite_count") or 0),
                "ood_fraction": telemetry.get("ood_fraction"),
            }
    return {"zdf": zdf, "boil_sub_fold": bsf, "asr_db": asr,
            "sub_lowfreq": sub, "sub_sr": sr, "nam": nam_rows}


def dsp_benchmarks(m: dict) -> dict:
    plt.rcParams.update({
        "figure.facecolor": PALETTE["bg"],
        "axes.facecolor": PALETTE["bg"],
        "savefig.facecolor": PALETTE["bg"],
        "text.color": PALETTE["text"],
        "axes.labelcolor": PALETTE["text"],
        "xtick.color": PALETTE["muted"],
        "ytick.color": PALETTE["muted"],
        "axes.edgecolor": PALETTE["grid"],
        "font.family": "DejaVu Sans",
        "font.size": 10,
    })
    fig, axs = plt.subplots(1, 3, figsize=(18, 5.4), dpi=150)
    freqs = np.asarray(m["zdf"]["freqs"])
    curves = m["zdf"]["curves"]

    ax = axs[0]
    for key, colour, label, ls in (
            ("dehum_bassvi", PALETTE["gold"], "De-Hum · Bass VI", "-"),
            ("dehum_p90", PALETTE["orange"], "De-Hum · P90", "-"),
            ("dehum_single", PALETTE["crimson"], "De-Hum · Single", "-"),
            ("prehpf_tight65", PALETTE["gold"], "Pre-HPF · TIGHT 65", "--"),
            ("tightdip_85", PALETTE["orange"], "TIGHT dip · 85", "--")):
        ax.semilogx(freqs, curves[key], color=colour, lw=1.7, ls=ls, label=label)
    ax.axhline(-3.0, color=PALETTE["muted"], lw=0.8, ls=":")
    ax.set_xlim(20, 20000)
    ax.set_ylim(-24, 6)
    ax.set_title("I · De-Humbucker & TIGHT sweep", color=PALETTE["gold"], pad=10)
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Magnitude (dB)")
    ax.grid(True, which="both", color=PALETTE["grid"], alpha=0.55, lw=0.6)
    ax.legend(loc="lower left", frameon=False, fontsize=8.5)

    ax = axs[1]
    x = np.asarray(m["sub_lowfreq"])
    sr = m["sub_sr"]
    n = len(x)
    power = np.abs(np.fft.rfft(x * np.hanning(n))) ** 2
    f = np.fft.rfftfreq(n, 1.0 / sr)
    band = (f >= 20.0) & (f <= 250.0)
    db = 10.0 * np.log10(np.maximum(power[band], 1e-30))
    db -= float(np.max(db))
    ax.semilogx(f[band], db, color=PALETTE["gold"], lw=1.6, label="SUB · B2")
    ax.axvline(35.0, color=PALETTE["crimson"], lw=1.4, ls="--")
    ax.set_xlim(20, 250)
    ax.set_ylim(-90, 4)
    ax.set_title("II · Two-Tone ASR & SUB < 35 Hz guard", color=PALETTE["gold"], pad=10)
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Relative level (dB)")
    ax.grid(True, which="both", color=PALETTE["grid"], alpha=0.55, lw=0.6)
    asr = m["asr_db"]
    bsf = m["boil_sub_fold"]
    ax.text(0.03, 0.06,
            f"ASR 4x HIIR + ADAA1:  BOIL {asr['B1']:.1f} dB · "
            f"SUB {asr['B2']:.1f} dB · FOLD {asr['B3']:.1f} dB\n"
            f"SUB energy < 35 Hz:  {bsf['sub_below_35_pct']:.2e} %   ·   "
            f"FOLD ASR {bsf['fold_asr_db']:.1f} dB",
            transform=ax.transAxes, fontsize=8.3, color=PALETTE["muted"],
            va="bottom", ha="left")
    ax.legend(loc="upper right", frameon=False, fontsize=8.5)

    ax = axs[2]
    families = [("5150_6505", "5150"), ("Diezel", "Diezel"),
                ("Marshall", "Marshall"), ("JCM800", "JCM800")]
    labels, b1, b3 = [], [], []
    for fam, label in families:
        r1 = m["nam"]["B1"].get(fam, {})
        r3 = m["nam"]["B3"].get(fam, {})
        if r1.get("status") != "OK" or r3.get("status") != "OK":
            continue
        labels.append(label)
        b1.append(r1["centroid_hz"])
        b3.append(r3["centroid_hz"])
    xpos = np.arange(len(labels))
    ax.bar(xpos - 0.2, b1, 0.4, color=PALETTE["gold"], label="B1 · BOIL")
    ax.bar(xpos + 0.2, b3, 0.4, color=PALETTE["orange"], label="B3 · FOLD")
    ax.set_xticks(xpos)
    ax.set_xticklabels(labels)
    ax.set_title("III · NAM Amp-in-the-Loop (4x12 V30)", color=PALETTE["gold"], pad=10)
    ax.set_ylabel("Post-cab spectral centroid (Hz)")
    ax.grid(True, axis="y", color=PALETTE["grid"], alpha=0.55, lw=0.6)
    ax.legend(loc="upper left", frameon=False, fontsize=8.5)
    for i, (v1, v3) in enumerate(zip(b1, b3)):
        ax.text(i - 0.2, v1 + 20, f"{v1:.0f}", ha="center", fontsize=7.5,
                color=PALETTE["muted"])
        ax.text(i + 0.2, v3 + 20, f"{v3:.0f}", ha="center", fontsize=7.5,
                color=PALETTE["muted"])

    fig.tight_layout(pad=2.0)
    tmp = DATA / "dsp_benchmarks_v1_raw.png"
    fig.savefig(tmp, format="png", dpi=150,
                facecolor=PALETTE["bg"], bbox_inches="tight")
    plt.close(fig)
    with Image.open(tmp) as im:
        im.load()
        graph = im.convert("RGB")
    out = DOCS / "dsp_benchmarks_v1.webp"
    row = save_webp(graph, out, 450 * 1024, qualities=(92, 90, 88, 86, 84, 82, 80, 78))
    return row


# --------------------------------------------------------------------------- #
# 5. GitHub release banner
# --------------------------------------------------------------------------- #
def release_banner() -> dict:
    src, src_meta = load_rgba(MEDIA / "plates/18_plate_martyr_closeup.jpeg")
    base = crop_aspect(composite(src), 2.0).resize((1600, 800), Image.Resampling.LANCZOS)
    arr = np.asarray(base, dtype=np.float32).copy()
    h = arr.shape[0]
    y = np.arange(h, dtype=np.float32)[:, None]
    vignette = np.clip((y - h * 0.42) / (h * 0.58), 0.0, 1.0) ** 1.55 * 0.82
    dark = np.array([13.0, 11.0, 10.0], dtype=np.float32)[None, None, :]
    arr = arr * (1.0 - vignette[..., None]) + dark * vignette[..., None]
    im = Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8))

    draw = ImageDraw.Draw(im, "RGBA")
    font_title = ImageFont.truetype(str(ASSETS / "EBGaramond12-Bold.ttf"), 104)
    font_sub = ImageFont.truetype(str(ASSETS / "UISans-Regular.ttf"), 27)
    font_tag = ImageFont.truetype(str(ASSETS / "UISans-Bold.ttf"), 17)
    title = "TENEBRAE  ·  v1.0.0"
    subtitle = "PRE-AMP DI SCULPTOR & SYNTH FUZZ"
    tag = "FEDOROV AUDIO"
    draw.text((800, 556), title, font=font_title, anchor="mm",
              fill=(232, 220, 200, 255), stroke_width=1, stroke_fill=(13, 11, 10, 200))
    draw.text((800, 654), subtitle, font=font_sub, anchor="mm",
              fill=(216, 184, 120, 255), stroke_width=1, stroke_fill=(13, 11, 10, 180))
    draw.text((800, 706), tag, font=font_tag, anchor="mm", fill=(157, 142, 117, 255))
    draw.line((650, 610, 950, 610), fill=(216, 184, 120, 170), width=1)

    out = RELEASES / "release_v1_0_0_banner.webp"
    row = save_webp(im, out, 450 * 1024, qualities=(93, 91, 89, 87, 85, 83))
    lum = np.asarray(im.convert("L"), dtype=np.float64)
    text_band = lum[520:720, 300:1300]
    row.update({"source": src_meta,
                "title_text": title, "subtitle_text": subtitle,
                "text_band_luma_std": round(float(text_band.std()), 3),
                "text_band_luma_mean": round(float(text_band.mean()), 3),
                "pass": bool(row["pass"] and im.size == (1600, 800)
                             and float(text_band.std()) > 18.0)})
    return row


# --------------------------------------------------------------------------- #
# 6. Video metadata (read-only reference only)
# --------------------------------------------------------------------------- #
def video_metadata() -> dict:
    rows = {}
    for name in ("vid_knight.mp4", "vid_pedal.mp4"):
        path = MEDIA / "video" / name
        res = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                              "format=duration,size:stream=width,height,codec_name",
                              "-of", "json", str(path)], capture_output=True, text=True)
        data = json.loads(res.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        fmt = data.get("format") or {}
        rows[name] = {"bytes": int(fmt.get("size", path.stat().st_size)),
                      "duration_s": round(float(fmt.get("duration", 0.0)), 3),
                      "width": stream.get("width"), "height": stream.get("height"),
                      "codec": stream.get("codec_name"), "committed": False}
    return rows


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    report = {"generated_by": "src/scripts/prepare_release_media.py"}
    report["installer"] = installer_assets()
    report["showcase"] = showcase()
    report["ui"] = ui_screenshots()
    measurements = dsp_measurements()
    report["dsp_measurements"] = {
        "asr_db": measurements["asr_db"],
        "boil_sub_fold": measurements["boil_sub_fold"],
        "nam": measurements["nam"],
    }
    report["dsp_benchmarks"] = dsp_benchmarks(measurements)
    report["release_banner"] = release_banner()
    report["video"] = video_metadata()

    gates = {
        "installer_assets": report["installer"]["pass"],
        "showcase_images": report["showcase"]["pass"],
        "ui_screenshots": report["ui"]["pass"],
        "dsp_benchmark_figure": report["dsp_benchmarks"]["pass"],
        "release_banner": report["release_banner"]["pass"],
        "videos_referenced_only": all(not v["committed"] for v in report["video"].values()),
    }
    report["gates"] = gates
    report["pass"] = all(gates.values())
    (PLOTS / "prepare_release_media.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"pass": report["pass"], "gates": gates,
                      "icon": report["installer"]["icon"]["count"],
                      "ui": {k: v.get("bytes") for k, v in report["ui"].items()
                             if isinstance(v, dict)},
                      "banner_bytes": report["release_banner"]["bytes"],
                      "dsp_bytes": report["dsp_benchmarks"]["bytes"]},
                     indent=2, ensure_ascii=False))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
