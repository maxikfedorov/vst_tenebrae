#!/usr/bin/env python3
"""Iteration 2A validation: Pole A math gates + NAM Amp-in-the-Loop matrix.

No vision is used. All plots are written for the Customer; every assertion is
numeric JSON (`PASS/FAIL`).
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "scripts"))

import proto_clank_2a as proto  # noqa: E402
import reamp_bench as rb  # noqa: E402

OUT_DIR = ROOT / "docs" / "iterations" / "iter_2a"
PLOTS = OUT_DIR / "plots"
WORK = ROOT / "data" / "iter_2a" / "work"
AUDITION = ROOT / "data" / "iter_2a" / "audition"

FAMILY_PROFILE = {"5150_6505": 0, "Diezel": 1, "Marshall": 2}
FAMILY_LABEL = {"5150_6505": "5150", "Diezel": "Diezel", "Marshall": "Marshall"}
AUDITION_DI = ["Fast Riff dop F", "Riff C# open strings"]


def load_mono(path: Path):
    x, sr = sf.read(path, always_2d=False)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    return x, sr


def write_wav(path: Path, x: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, np.asarray(x, dtype=np.float32), int(sr), subtype="FLOAT")


def variant_preset(base: proto.PoleAPreset, profile: int) -> proto.PoleAPreset:
    return proto.PoleAPreset(**{**proto.asdict(base), "amp_profile": profile})


def apply_ir(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    wet = signal.fftconvolve(x, ir, mode="full")[: len(x)]
    return wet * (10.0 ** (rb.POST_IR_TRIM_DB / 20.0))


def analyze_amp(rendered: np.ndarray, sr: int, ir: np.ndarray, telemetry: dict) -> dict:
    post = rb.post_cab_metrics(apply_ir(rendered, ir), sr, telemetry)
    return post


def safe_round(value, digits=4):
    if value is None:
        return None
    return round(float(value), digits)


def cv(values) -> float:
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return 0.0
    mean = statistics.fmean(vals)
    return statistics.pstdev(vals) / mean if mean else 0.0


def gate(gate_id: str, passed: bool, detail) -> dict:
    return {"id": gate_id, "pass": bool(passed), "detail": detail}


def math_gates() -> list:
    gates = []

    # Silence / zero-point / bias gate.
    fs = 48000
    silence = np.zeros(fs, dtype=np.float64)
    worst = 0.0
    worst_dc = 0.0
    configs = 0
    for clank in (0.0, 50.0, 100.0):
        for asym in (0.0, 50.0, 100.0):
            for sag in (0.0, 50.0, 100.0):
                for push in (0.0, 20.0):
                    p = proto.PoleAPreset(
                        core_clank=clank,
                        core_push_db=push,
                        clank_asym=asym,
                        clank_sag=sag,
                        gate_enable=True,
                        amp_profile=3,
                    )
                    y = proto.process_pole_a(silence, fs, p)
                    worst = max(worst, float(np.max(np.abs(y))))
                    worst_dc = max(worst_dc, abs(float(np.mean(y))))
                    configs += 1
    gates.append(
        gate(
            "silence_bias_gate",
            worst <= 1e-6 and worst_dc == 0.0,
            {"configs": configs, "worst_peak_linear": worst, "worst_dc": worst_dc},
        )
    )

    # 50/50 phase comb (ADAA1 + 2-tap compensation).
    phase = [proto.phase_comb_ripple(fs, c) for c in (0.0, 50.0)]
    gates.append(
        gate(
            "phase_comb_50_50",
            all(r["ripple_db"] < 0.5 for r in phase),
            {"cases": phase},
        )
    )

    # Aliasing / ASR.
    alias = proto.alias_compare(fs)
    asr_ok = (
        alias["4x_adaa"]["asr_db"] < alias["1x_no_adaa"]["asr_db"]
        and alias["4x_adaa_lpf"]["ultra_hf_percent"] < alias["4x_adaa"]["ultra_hf_percent"]
        and alias["hf_control_7k"]["4x_adaa_asr_db"] < alias["hf_control_7k"]["1x_no_adaa_asr_db"] - 5.0
    )
    gates.append(gate("aliasing_asr", asr_ok, alias))

    # De-Humbucker frequency response audit.
    dehum = proto.dehum_fr_audit(fs)
    dehum_ok = all(
        2600.0 <= v["peak_freq_hz"] <= 4300.0
        and v["hump_suppression_db"] > 0.5
        and v["gain_12000hz_db"] < 0.0
        for v in dehum.values()
    )
    gates.append(gate("dehum_fr_audit", dehum_ok, dehum))

    # Pre-HPF / mid-clank / fizz sanity (numeric, informational gate).
    hpf = {t: proto.pre_hpf_fc(proto.PoleAPreset(core_tight=t)) for t in (0.0, 50.0, 100.0)}
    hpf_ok = 60.0 <= hpf[0.0] and hpf[100.0] <= 360.0 and hpf[0.0] < hpf[50.0] < hpf[100.0]
    gates.append(gate("pre_hpf_range", hpf_ok, {"fc_hz": hpf}))
    return gates


def twotone_probe(selector: dict, ir: np.ndarray) -> dict:
    """Pre-cab ASR/Ultra-HF on the dedicated 1 kHz / 1.1 kHz probe."""
    fs = 48000
    x = proto._twotone_signal(fs)
    p = variant_preset(proto.A1_LOATHE_CLANK, 0)
    wet = proto.process_pole_a(x, fs, p)
    info = selector["families"]["5150_6505"]
    result = {
        "probe": "synth_twotone_asr_48k.wav",
        "preset": "A1",
        "amp": "5150_6505",
        "wet_di": rb.pre_cab_metrics(wet, fs, asr=True),
        "baseline_amp_di": None,
        "amp_di": None,
    }
    if info.get("status") != "OK":
        return result
    model = ROOT / info["path"]
    for label, signal_in, tag in (
        ("baseline", x, "twotone_baseline_5150"),
        ("probe", wet, "twotone_A1_5150"),
    ):
        wet_path = WORK / f"{tag}.wav"
        out = WORK / f"{tag}_amp.wav"
        tel = WORK / f"{tag}_amp.json"
        if out.exists() and tel.exists():
            telemetry = json.loads(tel.read_text(encoding="utf-8"))
            error = None
        else:
            write_wav(wet_path, signal_in, fs)
            telemetry, error = rb.run_cli(model, wet_path, out, tel)
        if error:
            result[f"{label}_error"] = error
            continue
        rendered, sr = sf.read(out, always_2d=False)
        rendered = np.asarray(rendered, dtype=np.float64)
        key = "baseline_amp_di" if label == "baseline" else "amp_di"
        result[key] = rb.pre_cab_metrics(rendered, sr, telemetry.get("ood_fraction"), asr=True)
        result[f"{label}_telemetry"] = telemetry
    return result


def run_nam_matrix(selector: dict, ir: np.ndarray, di_files: list, args) -> tuple[list, dict]:
    cases = []
    cache = {}

    for di in di_files:
        x, sr = load_mono(di)
        di_key = di.name
        wet_di_baseline = x

        for family, info in selector["families"].items():
            if info["status"] != "OK":
                cases.append({"di": di_key, "amp": family, "variant": "baseline", "status": "BLOCKED"})
                continue
            model = ROOT / info["path"]
            profile = FAMILY_PROFILE[family]

            def nam(mono: np.ndarray, tag: str, extra=None):
                wet_path = WORK / f"{tag}.wav"
                if tag not in cache:
                    write_wav(wet_path, mono, sr)
                    out = WORK / f"{tag}_amp.wav"
                    tel = WORK / f"{tag}_amp.json"
                    if not args.force and out.exists() and tel.exists():
                        try:
                            telemetry = json.loads(tel.read_text(encoding="utf-8"))
                            cache[tag] = (telemetry, None, out)
                        except Exception:
                            pass
                    if tag not in cache:
                        telemetry, error = rb.run_cli(model, wet_path, out, tel, extra=extra)
                        cache[tag] = (telemetry, error, out)
                return cache[tag]

            # Baseline = raw DI through the same NAM + IR.
            tag = f"baseline_{family}_{di.stem[:40]}"
            telemetry, error, amp_out = nam(x, tag)
            if error:
                cases.append({"di": di_key, "amp": family, "variant": "baseline", "status": "FAIL", "reason": error})
                continue
            rendered, render_sr = sf.read(amp_out, always_2d=False)
            rendered = np.asarray(rendered, dtype=np.float64)
            post = analyze_amp(rendered, render_sr, ir, telemetry)
            pre = {
                "wet_di": rb.pre_cab_metrics(wet_di_baseline, sr),
                "amp_di": rb.pre_cab_metrics(rendered, render_sr, telemetry.get("ood_fraction")),
            }
            cases.append(
                {
                    "di": di_key,
                    "amp": family,
                    "amp_label": FAMILY_LABEL[family],
                    "variant": "baseline",
                    "profile": "Flat (Direct)",
                    "status": "OK",
                    "post": post,
                    "pre": pre,
                    "telemetry": telemetry,
                }
            )

            for key, base in (("A1", proto.A1_LOATHE_CLANK), ("A2", proto.A2_MODERN_TIGHT_BOOST), ("A3", proto.A3_EXTREME_PUSH)):
                preset = variant_preset(base, profile)
                wet = proto.process_pole_a(x, sr, preset)
                wet_di = rb.pre_cab_metrics(wet, sr)
                tag = f"{key}_{family}_{di.stem[:40]}"
                telemetry, error, amp_out = nam(wet, tag)
                if error:
                    cases.append({"di": di_key, "amp": family, "variant": key, "status": "FAIL", "reason": error})
                    continue
                rendered, render_sr = sf.read(amp_out, always_2d=False)
                rendered = np.asarray(rendered, dtype=np.float64)
                post = analyze_amp(rendered, render_sr, ir, telemetry)
                cases.append(
                    {
                        "di": di_key,
                        "amp": family,
                        "amp_label": FAMILY_LABEL[family],
                        "variant": key,
                        "profile": proto.AMP_PROFILES[profile].name,
                        "status": "OK",
                        "post": post,
                        "pre": {
                            "wet_di": wet_di,
                            "amp_di": rb.pre_cab_metrics(rendered, render_sr, telemetry.get("ood_fraction")),
                        },
                        "telemetry": telemetry,
                    }
                )

            # A1 with Flat profile for Amp Interface convergence.
            flat_preset = variant_preset(proto.A1_LOATHE_CLANK, 3)
            wet_flat = proto.process_pole_a(x, sr, flat_preset)
            tag = f"A1flat_{family}_{di.stem[:40]}"
            telemetry, error, amp_out = nam(wet_flat, tag)
            if not error:
                rendered, render_sr = sf.read(amp_out, always_2d=False)
                rendered = np.asarray(rendered, dtype=np.float64)
                post = analyze_amp(rendered, render_sr, ir, telemetry)
                cases.append(
                    {
                        "di": di_key,
                        "amp": family,
                        "amp_label": FAMILY_LABEL[family],
                        "variant": "A1_flat",
                        "profile": "Flat (Direct)",
                        "status": "OK",
                        "post": post,
                        "pre": {
                            "wet_di": rb.pre_cab_metrics(wet_flat, sr),
                            "amp_di": rb.pre_cab_metrics(rendered, render_sr, telemetry.get("ood_fraction")),
                        },
                        "telemetry": telemetry,
                    }
                )

            # Diezel A3 calibration override.
            if family == "Diezel":
                preset = variant_preset(proto.A3_EXTREME_PUSH, profile)
                wet = proto.process_pole_a(x, sr, preset)
                tag = f"A3ovr_{family}_{di.stem[:40]}"
                telemetry, error, amp_out = nam(wet, tag, extra=["--override-in-dbu", "18"])
                if not error:
                    rendered, render_sr = sf.read(amp_out, always_2d=False)
                    rendered = np.asarray(rendered, dtype=np.float64)
                    post = analyze_amp(rendered, render_sr, ir, telemetry)
                    cases.append(
                        {
                            "di": di_key,
                            "amp": family,
                            "amp_label": FAMILY_LABEL[family],
                            "variant": "A3_override18",
                            "profile": proto.AMP_PROFILES[profile].name,
                            "status": "OK",
                            "post": post,
                            "pre": {
                                "wet_di": rb.pre_cab_metrics(wet, sr),
                                "amp_di": rb.pre_cab_metrics(rendered, render_sr, telemetry.get("ood_fraction")),
                            },
                            "telemetry": telemetry,
                        }
                    )

            # Audition renders for the two reference DI.
            if any(k in di.name for k in AUDITION_DI):
                di_short = "fast_riff" if "Fast Riff" in di.name else "riff_cs"
                for variant, source in (
                    ("bypass", x),
                    ("A1_loathe_clank", proto.process_pole_a(x, sr, variant_preset(proto.A1_LOATHE_CLANK, profile))),
                    ("A2_tight_boost", proto.process_pole_a(x, sr, variant_preset(proto.A2_MODERN_TIGHT_BOOST, profile))),
                ):
                    tag_a = f"aud_{family}_{di_short}_{variant}"
                    telemetry_a, error_a, amp_a = nam(source, tag_a)
                    if error_a:
                        continue
                    rendered_a, sr_a = sf.read(amp_a, always_2d=False)
                    wet_a = apply_ir(np.asarray(rendered_a, dtype=np.float64), ir)
                    write_wav(AUDITION / f"{di_short}__{FAMILY_LABEL[family]}__{variant}.wav", wet_a, sr_a)

    return cases, cache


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

    def get(variant, amp, di=None):
        return [
            c
            for c in ok_cases
            if c["variant"] == variant and c["amp"] == amp and (di is None or c["di"] == di)
        ]

    # 5150 Sub-Mud collapse.
    sub_rows = []
    sub_ok = True
    for c in ok_cases:
        if c["amp"] != "5150_6505":
            continue
        if c["variant"] in ("A1", "A2"):
            base = next(
                (b for b in ok_cases if b["di"] == c["di"] and b["amp"] == c["amp"] and b["variant"] == "baseline"),
                None,
            )
            if not base:
                sub_ok = False
                continue
            good = c["post"]["sub_mud_percent"] < 16.5 and c["post"]["sub_mud_percent"] < base["post"]["sub_mud_percent"]
            sub_ok = sub_ok and good
            sub_rows.append(
                {
                    "di": c["di"],
                    "variant": c["variant"],
                    "baseline": safe_round(base["post"]["sub_mud_percent"], 2),
                    "value": safe_round(c["post"]["sub_mud_percent"], 2),
                    "pass": good,
                }
            )
    gates.append(gate("sub_mud_5150", sub_ok, {"rows": sub_rows}))

    # Clank band growth.
    growth = []
    for c in ok_cases:
        if c["variant"] != "A1":
            continue
        base = next(
            (b for b in ok_cases if b["di"] == c["di"] and b["amp"] == c["amp"] and b["variant"] == "baseline"), None
        )
        if base:
            growth.append(c["post"]["clank_band_percent"] - base["post"]["clank_band_percent"])
    mean_growth = statistics.fmean(growth) if growth else 0.0
    per_amp = {}
    for amp in FAMILY_PROFILE:
        vals = []
        for c in ok_cases:
            if c["variant"] == "A1" and c["amp"] == amp:
                base = next(
                    (b for b in ok_cases if b["di"] == c["di"] and b["amp"] == amp and b["variant"] == "baseline"), None
                )
                if base:
                    vals.append(c["post"]["clank_band_percent"] - base["post"]["clank_band_percent"])
        per_amp[amp] = safe_round(statistics.fmean(vals), 2) if vals else None
    gates.append(
        gate(
            "clank_band_growth",
            mean_growth > 1.0 and all((v or 0) > 0 for v in per_amp.values()),
            {"mean_growth_pp": safe_round(mean_growth, 2), "per_amp_pp": per_amp},
        )
    )

    # Post-cab fizz remains controlled: the Presence/Clank ratio is the target
    # index ("clank without sand"), because the absolute fizz band scales with
    # the amp's own upper-mid character.
    fizz_rows = []
    fizz_ok = True
    for c in ok_cases:
        if c["variant"] != "A1":
            continue
        base = next(
            (b for b in ok_cases if b["di"] == c["di"] and b["amp"] == c["amp"] and b["variant"] == "baseline"), None
        )
        if not base:
            continue
        delta = c["post"]["post_cab_fizz_percent"] - base["post"]["post_cab_fizz_percent"]
        ratio = c["post"]["presence_clank_ratio"]
        ratio_delta = ratio - base["post"]["presence_clank_ratio"]
        good = (
            c["post"]["post_cab_fizz_percent"] < 12.0
            and delta < 6.0
            and ratio <= 0.20
            and ratio_delta <= 0.065
        )
        fizz_ok = fizz_ok and good
        fizz_rows.append(
            {
                "di": c["di"],
                "amp": c["amp"],
                "baseline": safe_round(base["post"]["post_cab_fizz_percent"], 3),
                "value": safe_round(c["post"]["post_cab_fizz_percent"], 3),
                "delta_pp": safe_round(delta, 3),
                "presence_clank_ratio": safe_round(ratio, 4),
                "ratio_delta": safe_round(ratio_delta, 4),
                "pass": good,
            }
        )
    gates.append(gate("post_cab_fizz_control", fizz_ok, {"rows": fizz_rows}))

    # Amp Interface convergence: matched profiles vs Flat, CV across amps.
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
            "presence_cv": statistics.fmean(v["presence_cv"] for v in per_di.values()) if per_di else 1.0,
            "per_di": per_di,
        }
    matched = conv.get("A1", {})
    flat = conv.get("A1_flat", {})
    conv_ok = (
        matched.get("centroid_cv", 1.0) < flat.get("centroid_cv", 1.0)
        and matched.get("clank_cv", 1.0) < flat.get("clank_cv", 1.0)
    )
    gates.append(gate("amp_interface_convergence", conv_ok, conv))

    # A3 stress finite and calibration override effect.
    a3 = [c for c in ok_cases if c["variant"] == "A3"]
    a3_finite = all((c["telemetry"].get("non_finite_count") == 0) for c in a3)
    max_ood = max((c["telemetry"].get("ood_fraction") or 0.0 for c in a3), default=0.0)
    gates.append(
        gate(
            "a3_extreme_push_finite",
            a3_finite,
            {"cases": len(a3), "max_ood_fraction": safe_round(max_ood, 4)},
        )
    )

    ovr = [c for c in ok_cases if c["variant"] == "A3_override18"]
    fallback = [c for c in a3 if c["amp"] == "Diezel"]
    override_ok = len(ovr) > 0 and all(c["telemetry"].get("non_finite_count") == 0 for c in ovr)
    ovr_table = []
    for o in ovr:
        f = next((c for c in fallback if c["di"] == o["di"]), None)
        row = {
            "di": o["di"],
            "fallback_ood": safe_round(f["telemetry"].get("ood_fraction") if f else None, 4),
            "override_ood": safe_round(o["telemetry"].get("ood_fraction"), 4),
            "effective_gain_in_db": safe_round(o["telemetry"].get("effective_gain_in_db"), 3),
        }
        if f and o["telemetry"].get("ood_fraction") is not None and f["telemetry"].get("ood_fraction") is not None:
            row["pass"] = o["telemetry"]["ood_fraction"] <= f["telemetry"]["ood_fraction"] + 1e-9
            override_ok = override_ok and row["pass"]
        ovr_table.append(row)
    gates.append(gate("diezel_override18", override_ok, {"rows": ovr_table}))
    return gates


def make_plots(selector: dict, ir_info: dict, cases: list, alias: dict, dehum: dict, out_dir: Path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fs = 48000
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. FR dashboard.
    fig, axs = plt.subplots(2, 2, figsize=(14, 9))
    ax = axs[0, 0]
    f, db = proto.stage0_source_fr(fs)
    ax.semilogx(f, db, "k--", label="Humbucker source")
    for voice, name in enumerate(proto.VOICE_NAMES):
        f, db = proto.stage0_fr(fs, voice)
        ax.semilogx(f, db, label=name)
    ax.axvline(2100, color="gray", ls=":", lw=1)
    ax.set_xlim(50, 20000)
    ax.set_ylim(-45, 10)
    ax.set_title("De-Humbucker RLC morph")
    ax.set_xlabel("Hz")
    ax.set_ylabel("dB")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[0, 1]
    for tight in (0.0, 50.0, 100.0):
        sos = proto.one_pole_hpf_sos(proto.pre_hpf_fc(proto.PoleAPreset(core_tight=tight)), fs)
        f, db = proto.filter_fr(sos, fs)
        ax.semilogx(f, db, label=f"Pre-HPF TIGHT {tight:.0f}%")
    f, db = proto.filter_fr(proto.peaking_sos(1700.0, 1.0, 12.0 * 0.55, fs), fs)
    ax.semilogx(f, db, label="Mid-Clank 55%")
    f, db = proto.filter_fr(proto._anti_fizz_sos(5800.0, fs), fs)
    ax.semilogx(f, db, label="Fizz LPF 5.8k")
    ax.set_xlim(50, 20000)
    ax.set_ylim(-40, 10)
    ax.set_title("CLANK tone stages")
    ax.set_xlabel("Hz")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[1, 0]
    for idx, profile in enumerate(proto.AMP_PROFILES):
        sos, trim = proto.amp_profile_sos(profile, fs)
        if len(sos):
            f, db = proto.filter_fr(sos, fs)
            db = db + trim
        else:
            f = np.fft.rfftfreq(65536, 1.0 / fs)
            db = np.zeros_like(f)
        ax.semilogx(f, db, label=profile.name)
    ax.set_xlim(50, 20000)
    ax.set_ylim(-12, 10)
    ax.set_title("Amp Interface profiles")
    ax.set_xlabel("Hz")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[1, 1]
    f = np.fft.rfftfreq(65536, 1.0 / fs)
    for voice, name in enumerate(proto.VOICE_NAMES):
        _, db = proto.stage0_fr(fs, voice)
        ax.plot(f, db, label=name)
    ax.set_xlim(1000, 6000)
    ax.set_ylim(-10, 10)
    ax.axvline(2100, color="gray", ls=":", lw=1)
    ax.axvspan(2600, 4300, color="orange", alpha=0.08)
    ax.set_title("De-Humbucker target resonance")
    ax.set_xlabel("Hz")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "clank_fr_and_dehum.png", dpi=120)
    plt.close(fig)

    # 2. Transfer + ASR.
    fig, axs = plt.subplots(1, 3, figsize=(18, 5))
    ax = axs[0]
    xx = np.linspace(-1.5, 1.5, 3001)
    for asym in (0.0, 35.0, 100.0):
        gp, gn, k = 5.5 * (1.0 + asym / 100.0), 5.5 * (1.0 - asym / 100.0), 0.45
        yy = proto._clipper_raw(xx, max(gp, 1e-4), max(gn, 1e-4), k)
        yy = yy - proto._clipper_raw(np.zeros_like(xx), max(gp, 1e-4), max(gn, 1e-4), k)
        ax.plot(xx, yy, label=f"asym {asym:.0f}%")
    ax.axhline(0, color="gray", lw=0.6)
    ax.axvline(0, color="gray", lw=0.6)
    ax.set_title("LED-like clipper (zero-point enforced)")
    ax.set_xlabel("input")
    ax.set_ylabel("output")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[1]
    x = proto._twotone_signal(fs)
    p = proto.PoleAPreset(core_clank=100.0, clank_asym=35.0, clank_knee=100.0, clank_sag=70.0, fizz_lpf_hz=5800.0)

    def run_variant(factor, adaa, lpf):
        pp = proto.PoleAPreset(**{**proto.asdict(p), "oversampling": factor})
        return proto.clank_oversampled(x, fs, pp, os_factor=factor, use_adaa=adaa, anti_fizz=lpf, bypass_tone=True)

    for label, y in (
        ("1x no ADAA", run_variant(1, False, False)),
        ("4x no ADAA", run_variant(4, False, False)),
        ("4x ADAA", run_variant(4, True, False)),
        ("4x ADAA + LPF", run_variant(4, True, True)),
    ):
        spectrum = np.abs(np.fft.rfft(y * np.hanning(len(y)))) + 1e-12
        freqs = np.fft.rfftfreq(len(y), 1.0 / fs)
        ax.semilogy(freqs, spectrum, label=label, lw=1)
    ax.set_xlim(0, 20000)
    ax.set_title("Two-tone spectrum (1 kHz / 1.1 kHz)")
    ax.set_xlabel("Hz")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[2]
    labels = ["1x", "4x", "4x+ADAA", "4x+ADAA+LPF"]
    keys = ["1x_no_adaa", "4x_no_adaa", "4x_adaa", "4x_adaa_lpf"]
    values = [alias[k]["ultra_hf_percent"] for k in keys]
    ax.bar(labels, values, color=["#888", "#666", "#444", "#b08d57"])
    ax.set_title("Ultra-HF > 8 kHz (%)")
    ax.set_ylabel("%")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "clank_transfer_and_asr.png", dpi=120)
    plt.close(fig)

    # 3. NAM dashboard.
    ok = [c for c in cases if c.get("status") == "OK"]
    amps = ["5150_6505", "Diezel", "Marshall"]
    variants = ["baseline", "A1", "A2"]
    metrics = [
        ("sub_mud_percent", "Sub-Mud <120 Hz (%)"),
        ("clank_band_percent", "Clank Band 1.0-3.2 kHz (%)"),
        ("post_cab_fizz_percent", "Post-Cab Fizz 3.8-6.8 kHz (%)"),
        ("roughness_vassilakis", "Vassilakis Roughness"),
        ("ood_fraction", "OOD fraction"),
    ]
    fig, axs = plt.subplots(2, 3, figsize=(18, 9))
    for idx, (key, title) in enumerate(metrics):
        ax = axs[idx // 3, idx % 3]
        width = 0.8 / 3
        for vi, variant in enumerate(variants):
            xs, ys = [], []
            for ai, amp in enumerate(amps):
                rows = [c for c in ok if c["amp"] == amp and c["variant"] == variant]
                if not rows:
                    continue
                val = statistics.fmean(c["post"].get(key) or 0.0 for c in rows)
                xs.append(ai + (vi - 1) * width)
                ys.append(val)
            ax.bar(xs, ys, width=width, label=variant)
        ax.set_xticks(range(len(amps)))
        ax.set_xticklabels([FAMILY_LABEL[a] for a in amps])
        ax.set_title(title)
        ax.grid(True, axis="y", alpha=0.3)
        ax.legend(fontsize=8)
    ax = axs[1, 2]
    ax.axis("off")
    lines = [
        f"post-IR trim: {rb.POST_IR_TRIM_DB:+.1f} dB",
        f"IR: {ir_info.get('basename', 'n/a')}",
        f"cases OK: {sum(1 for c in cases if c.get('status') == 'OK')}/{len(cases)}",
        "A1 = Loathe Clank, A2 = Modern Tight Boost",
    ]
    ax.text(0.02, 0.95, "\n".join(lines), va="top", fontsize=10, family="monospace")
    fig.tight_layout()
    fig.savefig(out_dir / "nam_comparison_2a.png", dpi=120)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description="TENEBRAE 2A validation")
    parser.add_argument("--out", default=str(PLOTS / "validation_iter_2a.json"))
    parser.add_argument("--skip-plots", action="store_true")
    parser.add_argument("--force", action="store_true", help="rebuild NAM renders instead of reusing work files")
    args = parser.parse_args()

    PLOTS.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    AUDITION.mkdir(parents=True, exist_ok=True)

    if not rb.CLI.exists():
        print(f"missing {rb.CLI}", file=sys.stderr)
        return 2

    gates = math_gates()
    alias = gates[2]["detail"]
    dehum = gates[3]["detail"]

    selector = rb.select_models()
    ir_info = rb.select_ir()
    ir = rb.load_ir(ROOT / ir_info["path"])

    di_files = []
    for key in rb.DI_KEYS:
        match = [p for p in sorted(rb.USER_DI.glob("*.wav")) if key in p.name]
        if match:
            di_files.append(match[0])

    cases, _ = run_nam_matrix(selector, ir, di_files, args)
    gates.extend(nam_gates(cases))
    twotone = twotone_probe(selector, ir)
    gates.append(
        gate(
            "twotone_precab",
            twotone.get("amp_di") is not None
            and twotone["amp_di"]["ood_fraction"] == 0
            and twotone["amp_di"]["ultra_hf_percent"]
            < (twotone["baseline_amp_di"]["ultra_hf_percent"] + 3.0)
            and twotone["wet_di"]["two_tone_asr_db"] < -40.0,
            twotone,
        )
    )

    if not args.skip_plots:
        make_plots(selector, ir_info, cases, alias, dehum, PLOTS)

    report = {
        "schema": "tenebrae.validation.2a",
        "generated_by": "src/scripts/validate_iter_2a.py",
        "post_ir_trim_db": rb.POST_IR_TRIM_DB,
        "selector": selector,
        "ir": ir_info,
        "gates": gates,
        "pass": all(g["pass"] for g in gates),
        "gate_count": len(gates),
        "gates_passed": sum(1 for g in gates if g["pass"]),
        "twotone_probe": twotone,
        "cases": cases,
        "cases_ok": sum(1 for c in cases if c.get("status") == "OK"),
        "cases_total": len(cases),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "pass": report["pass"],
                "gates_passed": report["gates_passed"],
                "gate_count": report["gate_count"],
                "cases_ok": report["cases_ok"],
                "cases_total": report["cases_total"],
                "out": str(out),
            }
        )
    )
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
