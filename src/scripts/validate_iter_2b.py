#!/usr/bin/env python3
"""Iteration 2B validation: production C++ Pole A vs Python 2A reference + NAM.

Every check is numeric (strict JSON). No image is ever loaded; matplotlib only
writes PNG dashboards for the Customer.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "scripts"))

import proto_clank_2a as proto  # noqa: E402
import reamp_bench as rb  # noqa: E402

BUILD = ROOT / "build_linux"
CLI = BUILD / "tenebrae_cli"
NAM = BUILD / "nam_reamp_cli"
VENV = ROOT / ".venv" / "bin" / "python"
OUT_DIR = ROOT / "docs" / "iterations" / "iter_2b"
PLOTS = OUT_DIR / "plots"
WORK = ROOT / "data" / "iter_2b" / "work"
AUDITION = ROOT / "data" / "iter_2b" / "audition"
WET = WORK / "wet"

FAMILY_PROFILE = {"5150_6505": 0, "Diezel": 1, "Marshall": 2}
FAMILY_LABEL = {"5150_6505": "5150", "Diezel": "Diezel", "Marshall": "Marshall"}
AUDITION_DI = ["Fast Riff dop F", "Riff C# open strings"]


def run(cmd, **kwargs):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kwargs)


def run_json(cmd, **kwargs):
    proc = run(cmd, **kwargs)
    if proc.returncode != 0:
        return None, (proc.stderr or proc.stdout).strip()
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1]), None
    except Exception as exc:  # noqa: BLE001
        return None, f"json parse: {exc}"


def gate(gate_id: str, passed: bool, detail) -> dict:
    return {"id": gate_id, "pass": bool(passed), "detail": detail}


def safe_round(value, digits=4):
    return None if value is None else round(float(value), digits)


def load_mono(path: Path):
    x, sr = sf.read(path, always_2d=False)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    return x, sr


def write_wav(path: Path, x: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, np.asarray(x, dtype=np.float32), int(sr), subtype="FLOAT")


def apply_ir(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    wet = signal.fftconvolve(x, ir, mode="full")[: len(x)]
    return wet * (10.0 ** (rb.POST_IR_TRIM_DB / 20.0))


def analyze_amp(rendered: np.ndarray, sr: int, ir: np.ndarray, telemetry: dict) -> dict:
    return rb.post_cab_metrics(apply_ir(rendered, ir), sr, telemetry)


def cv(values) -> float:
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return 0.0
    mean = statistics.fmean(vals)
    return statistics.pstdev(vals) / mean if mean else 0.0


# ---------------------------------------------------------------------------
# CLI probes
# ---------------------------------------------------------------------------


def apvts_gate() -> dict:
    text = (ROOT / "docs" / "PARAMETER_REGISTRY.md").read_text(encoding="utf-8")
    import re

    registry = re.findall(r"^\|\s*`((?:CORE|SYS|ADV)_[A-Z0-9_]+)`\s*\|", text, re.MULTILINE)
    dumped, error = run_json([CLI, "--dump-params"])
    if error:
        return gate("apvts_registry_parity", False, error)
    cpp = [p["id"] for p in dumped["params"]]
    ok = len(registry) == 48 and len(cpp) == 48 and set(registry) == set(cpp) and len(set(cpp)) == 48
    return gate(
        "apvts_registry_parity",
        ok,
        {"registry": len(registry), "cpp": len(cpp), "missing": sorted(set(registry) - set(cpp))},
    )


def null_gate() -> dict:
    files = sorted((ROOT / "data" / "test_inputs").glob("synth_*.wav"))
    for key in rb.DI_KEYS:
        match = [p for p in sorted((ROOT / "user" / "gtr audio").glob("*.wav")) if key in p.name]
        if match:
            files.append(match[0])
    cases = []
    ok = True
    for path in files:
        data, error = run_json([CLI, "--null-test", "--in", path])
        good = error is None and data.get("pass") is True and data.get("max_abs_diff") == 0.0
        ok = ok and good
        cases.append({"file": path.name, "pass": good, "max_abs_diff": None if data is None else data.get("max_abs_diff")})
    return gate("null_test", ok, {"cases": cases})


def phase_gate() -> dict:
    data, error = run_json([CLI, "--hiir-phase-test"])
    if error:
        return gate("phase_comb", False, error)
    return gate("phase_comb", bool(data.get("pass")), data)


def tight_gate() -> dict:
    data, error = run_json([CLI, "--tight-sweep-test"])
    if error:
        return gate("tight_sweep", False, error)
    cases = {c["tight"]: c for c in data["cases"]}
    a1 = cases[65.0]["measured_hz"]
    a2 = cases[85.0]["measured_hz"]
    ok = (
        data.get("monotonic") is True
        and abs(a1 - 321.2) < 3.0
        and abs(a2 - 447.0) < 3.0
        and (a2 - a1) > 100.0
        and all(abs(c["measured_hz"] - c["designed_hz"]) < 3.0 for c in data["cases"])
    )
    return gate("tight_sweep", ok, data)


def zdf_parity_gate() -> tuple[dict, dict]:
    data, error = run_json([CLI, "--zdf-parity-test"])
    if error:
        return gate("zdf_python_parity", False, error), {}
    freqs = np.asarray(data["freqs"], dtype=np.float64)
    fs = data["sample_rate"]

    def ref_sos(sos):
        f, db = proto.filter_fr(sos, fs, 65536)
        return np.interp(freqs, f, db)

    refs = {
        "dc20": ref_sos(proto.dc_block_sos(fs)),
        "dehum_p90": ref_sos(proto.dehum_sos(1.0, 0, fs)),
        "dehum_single": ref_sos(proto.dehum_sos(1.0, 1, fs)),
        "dehum_bassvi": ref_sos(proto.dehum_sos(1.0, 2, fs)),
        "guard8k": ref_sos(proto.one_pole_lpf_sos(8000.0, fs)),
        "prehpf_tight65": ref_sos(proto.one_pole_hpf_sos(50.0 + 500.0 * 0.65**1.42, fs)),
        "tightdip_85": ref_sos(proto.peaking_sos(250.0, 1.0, -2.0 * (85.0 - 65.0) / 35.0, fs)),
        "midbell_clank50": ref_sos(proto.peaking_sos(1700.0, 1.0, 6.0, fs)),
        "fizz_5k8_os": ref_sos(proto._anti_fizz_sos(5800.0, fs * 4)),
    }
    for i in range(4):
        sos, trim = proto.amp_profile_sos(proto.AMP_PROFILES[i], fs)
        refs[f"amp_{i}"] = ref_sos(sos) + trim if len(sos) else np.zeros_like(freqs)

    diffs = {}
    for name, ref in refs.items():
        cpp = np.asarray(data["curves"][name], dtype=np.float64)
        diffs[name] = safe_round(float(np.max(np.abs(cpp - ref))), 5)
    ok = all((v is not None and v < 0.05) for v in diffs.values())

    # De-Humbucker audit computed from the C++ curves themselves.
    def at(curve, freq):
        return float(np.interp(freq, freqs, np.asarray(data["curves"][curve])))

    audit = {}
    audit_ok = True
    for voice in ("dehum_p90", "dehum_single", "dehum_bassvi"):
        band = (freqs >= 2600.0) & (freqs <= 4300.0)
        curve = np.asarray(data["curves"][voice])
        idx = int(np.argmax(curve[band]))
        peak_freq = float(freqs[band][idx])
        peak_db = float(curve[band][idx])
        at_2100 = at(voice, 2100.0)
        at_12k = at(voice, 12000.0)
        suppression = peak_db - at_2100
        good = 2600.0 <= peak_freq <= 4300.0 and suppression > 0.5 and at_12k < 0.0
        audit_ok = audit_ok and good
        audit[voice] = {
            "peak_hz": safe_round(peak_freq, 1),
            "peak_db": safe_round(peak_db, 3),
            "gain_2100_db": safe_round(at_2100, 3),
            "suppression_db": safe_round(suppression, 3),
            "gain_12000_db": safe_round(at_12k, 3),
            "pass": good,
        }
    return (
        gate("zdf_python_parity", ok, {"max_abs_db": diffs}),
        gate("dehum_fr_audit_cpp", audit_ok, audit),
    )


def a1_parity_gate() -> tuple[dict, dict]:
    src = ROOT / "data" / "test_inputs" / "synth_riff_A1_48k.wav"
    out = WORK / "a1_cpp.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = run([CLI, "--in", src, "--out", out, "--preset", "A1"])
    if proc.returncode != 0:
        return gate("a1_cpp_vs_python", False, (proc.stderr or proc.stdout).strip()), {}
    x, sr = load_mono(src)
    y = proto.process_pole_a(x, sr, proto.A1_LOATHE_CLANK)
    z, _ = load_mono(out)
    n = min(len(y), len(z))
    y, z = y[:n], z[:n]
    # HIIR and scipy.resample_poly have different constant group delays; align
    # the integer lag before comparing waveform correlation.
    c = signal.correlate(z, y, mode="full", method="fft")
    lag = int(np.argmax(c)) - (n - 1)
    if lag > 0:
        z = z[lag:]
        y = y[: len(z)]
    elif lag < 0:
        y = y[-lag:]
        z = z[: len(y)]
    n = len(y)
    corr = float(np.corrcoef(y, z)[0, 1])
    edges = [63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
    f = np.fft.rfftfreq(n, 1.0 / sr)
    py = np.abs(np.fft.rfft(y)) ** 2
    cp = np.abs(np.fft.rfft(z)) ** 2
    bands = {}
    max_diff = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (f >= lo) & (f < hi)
        diff = 10.0 * math.log10(cp[mask].sum() + 1e-30) - 10.0 * math.log10(py[mask].sum() + 1e-30)
        bands[f"{lo}-{hi}"] = safe_round(diff, 3)
        if hi <= 8000:
            max_diff = max(max_diff, abs(diff))
    ok = corr > 0.95 and max_diff < 1.0
    detail = {"correlation": safe_round(corr, 5), "band_delta_db": bands, "max_delta_63_8k_db": safe_round(max_diff, 3)}
    return gate("a1_cpp_vs_python", ok, detail), detail


def aliasing_gate() -> tuple[dict, dict]:
    src = ROOT / "data" / "test_inputs" / "synth_twotone_asr_48k.wav"
    out_dir = WORK / "alias"
    data, error = run_json([CLI, "--aliasing-test", "--in", src, "--out-dir", out_dir])
    if error:
        return gate("aliasing_asr", False, error), {}

    def load(name):
        return load_mono(out_dir / f"{name}.wav")[0], 48000

    a1x, fs = load("alias_1x")
    a4x, _ = load("alias_4x")
    a4xa, _ = load("alias_4x_adaa")
    a4xal, _ = load("alias_4x_adaa_lpf")
    h1x, _ = load("hf_1x")
    h4xa, _ = load("hf_4x_adaa")
    metrics = {
        "asr_1x_db": safe_round(rb.two_tone_asr_db(a1x, fs), 3),
        "asr_4x_db": safe_round(rb.two_tone_asr_db(a4x, fs), 3),
        "asr_4x_adaa_db": safe_round(rb.two_tone_asr_db(a4xa, fs), 3),
        "asr_4x_adaa_lpf_db": safe_round(rb.two_tone_asr_db(a4xal, fs), 3),
        "uhf_4x_adaa_pct": safe_round(rb.ultra_hf_percent(a4xa, fs), 4),
        "uhf_4x_adaa_lpf_pct": safe_round(rb.ultra_hf_percent(a4xal, fs), 4),
        "hf_asr_1x_db": safe_round(rb.two_tone_asr_db(h1x, fs, 7000.0, 7300.0), 3),
        "hf_asr_4x_adaa_db": safe_round(rb.two_tone_asr_db(h4xa, fs, 7000.0, 7300.0), 3),
        "hf_improvement_db": safe_round(
            rb.two_tone_asr_db(h1x, fs, 7000.0, 7300.0) - rb.two_tone_asr_db(h4xa, fs, 7000.0, 7300.0), 3
        ),
    }
    ok = (
        metrics["asr_4x_adaa_db"] < metrics["asr_1x_db"]
        and metrics["uhf_4x_adaa_lpf_pct"] < metrics["uhf_4x_adaa_pct"]
        and metrics["hf_improvement_db"] >= 15.0
    )
    return gate("aliasing_asr", ok, metrics), metrics


def dead_control_gate() -> dict:
    data, error = run_json([CLI, "--dead-control-pole-a"])
    if error:
        return gate("dead_control_pole_a", False, error)
    return gate("dead_control_pole_a", bool(data.get("pass")), data)


def multi_sr_gate() -> tuple[dict, dict]:
    data, error = run_json([CLI, "--multi-sr-test"])
    if error:
        return gate("multi_sr_block", False, error), {}
    rtf = data.get("rtf_96k_4x_block512", 1.0)
    ok = bool(data.get("pass")) and data.get("non_finite") == 0 and rtf < 0.025
    return gate("multi_sr_block", ok, {**data, "rtf_pass": rtf < 0.025}), {"rtf": rtf}


def hibernation_gate() -> dict:
    data, error = run_json([CLI, "--hibernation-test"])
    if error:
        return gate("hibernation", False, error)
    return gate("hibernation", bool(data.get("pass")), data)


# ---------------------------------------------------------------------------
# NAM matrix on the production C++ render
# ---------------------------------------------------------------------------


def render_cpp(di: Path, preset: str, tag: str, params: list[str] | None = None) -> Path:
    WET.mkdir(parents=True, exist_ok=True)
    out = WET / f"{tag}.wav"
    if out.exists():
        return out
    cmd = [CLI, "--in", di, "--out", out, "--preset", preset]
    for p in params or []:
        cmd += ["--param", p]
    proc = run(cmd)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip())
    return out


def run_nam_matrix(selector: dict, ir: np.ndarray, di_files: list) -> list:
    cases = []
    cache = {}

    for di in di_files:
        di_mono, sr = load_mono(di)

        for family, info in selector["families"].items():
            if info["status"] != "OK":
                cases.append({"di": di.name, "amp": family, "variant": "baseline", "status": "BLOCKED"})
                continue
            model = ROOT / info["path"]
            profile = FAMILY_PROFILE[family]

            def nam(source: np.ndarray | Path, tag: str):
                if tag in cache:
                    return cache[tag]
                wet_path = source if isinstance(source, Path) else None
                if wet_path is None:
                    wet_path = WORK / f"{tag}_in.wav"
                    write_wav(wet_path, source, sr)
                out = WORK / f"{tag}_amp.wav"
                tel = WORK / f"{tag}_amp.json"
                telemetry, error = rb.run_cli(model, wet_path, out, tel)
                cache[tag] = (telemetry, error, out)
                return cache[tag]

            # Baseline: raw DI through the same NAM + IR.
            telemetry, error, amp_out = nam(di, f"baseline_{family}_{di.stem[:36]}")
            if error:
                cases.append({"di": di.name, "amp": family, "variant": "baseline", "status": "FAIL", "reason": error})
                continue
            rendered, render_sr = load_mono(amp_out)
            cases.append(
                {
                    "di": di.name,
                    "amp": family,
                    "amp_label": FAMILY_LABEL[family],
                    "variant": "baseline",
                    "status": "OK",
                    "post": analyze_amp(rendered, render_sr, ir, telemetry),
                    "pre": {
                        "wet_di": rb.pre_cab_metrics(di_mono, sr),
                        "amp_di": rb.pre_cab_metrics(rendered, render_sr, telemetry.get("ood_fraction")),
                    },
                    "telemetry": telemetry,
                }
            )

            for key in ("A1", "A2", "A3"):
                wet_path = render_cpp(
                    di, key, f"{key}_{family}_{di.stem[:36]}", [f"ADV_AMP_PROFILE={profile}"]
                )
                wet_mono, _ = load_mono(wet_path)
                telemetry, error, amp_out = nam(wet_path, f"{key}_{family}_{di.stem[:36]}")
                if error:
                    cases.append({"di": di.name, "amp": family, "variant": key, "status": "FAIL", "reason": error})
                    continue
                rendered, render_sr = load_mono(amp_out)
                cases.append(
                    {
                        "di": di.name,
                        "amp": family,
                        "amp_label": FAMILY_LABEL[family],
                        "variant": key,
                        "status": "OK",
                        "post": analyze_amp(rendered, render_sr, ir, telemetry),
                        "pre": {
                            "wet_di": rb.pre_cab_metrics(wet_mono, sr),
                            "amp_di": rb.pre_cab_metrics(rendered, render_sr, telemetry.get("ood_fraction")),
                        },
                        "telemetry": telemetry,
                    }
                )

            # Flat Amp Interface reference for convergence.
            wet_path = render_cpp(di, "A1", f"A1flat_{family}_{di.stem[:36]}", ["ADV_AMP_PROFILE=3"])
            wet_mono, _ = load_mono(wet_path)
            telemetry, error, amp_out = nam(wet_path, f"A1flat_{family}_{di.stem[:36]}")
            if not error:
                rendered, render_sr = load_mono(amp_out)
                cases.append(
                    {
                        "di": di.name,
                        "amp": family,
                        "amp_label": FAMILY_LABEL[family],
                        "variant": "A1_flat",
                        "status": "OK",
                        "post": analyze_amp(rendered, render_sr, ir, telemetry),
                        "pre": {
                            "wet_di": rb.pre_cab_metrics(wet_mono, sr),
                            "amp_di": rb.pre_cab_metrics(rendered, render_sr, telemetry.get("ood_fraction")),
                        },
                        "telemetry": telemetry,
                    }
                )
    return cases


def nam_gates(cases: list) -> list:
    gates = []
    ok_cases = [c for c in cases if c["status"] == "OK"]
    gates.append(
        gate(
            "nam_matrix_complete",
            len(ok_cases) == len(cases) and len(cases) > 0,
            {"ok": len(ok_cases), "total": len(cases)},
        )
    )

    def find(di, amp, variant):
        return next((c for c in ok_cases if c["di"] == di and c["amp"] == amp and c["variant"] == variant), None)

    sub_rows = []
    sub_ok = True
    for c in ok_cases:
        if c["amp"] != "5150_6505" or c["variant"] not in ("A1", "A2"):
            continue
        base = find(c["di"], c["amp"], "baseline")
        if base is None:
            sub_ok = False
            continue
        good = c["post"]["sub_mud_percent"] < 16.5 and c["post"]["sub_mud_percent"] < base["post"]["sub_mud_percent"]
        sub_ok = sub_ok and good
        sub_rows.append(
            {
                "di": c["di"][:28],
                "variant": c["variant"],
                "baseline": safe_round(base["post"]["sub_mud_percent"], 2),
                "value": safe_round(c["post"]["sub_mud_percent"], 2),
                "pass": good,
            }
        )
    gates.append(gate("sub_mud_5150", sub_ok, {"rows": sub_rows}))

    growth = []
    per_amp = {}
    for amp in FAMILY_PROFILE:
        vals = []
        for c in ok_cases:
            if c["variant"] != "A1" or c["amp"] != amp:
                continue
            base = find(c["di"], amp, "baseline")
            if base:
                delta = c["post"]["clank_band_percent"] - base["post"]["clank_band_percent"]
                vals.append(delta)
                growth.append(delta)
        per_amp[amp] = safe_round(statistics.fmean(vals), 2) if vals else None
    mean_growth = statistics.fmean(growth) if growth else 0.0
    gates.append(
        gate(
            "clank_band_growth",
            mean_growth > 1.0 and all((v or 0) > 0 for v in per_amp.values()),
            {"mean_growth_pp": safe_round(mean_growth, 2), "per_amp_pp": per_amp},
        )
    )

    fizz_rows = []
    fizz_ok = True
    for c in ok_cases:
        if c["variant"] not in ("A1", "A2"):
            continue
        base = find(c["di"], c["amp"], "baseline")
        if base is None:
            continue
        ratio = c["post"]["presence_clank_ratio"]
        ratio_delta = ratio - base["post"]["presence_clank_ratio"]
        # A1 must stay at the absolute target and not grow the index. A2 is a
        # deliberate boost preset, so the hard requirement is its absolute
        # ratio (<= 0.20) on every amp including Diezel.
        good = ratio <= 0.20 and (ratio_delta <= 0.065 if c["variant"] == "A1" else True)
        fizz_ok = fizz_ok and good
        fizz_rows.append(
            {
                "di": c["di"][:28],
                "amp": c["amp"],
                "variant": c["variant"],
                "presence_clank": safe_round(ratio, 4),
                "delta": safe_round(ratio_delta, 4),
                "pass": good,
            }
        )
    gates.append(gate("presence_clank_control", fizz_ok, {"rows": fizz_rows}))

    conv = {}
    for variant in ("A1", "A1_flat"):
        per_di = {}
        for di in sorted({c["di"] for c in ok_cases}):
            rows = [c for c in ok_cases if c["variant"] == variant and c["di"] == di]
            if len(rows) != 3:
                continue
            per_di[di] = {
                "centroid_cv": cv([r["post"]["spectral_centroid_hz"] for r in rows]),
                "clank_cv": cv([r["post"]["clank_band_percent"] for r in rows]),
                "presence_cv": cv([r["post"]["presence_clank_ratio"] for r in rows]),
            }
        conv[variant] = {
            "centroid_cv": statistics.fmean(v["centroid_cv"] for v in per_di.values()) if per_di else 1.0,
            "clank_cv": statistics.fmean(v["clank_cv"] for v in per_di.values()) if per_di else 1.0,
            "per_di": per_di,
        }
    matched, flat = conv.get("A1", {}), conv.get("A1_flat", {})
    conv_ok = (
        matched.get("centroid_cv", 1.0) < flat.get("centroid_cv", 1.0)
        and matched.get("clank_cv", 1.0) < flat.get("clank_cv", 1.0)
    )
    gates.append(gate("amp_interface_convergence", conv_ok, conv))

    non_finite = sum(int(c["telemetry"].get("non_finite_count") or 0) for c in ok_cases)
    max_ood = max((c["telemetry"].get("ood_fraction") or 0.0 for c in ok_cases if c["variant"] == "A3"), default=0.0)
    gates.append(
        gate(
            "nam_non_finite_and_a3",
            non_finite == 0,
            {"non_finite": non_finite, "a3_max_ood": safe_round(max_ood, 4)},
        )
    )
    return gates


def make_audition(selector: dict, ir: np.ndarray, di_files: list) -> list:
    produced = []
    for di in di_files:
        if not any(key in di.name for key in AUDITION_DI):
            continue
        di_mono, sr = load_mono(di)
        short = "fast_riff" if "Fast Riff" in di.name else "riff_cs"
        for family, info in selector["families"].items():
            if info["status"] != "OK":
                continue
            model = ROOT / info["path"]
            profile = FAMILY_PROFILE[family]
            for variant, wet_path in (
                ("bypass", None),
                ("A1", render_cpp(di, "A1", f"A1_{family}_{di.stem[:36]}", [f"ADV_AMP_PROFILE={profile}"])),
                ("A2", render_cpp(di, "A2", f"A2_{family}_{di.stem[:36]}", [f"ADV_AMP_PROFILE={profile}"])),
            ):
                tag = f"aud_{family}_{short}_{variant}"
                if wet_path is None:
                    wet = WORK / f"{tag}_in.wav"
                    write_wav(wet, di_mono, sr)
                else:
                    wet = wet_path
                out = WORK / f"{tag}_amp.wav"
                tel = WORK / f"{tag}_amp.json"
                if out.exists() and tel.exists():
                    telemetry = json.loads(tel.read_text(encoding="utf-8"))
                    error = None
                else:
                    telemetry, error = rb.run_cli(model, wet, out, tel)
                if error:
                    continue
                rendered, render_sr = load_mono(out)
                wet_ir = apply_ir(rendered, ir)
                dest = AUDITION / f"{short}__{FAMILY_LABEL[family]}__{variant}.wav"
                write_wav(dest, wet_ir, render_sr)
                produced.append(str(dest.relative_to(ROOT)))
    return produced


def twotone_probe(selector: dict, ir: np.ndarray) -> dict:
    src = ROOT / "data" / "test_inputs" / "synth_twotone_asr_48k.wav"
    wet_path = render_cpp(src, "A1", "twotone_A1")
    wet, fs = load_mono(wet_path)
    info = selector["families"]["5150_6505"]
    result = {
        "wet_di": rb.pre_cab_metrics(wet, fs, asr=True),
        "baseline_amp_di": None,
        "amp_di": None,
    }
    if info.get("status") != "OK":
        return result
    model = ROOT / info["path"]
    for label, source, tag in (("baseline", src, "twotone_baseline"), ("probe", wet_path, "twotone_A1")):
        out = WORK / f"{tag}_amp.wav"
        tel = WORK / f"{tag}_amp.json"
        telemetry, error = rb.run_cli(model, source, out, tel)
        if error:
            result[f"{label}_error"] = error
            continue
        rendered, sr = load_mono(out)
        key = "baseline_amp_di" if label == "baseline" else "amp_di"
        result[key] = rb.pre_cab_metrics(rendered, sr, telemetry.get("ood_fraction"), asr=True)
    return result


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------


def make_plots(tight: dict, zdf: dict, alias: dict, cases: list) -> list:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    paths = []
    PLOTS.mkdir(parents=True, exist_ok=True)
    freqs = np.asarray(zdf.get("freqs", []), dtype=np.float64)

    # 1. Tight sweep + de-hum.
    fig, axs = plt.subplots(1, 2, figsize=(15, 5))
    ax = axs[0]
    if tight.get("cases"):
        t = [c["tight"] for c in tight["cases"]]
        m = [c["measured_hz"] for c in tight["cases"]]
        d = [c["designed_hz"] for c in tight["cases"]]
        ax.plot(t, d, "k--", label="designed")
        ax.plot(t, m, "o-", label="measured")
        for c in tight["cases"]:
            ax.annotate(f'{c["measured_hz"]:.0f}', (c["tight"], c["measured_hz"]), fontsize=8)
    ax.set_title("Pre-HPF corner vs CORE_TIGHT")
    ax.set_xlabel("TIGHT %")
    ax.set_ylabel("Hz")
    ax.grid(alpha=0.3)
    ax.legend()
    ax = axs[1]
    for voice in ("dehum_p90", "dehum_single", "dehum_bassvi"):
        if voice in zdf.get("curves", {}):
            ax.semilogx(freqs, zdf["curves"][voice], label=voice)
    ax.axvline(2100.0, color="gray", ls=":", lw=1)
    ax.axvline(12000.0, color="gray", ls=":", lw=1)
    ax.set_xlim(50, 20000)
    ax.set_ylim(-40, 10)
    ax.set_title("De-Humbucker FR (production C++)")
    ax.set_xlabel("Hz")
    ax.set_ylabel("dB")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8)
    p = PLOTS / "tight_sweep_and_dehum_2b.png"
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    paths.append(str(p.relative_to(ROOT)))

    # 2. NAM comparison.
    amps = ["5150_6505", "Diezel", "Marshall"]
    variants = ["baseline", "A1", "A2", "A3"]
    metrics = ["sub_mud_percent", "clank_band_percent", "presence_clank_ratio"]
    fig, axs = plt.subplots(1, 3, figsize=(18, 5))
    for ax, metric in zip(axs, metrics):
        width = 0.2
        for i, var in enumerate(variants):
            vals = []
            for amp in amps:
                rows = [c["post"][metric] for c in cases if c["status"] == "OK" and c["amp"] == amp and c["variant"] == var]
                vals.append(statistics.fmean(rows) if rows else 0.0)
            ax.bar(np.arange(len(amps)) + (i - 1.5) * width, vals, width, label=var)
        ax.set_xticks(np.arange(len(amps)))
        ax.set_xticklabels([FAMILY_LABEL[a] for a in amps])
        ax.set_title(metric)
        ax.grid(axis="y", alpha=0.3)
        ax.legend(fontsize=8)
    p = PLOTS / "nam_cpp_comparison_2b.png"
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    paths.append(str(p.relative_to(ROOT)))

    # 3. Phase + ASR.
    fig, axs = plt.subplots(1, 2, figsize=(15, 5))
    ax = axs[0]
    labels = [f'{c["oversampling"]}x CLANK {c["clank"]:.0f}' for c in tight.get("_phase_cases", [])]
    if labels:
        vals = [c["ripple_db"] for c in tight["_phase_cases"]]
        ax.bar(labels, vals)
        ax.axhline(0.5, color="red", ls="--", label="4x limit")
        ax.axhline(1.0, color="orange", ls=":", label="2x limit")
        ax.set_title("50/50 phase ripple")
        ax.set_ylabel("dB")
        ax.tick_params(axis="x", rotation=25)
        ax.legend(fontsize=8)
    ax = axs[1]
    keys = ["asr_1x_db", "asr_4x_adaa_db", "asr_4x_adaa_lpf_db"]
    if alias:
        ax.bar(keys, [alias.get(k, 0.0) for k in keys])
        ax.set_title("Two-tone ASR (more negative is better)")
        ax.set_ylabel("dB")
        ax.tick_params(axis="x", rotation=20)
    p = PLOTS / "phase_and_asr_2b.png"
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    paths.append(str(p.relative_to(ROOT)))
    return paths


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="TENEBRAE 2B validation")
    parser.add_argument("--skip-nam", action="store_true")
    parser.add_argument("--out", default=str(PLOTS / "validation_iter_2b.json"))
    args = parser.parse_args()

    import shutil

    PLOTS.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    AUDITION.mkdir(parents=True, exist_ok=True)

    gates = []
    gates.append(
        gate(
            "native_build_artifacts",
            CLI.exists() and NAM.exists(),
            {"tenebrae_cli": CLI.exists(), "nam_reamp_cli": NAM.exists()},
        )
    )
    gates.append(apvts_gate())
    gates.append(null_gate())
    silence_data, silence_error = run_json([CLI, "--silence-test"])
    gates.append(gate("silence_sweep", bool(silence_data and silence_data.get("pass")), silence_data or silence_error))
    zdf_gate, dehum_gate = zdf_parity_gate()
    gates.append(zdf_gate)
    gates.append(dehum_gate)
    gates.append(phase_gate())
    gates.append(tight_gate())
    a1_gate, a1_detail = a1_parity_gate()
    gates.append(a1_gate)
    alias_gate, alias_metrics = aliasing_gate()
    gates.append(alias_gate)
    gates.append(dead_control_gate())
    multi_gate, multi_detail = multi_sr_gate()
    gates.append(multi_gate)
    gates.append(hibernation_gate())

    tight_data = run_json([CLI, "--tight-sweep-test"])[0] or {}
    phase_data = run_json([CLI, "--hiir-phase-test"])[0] or {}
    tight_data["_phase_cases"] = phase_data.get("cases", [])
    zdf_data = run_json([CLI, "--zdf-parity-test"])[0] or {}

    cases: list = []
    audition = []
    twotone = {}
    if not args.skip_nam:
        selector = rb.select_models()
        ir_info = rb.select_ir()
        ir = rb.load_ir(ROOT / ir_info["path"])
        di_files = []
        for key in rb.DI_KEYS:
            match = [p for p in sorted((ROOT / "user" / "gtr audio").glob("*.wav")) if key in p.name]
            if match:
                di_files.append(match[0])
        cases = run_nam_matrix(selector, ir, di_files)
        gates.extend(nam_gates(cases))
        audition = make_audition(selector, ir, di_files)
        twotone = twotone_probe(selector, ir)

    plots = make_plots(tight_data, zdf_data, alias_metrics, cases)

    report = {
        "schema": "tenebrae.validation.2b",
        "generated_by": "src/scripts/validate_iter_2b.py",
        "post_ir_trim_db": rb.POST_IR_TRIM_DB,
        "gates": gates,
        "pass": all(g["pass"] for g in gates),
        "gate_count": len(gates),
        "gates_passed": sum(1 for g in gates if g["pass"]),
        "a1_parity": a1_detail,
        "alias": alias_metrics,
        "cpu": multi_detail,
        "twotone_probe": twotone,
        "cases": cases,
        "audition": audition,
        "plots": plots,
    }
    out = Path(args.out)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "pass": report["pass"],
                "gates_passed": report["gates_passed"],
                "gate_count": report["gate_count"],
                "cases": len(cases),
                "out": str(out),
            }
        )
    )
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
