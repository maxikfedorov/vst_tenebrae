#!/usr/bin/env python3
"""TENEBRAE NAM baseline bench (Iteration 1B).

Selects one Amp-only profile per family (5150/6505, Diezel, Marshall), prefers
profiles with a real ``input_level_dbu >= 12`` and records an explicit
calibration fallback when no such profile exists. The selected model is
rendered through ``nam_reamp_cli``, then convolved with the reference Mesa
Oversized 4x12 V30 IR and measured psychometrically.

Outputs strict JSON only; renders stay in gitignored ``data/iter_1b/``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
USER_NAM = ROOT / "user" / "nam profiles"
USER_DI = ROOT / "user" / "gtr audio"
PLOTS = ROOT / "docs" / "iterations" / "iter_1b" / "plots"
RENDERS = ROOT / "data" / "iter_1b" / "reamp"
CLI = ROOT / "build_linux" / "nam_reamp_cli"

# Iteration 2A: fixed headroom pad after the unit-energy cab IR.
POST_IR_TRIM_DB = -6.0

FAMILIES = {
    "5150_6505": ("5150", "6505"),
    "Diezel": ("Diezel",),
    "Marshall": ("Marshall",),
}

FALLBACK_PREFERENCE = {
    "5150_6505": [
        "Peavey 5150 ~ Green ~ doubleyoud ~ t87953.nam",
    ],
    "Diezel": [
        "Diezel Herbert ~ (Ch 2-) EOB bal [18dBu] ~ kenazmusic ~ t57816.nam",
    ],
    "Marshall": [
        "Marshall JCM800 2203 ~ P5 B5 M5 T5 MV5 G5 ~ arthm ~ t1071.nam",
    ],
}

DI_KEYS = [
    "Fast Riff dop F",
    "Riff C# open strings",
    "Two Chords Play Open Strings",
    "High SOLO Open Strings",
]


def family_of(path: Path) -> str | None:
    name = str(path)
    for family, needles in FAMILIES.items():
        if any(n in name for n in needles):
            return family
    return None


def load_metadata(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data.get("metadata") or {}
    except Exception:
        return {}


def select_models() -> dict:
    candidates: dict[str, list[dict]] = {f: [] for f in FAMILIES}
    for path in sorted((USER_NAM / "Amp").rglob("*.nam")):
        if "_trash" in path.parts:
            continue
        family = family_of(path)
        if family is None:
            continue
        meta = load_metadata(path)
        if meta.get("gear_type") != "amp":
            continue
        input_level = meta.get("input_level_dbu")
        candidates[family].append(
            {
                "path": path,
                "input_level_dbu": input_level,
                "output_level_dbu": meta.get("output_level_dbu"),
                "loudness": meta.get("loudness"),
                "name": meta.get("name", path.stem),
            }
        )

    selected = {}
    for family, items in candidates.items():
        with_input = [c for c in items if isinstance(c["input_level_dbu"], (int, float)) and c["input_level_dbu"] >= 12.0]
        if with_input:
            with_input.sort(key=lambda c: (-float(c["input_level_dbu"]), c["path"].name))
            chosen = with_input[0]
            mode = "calibrated_input"
        else:
            chosen = None
            for preferred in FALLBACK_PREFERENCE.get(family, []):
                for c in items:
                    if c["path"].name == preferred:
                        chosen = c
                        break
                if chosen:
                    break
            if chosen is None and items:
                chosen = sorted(items, key=lambda c: c["path"].name)[0]
            mode = "fallback_no_input_level"
        if chosen is None:
            selected[family] = {"status": "BLOCKED", "reason": "no Amp-only profile"}
            continue
        selected[family] = {
            "status": "OK",
            "mode": mode,
            "path": str(chosen["path"].relative_to(ROOT)),
            "basename": chosen["path"].name,
            "input_level_dbu": chosen["input_level_dbu"],
            "output_level_dbu": chosen["output_level_dbu"],
            "loudness": chosen["loudness"],
            "candidates_total": len(items),
            "candidates_with_input_level": len(with_input),
            "calibration_fallback": mode != "calibrated_input",
        }
    return {"families": selected, "candidate_pool": sum(len(v) for v in candidates.values())}


def select_ir() -> dict:
    cab_dir = USER_NAM / "Cab" / "Mesa Oversized 4x12 V30"
    items = sorted(cab_dir.glob("*.wav"))
    if not items:
        return {"status": "BLOCKED", "reason": "Mesa Oversized 4x12 V30 IR not found"}
    scored = []
    for path in items:
        try:
            info = sf.info(path)
        except Exception:
            continue
        scored.append((0 if info.samplerate == 48000 else 1, -info.frames, path.name, path, info.samplerate))
    if not scored:
        return {"status": "BLOCKED", "reason": "no readable Mesa IR"}
    scored.sort(key=lambda t: (t[0], t[1], t[2]))
    _, _, _, path, rate = scored[0]
    return {
        "status": "OK",
        "path": str(path.relative_to(ROOT)),
        "basename": path.name,
        "sample_rate": rate,
        "resample_to": 48000,
        "normalization": "unit_energy",
    }


def load_ir(path: Path) -> np.ndarray:
    ir, sr = sf.read(path, always_2d=False)
    ir = np.asarray(ir, dtype=np.float64)
    if ir.ndim > 1:
        ir = ir.mean(axis=1)
    if sr != 48000:
        g = math.gcd(int(sr), 48000)
        ir = signal.resample_poly(ir, 48000 // g, int(sr) // g)
    energy = float(np.sqrt(np.sum(ir * ir)))
    if energy > 0.0:
        ir = ir / energy
    return ir


def band_energy(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    n = len(x)
    if n < 16:
        return 0.0
    window = np.hanning(n)
    spectrum = np.fft.rfft(x * window)
    power = np.abs(spectrum) ** 2
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    band = (freqs >= lo) & (freqs < hi)
    total = float(np.sum(power))
    return float(np.sum(power[band]) / total) if total > 0 else 0.0


def roughness(x: np.ndarray, sr: int) -> float:
    """Simplified Vassilakis roughness: pairwise beating of spectral peaks."""
    frame = 4096
    hop = 2048
    if len(x) < frame:
        return 0.0
    values = []
    window = np.hanning(frame)
    for start in range(0, len(x) - frame, hop):
        seg = x[start : start + frame] * window
        spectrum = np.abs(np.fft.rfft(seg))
        freqs = np.fft.rfftfreq(frame, 1.0 / sr)
        peaks, props = signal.find_peaks(spectrum, height=np.max(spectrum) * 0.05)
        if len(peaks) < 2:
            continue
        order = np.argsort(props["peak_heights"])[-12:]
        peaks = peaks[order]
        amps = props["peak_heights"][order]
        total = 0.0
        norm = float(np.sum(amps * amps))
        if norm <= 0:
            continue
        for i in range(len(peaks)):
            for j in range(i + 1, len(peaks)):
                f1, f2 = freqs[peaks[i]], freqs[peaks[j]]
                a1, a2 = amps[i], amps[j]
                fmin = min(f1, f2)
                if fmin <= 0:
                    continue
                s = 0.24 / fmin
                xdif = abs(f1 - f2) * s
                bell = math.exp(-3.5 * xdif) - math.exp(-5.75 * xdif)
                total += a1 * a2 * bell
        values.append(total / norm)
    return float(np.mean(values)) if values else 0.0


def spectral_metrics(x: np.ndarray, sr: int) -> dict:
    n = len(x)
    window = np.hanning(n)
    spectrum = np.fft.rfft(x * window)
    power = np.abs(spectrum) ** 2 + 1e-20
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    centroid = float(np.sum(freqs * power) / np.sum(power))
    eps = max(float(np.mean(power)) * 1e-10, 1e-30)
    geo = float(np.exp(np.mean(np.log(power + eps))))
    arith = float(np.mean(power)) + eps
    sfm = geo / arith if arith > 0 else 0.0
    clank = band_energy(x, sr, 1000.0, 3200.0) * 100.0
    fizz_band = band_energy(x, sr, 3800.0, 6800.0) * 100.0
    return {
        "spectral_centroid_hz": centroid,
        "sfm": sfm,
        "sub_mud_percent": band_energy(x, sr, 0.0, 120.0) * 100.0,
        "fizz_percent": band_energy(x, sr, 8000.0, sr / 2.0) * 100.0,
        "clank_band_percent": clank,
        "post_cab_fizz_percent": fizz_band,
        "presence_clank_ratio": (fizz_band / clank) if clank > 0.0 else 0.0,
    }


def ultra_hf_percent(x: np.ndarray, sr: int) -> float:
    """Pre-cab alias energy above 8 kHz."""
    return band_energy(x, sr, 8000.0, sr / 2.0) * 100.0


def two_tone_asr_db(x: np.ndarray, sr: int, f1: float = 1000.0, f2: float = 1100.0, max_harmonic: int = 16) -> float:
    """Alias energy relative to the intended harmonic + IMD set, in dB.

    Bins around ``k*f1``, ``k*f2`` and all low-order intermodulation products
    ``m*f1 + n*f2`` (|m|,|n| <= 9) are treated as intended. Everything else in
    20 Hz..20 kHz is a reflected/aliased component. This keeps legitimate IMD
    from masking the oversampling benefit.
    """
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
    harm_energy = float(np.sum(power[band & intended]))
    non_energy = float(np.sum(power[band & ~intended]))
    if harm_energy <= 0.0:
        return -200.0
    return 10.0 * math.log10(max(non_energy, 1e-30) / harm_energy)


def pre_cab_metrics(x: np.ndarray, sr: int, ood_fraction=None, asr: bool = False) -> dict:
    x = np.asarray(x, dtype=np.float64)
    return {
        "ultra_hf_percent": ultra_hf_percent(x, sr),
        "dc_offset": float(np.mean(x)) if len(x) else 0.0,
        "two_tone_asr_db": two_tone_asr_db(x, sr) if asr else None,
        "ood_fraction": ood_fraction,
        "peak_dbfs": 20.0 * math.log10(float(np.max(np.abs(x)))) if len(x) and np.max(np.abs(x)) > 0 else -1000.0,
    }


def post_cab_metrics(x: np.ndarray, sr: int, telemetry: dict) -> dict:
    x = np.asarray(x, dtype=np.float64)
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    rms = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
    peak_db = 20.0 * math.log10(peak) if peak > 0 else -1000.0
    rms_db = 20.0 * math.log10(rms) if rms > 0 else -1000.0
    out = {
        "peak_dbfs": peak_db,
        "rms_dbfs": rms_db,
        "crest_db": peak_db - rms_db,
        "dc_offset": float(np.mean(x)) if len(x) else 0.0,
        "ood_fraction": telemetry.get("ood_fraction"),
        "non_finite_count": telemetry.get("non_finite_count"),
    }
    out.update(spectral_metrics(x, sr))
    out["roughness_vassilakis"] = roughness(x, sr)
    return out


def metrics(x: np.ndarray, sr: int, telemetry: dict) -> dict:
    """Backward-compatible post-cab metrics (iter_1b keys preserved)."""
    return post_cab_metrics(x, sr, telemetry)


def waveshaper_proxy(x: np.ndarray, sr: int, drive: float = 8.0) -> np.ndarray:
    """4x oversampled tanh proxy used as a physical OOD control (not NAM)."""
    up = signal.resample_poly(x, 4, 1)
    shaped = np.tanh(drive * up) / math.tanh(drive)
    return signal.resample_poly(shaped, 1, 4)[: len(x)]


def run_cli(model: Path, di: Path, out: Path, telemetry_path: Path, extra: list | None = None) -> tuple[dict, str | None]:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(CLI),
        "--model",
        str(model),
        "--in",
        str(di),
        "--out",
        str(out),
        "--di-dbu",
        "12",
        "--output-mode",
        "normalized",
        "--json",
        str(telemetry_path),
    ]
    if extra:
        cmd.extend(str(x) for x in extra)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return {}, (proc.stderr or proc.stdout).strip()
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1]), None
    except Exception as exc:  # pragma: no cover
        return {}, f"telemetry parse error: {exc}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="TENEBRAE NAM baseline bench")
    parser.add_argument("--json", default=str(PLOTS / "nam_baseline_1b.json"))
    parser.add_argument("--skip-ir", action="store_true")
    args = parser.parse_args()

    if not CLI.exists():
        print(f"missing nam_reamp_cli at {CLI}", file=sys.stderr)
        return 2

    selector = select_models()
    ir_info = select_ir()
    ir = load_ir(ROOT / ir_info["path"]) if ir_info["status"] == "OK" and not args.skip_ir else None

    di_files = []
    for key in DI_KEYS:
        matches = [p for p in sorted(USER_DI.glob("*.wav")) if key in p.name]
        if matches:
            di_files.append(matches[0])

    cases = []
    for di in di_files:
        di_buffer, di_sr = sf.read(di, always_2d=False)
        mono = np.asarray(di_buffer, dtype=np.float64)
        if mono.ndim > 1:
            mono = mono.mean(axis=1)
        for family, info in selector["families"].items():
            if info["status"] != "OK":
                cases.append({"di": di.name, "family": family, "status": "BLOCKED", "reason": info.get("reason")})
                continue
            model = ROOT / info["path"]
            stem = re.sub(r"[^a-z0-9]+", "_", f"{di.stem}_{family}".lower()).strip("_")[:120]
            render = RENDERS / f"{stem}.wav"
            telemetry_path = RENDERS / f"{stem}.json"
            telemetry, error = run_cli(model, di, render, telemetry_path)
            if error:
                cases.append(
                    {"di": di.name, "family": family, "status": "FAIL", "reason": error, "model": info["path"]}
                )
                continue
            rendered, render_sr = sf.read(render, always_2d=False)
            rendered = np.asarray(rendered, dtype=np.float64)
            trim = 10.0 ** (POST_IR_TRIM_DB / 20.0)
            if ir is not None:
                wet = signal.fftconvolve(rendered, ir, mode="full")[: len(rendered)] * trim
            else:
                wet = rendered * trim
            is_twotone = "twotone" in di.name.lower()
            cases.append(
                {
                    "di": di.name,
                    "family": family,
                    "status": "OK",
                    "model": info["path"],
                    "model_mode": info["mode"],
                    "calibration_fallback": info["calibration_fallback"],
                    "render": str(render.relative_to(ROOT)),
                    "sample_rate": render_sr,
                    "post_ir_trim_db": POST_IR_TRIM_DB,
                    "pre_cab": {
                        "wet_di": pre_cab_metrics(mono, di_sr, asr=is_twotone),
                        "amp_di": pre_cab_metrics(rendered, render_sr, telemetry.get("ood_fraction"), asr=is_twotone),
                    },
                    "post_cab": post_cab_metrics(wet, render_sr, telemetry),
                    "metrics": metrics(wet, render_sr, telemetry),
                    "nam_telemetry": telemetry,
                }
            )
        # Physical OOD control proxy.
        proxy = waveshaper_proxy(mono, di_sr)
        trim = 10.0 ** (POST_IR_TRIM_DB / 20.0)
        wet = proxy * trim
        cases.append(
            {
                "di": di.name,
                "family": "proxy_4x_waveshaper",
                "status": "OK",
                "model": "physical_proxy",
                "render": None,
                "sample_rate": di_sr,
                "post_ir_trim_db": POST_IR_TRIM_DB,
                "pre_cab": {
                    "wet_di": pre_cab_metrics(mono, di_sr, asr=("twotone" in di.name.lower())),
                    "amp_di": pre_cab_metrics(proxy, di_sr, asr=("twotone" in di.name.lower())),
                },
                "post_cab": post_cab_metrics(wet, di_sr, {}),
                "metrics": metrics(wet, di_sr, {}),
            }
        )

    report = {
        "schema": "tenebrae.nam_baseline.1b",
        "metrics_schema": "tenebrae.metrics.2a",
        "generated_by": "src/scripts/reamp_bench.py",
        "post_ir_trim_db": POST_IR_TRIM_DB,
        "nam_cli": str(CLI.relative_to(ROOT)),
        "selector": selector,
        "ir": ir_info,
        "di_files": [
            {"name": p.name, "sha256": sha256(p), "sample_rate": sf.info(p).samplerate} for p in di_files
        ],
        "cases": cases,
        "all_complete": all(c["status"] == "OK" for c in cases),
        "cases_ok": sum(1 for c in cases if c["status"] == "OK"),
        "cases_total": len(cases),
    }
    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"all_complete": report["all_complete"], "cases_ok": report["cases_ok"], "out": str(out)}))
    return 0 if report["all_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
