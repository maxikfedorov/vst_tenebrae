#!/usr/bin/env python3
"""Iteration 3A validation: Pole B prototype + CORE + RegisterBrain + NAM.

Every check is numeric and prints strict JSON. No image is ever loaded into the
model context; matplotlib only writes PNG dashboards for the Customer.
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

import proto_boil_register_3a as p3  # noqa: E402
import proto_clank_2a as proto  # noqa: E402
import reamp_bench as rb  # noqa: E402

BUILD = ROOT / "build_linux"
CLI = BUILD / "tenebrae_cli"
NAM = BUILD / "nam_reamp_cli"
OUT_DIR = ROOT / "docs" / "iterations" / "iter_3a"
PLOTS = OUT_DIR / "plots"
WORK = ROOT / "data" / "iter_3a" / "work"
AUDITION = ROOT / "data" / "iter_3a" / "audition"

FAMILY_PROFILE = {"5150_6505": 0, "Diezel": 1, "Marshall": 2}
FAMILY_LABEL = {"5150_6505": "5150", "Diezel": "Diezel", "Marshall": "Marshall"}
TARGET_KEYS = ["Fast Riff dop F", "Riff C# open strings", "Two Chords Play Open Strings", "High SOLO Open Strings"]
SYNTH = {
    "synth_ultralow": ROOT / "data" / "test_inputs" / "synth_ultralow_E1_48k.wav",
    "synth_riff": ROOT / "data" / "test_inputs" / "synth_riff_A1_48k.wav",
    "synth_chord": ROOT / "data" / "test_inputs" / "synth_chord_add9_48k.wav",
    "synth_lead": ROOT / "data" / "test_inputs" / "synth_lead_B4_48k.wav",
}


def gate(gate_id: str, passed: bool, detail) -> dict:
    return {"id": gate_id, "pass": bool(passed), "detail": detail}


def load_mono(path: Path, seconds: float | None = None):
    x, sr = sf.read(path, always_2d=False)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if seconds:
        x = x[: int(sr * seconds)]
    return x, sr


def write_wav(path: Path, x: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, np.asarray(x, dtype=np.float32), int(sr), subtype="FLOAT")


def active_median(values: np.ndarray, mask: np.ndarray) -> float:
    vals = np.asarray(values)[mask]
    return float(np.median(vals)) if len(vals) else 0.0


def preset_with_profile(preset: p3.PoleBPreset, profile: int) -> p3.PoleBPreset:
    pa = p3.proto.PoleAPreset(**{**p3.asdict(preset.pole_a), "amp_profile": int(profile)})
    return p3.PoleBPreset(preset.name, pa, p3.PoleBParams(**p3.asdict(preset.b)))


def di_files() -> dict:
    labels = {
        "Fast Riff dop F": "Fast Riff dop F",
        "Riff C# open strings": "Riff C#",
        "Two Chords Play Open Strings": "Two Chords",
        "High SOLO Open Strings": "High SOLO",
    }
    result = {}
    for key in TARGET_KEYS:
        matches = [p for p in sorted((ROOT / "user" / "gtr audio").glob("*.wav")) if key in p.name]
        if matches:
            result[labels[key]] = matches[0]
    return result


# ---------------------------------------------------------------------------
# Probes
# ---------------------------------------------------------------------------


def prototype_gate() -> dict:
    ok = len(p3.PRESETS) == 4 and hasattr(p3, "process_chain")
    return gate("prototype_modules", ok, {"presets": sorted(p3.PRESETS), "modes": p3.FUZZ_NAMES})


def silence_gate() -> dict:
    data = p3.silence_probe()
    return gate("silence_zero_point", data["pass"], data)


def phase_gate() -> dict:
    data = p3.phase_probe()
    return gate("phase_comb_core_boil", data["pass"], data)


def sub_gate() -> dict:
    data = p3.sub_guard_probe()
    return gate("sub_blocking_guard", data["pass"], data)


def fold_gate() -> dict:
    data = p3.fold_compare()
    ok = data["pass"] and data["winner"] in ("lockhart", "sine") and data[data["winner"]]["asr_db"] < -60.0
    return gate("fold_head_to_head", ok, data)


def stack_gate() -> dict:
    data = p3.stack_order_probe()
    return gate("stack_order_balance", data["pass"], data)


# ---------------------------------------------------------------------------
# RegisterBrain audit
# ---------------------------------------------------------------------------


def register_classification(features_cache: dict) -> dict:
    rows = {}
    for key, path in list(SYNTH.items()) + [(k, v) for k, v in di_files().items()]:
        x, sr = load_mono(path, 12.0)
        feats = p3.analyze_register(x, sr)
        features_cache[str(path)] = feats
        weights = p3.register_weights(feats, p3.PoleBParams())
        mask = feats["energy_db"] > (np.max(feats["energy_db"]) - 12.0)
        rows[key] = {
            "f0_hz": round(active_median(weights["f0"], mask), 2),
            "aperiodicity": round(active_median(feats["aperiodicity"], mask), 3),
            "onset_rate": round(feats["onset_rate"], 2),
            "w_sub": round(active_median(weights["w_sub"], mask), 3),
            "w_riff": round(active_median(weights["w_riff"], mask), 3),
            "w_chord": round(active_median(weights["w_chord"], mask), 3),
            "w_lead": round(active_median(weights["w_lead"], mask), 3),
        }
    ok = True
    checks = {}
    for key in ("Fast Riff dop F", "Riff C#"):
        if key in rows:
            w = rows[key]
            good = max(w["w_sub"], w["w_riff"]) >= max(w["w_chord"], w["w_lead"])
            checks[key] = good
            ok = ok and good
    if "Two Chords" in rows and "High SOLO" in rows:
        two, solo = rows["Two Chords"], rows["High SOLO"]
        good = (two["w_chord"] - solo["w_chord"]) >= 0.25 and two["w_chord"] > max(two["w_sub"], two["w_lead"])
        checks["two_chords_delta"] = round(two["w_chord"] - solo["w_chord"], 3)
        checks["two_chords_chord_dominant"] = good
        ok = ok and good
    if "High SOLO" in rows:
        good = rows["High SOLO"]["w_lead"] >= max(rows["High SOLO"][k] for k in ("w_sub", "w_riff", "w_chord"))
        checks["high_solo_lead_dominant"] = good
        ok = ok and good
    if "synth_chord" in rows and "synth_lead" in rows:
        good = (rows["synth_chord"]["w_chord"] - rows["synth_lead"]["w_chord"]) >= 0.25
        checks["synth_chord_delta"] = round(rows["synth_chord"]["w_chord"] - rows["synth_lead"]["w_chord"], 3)
        checks["synth_chord_chord_priority"] = good
        ok = ok and good and rows["synth_chord"]["w_chord"] >= max(
            rows["synth_chord"][k] for k in ("w_sub", "w_riff", "w_lead")
        )
    if "synth_lead" in rows:
        good = rows["synth_lead"]["w_lead"] >= max(rows["synth_lead"][k] for k in ("w_sub", "w_riff", "w_chord"))
        checks["synth_lead_dominant"] = good
        ok = ok and good
    return {"pass": ok, "checks": checks, "rows": rows}


def pick_blanking() -> dict:
    fs = 48000
    n = fs * 2
    t = np.arange(n) / fs
    base = 0.25 * np.sin(2 * math.pi * 55.0 * t) * np.minimum(1.0, t / 0.02)
    click = np.zeros(n)
    start = int(0.5 * fs)
    length = int(0.004 * fs)
    click[start:start + length] = 1.5 * np.random.default_rng(1).uniform(-1.0, 1.0, length)
    results = {}
    for label, sig in (("no_click", base), ("with_click", base + click)):
        feats = p3.analyze_register(sig, fs)
        for blank in (0.0, 6.0):
            w = p3.register_weights(feats, p3.PoleBParams(reg_blank_ms=blank))
            i0 = int(0.5 / feats["hop_s"])
            i1 = i0 + 8
            key = f"{label}_blank{int(blank)}"
            results[key] = {
                "w_chord_max": round(float(np.max(w["w_chord"][i0:i1])), 3),
                "w_lead_max": round(float(np.max(w["w_lead"][i0:i1])), 3),
            }
    ok = (results["with_click_blank6"]["w_chord_max"] < results["with_click_blank0"]["w_chord_max"]
          and results["with_click_blank6"]["w_lead_max"] < results["with_click_blank0"]["w_lead_max"]
          and results["with_click_blank6"]["w_chord_max"] - results["no_click_blank6"]["w_chord_max"] <= 0.12
          and results["with_click_blank6"]["w_lead_max"] - results["no_click_blank6"]["w_lead_max"] <= 0.12)
    return {"pass": ok, "cases": results}


def musical_effect(features_cache: dict) -> dict:
    files = di_files()
    # Two Chords: CHORD must reduce grey IMD mush and keep CORE readable.
    x, sr = load_mono(files["Two Chords"], 6.0)
    feats = features_cache.get(str(files["Two Chords"])) or p3.analyze_register(x, sr)
    segment = slice(int(0.2 * sr), int(3.4 * sr))
    chord = {}
    for mode, name in ((0, "RAW"), (1, "SMART"), (2, "CHORD")):
        y = p3.process_chain(x, sr, p3.PRESETS["B4"], register_mode=mode, features=feats)
        m = rb.spectral_metrics(y[segment], sr)
        chord[name] = {
            "roughness": round(rb.roughness(y[segment], sr), 4),
            "clank_band_percent": round(m["clank_band_percent"], 3),
            "centroid_hz": round(m["spectral_centroid_hz"], 1),
        }
    chord_ok = (
        chord["CHORD"]["roughness"] <= chord["RAW"]["roughness"] - 0.004
        and chord["CHORD"]["clank_band_percent"] <= chord["RAW"]["clank_band_percent"] + 0.5
        and chord["CHORD"]["centroid_hz"] <= chord["RAW"]["centroid_hz"] + 5.0
    )

    # High SOLO: SMART removes the 2.5-4.5 kHz needle.
    x, sr = load_mono(files["High SOLO"], 8.0)
    feats = features_cache.get(str(files["High SOLO"])) or p3.analyze_register(x, sr)
    solo = {}
    for mode, name in ((0, "RAW"), (1, "SMART")):
        y = p3.process_chain(x, sr, p3.PRESETS["B1"], register_mode=mode, features=feats)
        solo[name] = {"hf_2500_4500_pct": round(rb.band_energy(y, sr, 2500.0, 4500.0) * 100.0, 3)}
    hf_reduction = (solo["RAW"]["hf_2500_4500_pct"] - solo["SMART"]["hf_2500_4500_pct"]) / max(
        solo["RAW"]["hf_2500_4500_pct"], 1e-9
    )
    solo_ok = hf_reduction >= 0.15

    # Sustained synthetic lead: SMART starve release must smooth the sputter.
    x, sr = load_mono(SYNTH["synth_lead"], 8.0)
    feats = p3.analyze_register(x, sr)
    lead = {}
    for mode, name in ((0, "RAW"), (1, "SMART")):
        y = p3.process_chain(x, sr, p3.PRESETS["B1"], register_mode=mode, features=feats)
        hop = int(0.01 * sr)
        e = np.array([np.sqrt(np.mean(y[i:i + hop] ** 2)) for i in range(0, len(y) - hop, hop)])
        edb = 20.0 * np.log10(e + 1e-12)[int(0.3 * 100):]
        lead[name] = {"rms_std_db": round(float(edb.std()), 3),
                      "hf_2500_4500_pct": round(rb.band_energy(y, sr, 2500.0, 4500.0) * 100.0, 3)}
    lead_ok = (lead["SMART"]["rms_std_db"] <= lead["RAW"]["rms_std_db"] * 0.70
               and lead["SMART"]["hf_2500_4500_pct"] < lead["RAW"]["hf_2500_4500_pct"])
    return {
        "pass": chord_ok and solo_ok and lead_ok,
        "two_chords": chord,
        "high_solo": {"modes": solo, "hf_reduction": round(hf_reduction, 4), "pass": solo_ok},
        "sustain": {"modes": lead, "pass": lead_ok},
    }


# ---------------------------------------------------------------------------
# NAM matrix
# ---------------------------------------------------------------------------


def apply_ir(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    wet = signal.fftconvolve(x, ir, mode="full")[: len(x)]
    return wet * (10.0 ** (rb.POST_IR_TRIM_DB / 20.0))


def nam_run(model: Path, source: Path, tag: str):
    out = WORK / f"{tag}_amp.wav"
    tel = WORK / f"{tag}_amp.json"
    if out.exists() and tel.exists():
        return json.loads(tel.read_text(encoding="utf-8")), None, out
    telemetry, error = rb.run_cli(model, source, out, tel)
    return telemetry, error, out


def process_preset(x: np.ndarray, sr: int, preset: p3.PoleBPreset, profile: int,
                   mode: int | None, features: dict) -> np.ndarray:
    return p3.process_chain(x, sr, preset_with_profile(preset, profile), register_mode=mode, features=features)


def run_nam_matrix(selector: dict, ir: np.ndarray, features_cache: dict) -> tuple[list, dict]:
    cases = []
    wet_cache = {}
    for key, path in di_files().items():
        x, sr = load_mono(path)
        feats = features_cache.get(str(path))
        if feats is None:
            feats = p3.analyze_register(proto.stage0(x, sr, p3.B1_BUBBLING.pole_a), sr)
            features_cache[str(path)] = feats
        short = key.split(" ")[0].lower()
        for family, info in selector["families"].items():
            if info["status"] != "OK":
                continue
            model = ROOT / info["path"]
            profile = FAMILY_PROFILE[family]
            # Baseline.
            telemetry, err, amp_out = nam_run(model, path, f"baseline_{family}_{short}")
            if err:
                cases.append({"di": key, "amp": family, "variant": "baseline", "status": "FAIL", "reason": err})
            else:
                rendered, rsr = load_mono(amp_out)
                cases.append({
                    "di": key, "amp": family, "amp_label": FAMILY_LABEL[family],
                    "variant": "baseline", "status": "OK",
                    "post": rb.post_cab_metrics(apply_ir(rendered, ir), rsr, telemetry),
                    "telemetry": telemetry,
                })
            for variant in ("B1", "B2", "B3", "B4"):
                tag = f"{variant}_{family}_{short}"
                wet_path = WORK / f"{tag}_wet.wav"
                if not wet_path.exists():
                    y = process_preset(x, sr, p3.PRESETS[variant], profile, None, feats)
                    write_wav(wet_path, y, sr)
                wet_cache[(short, family, variant)] = wet_path
                wet, _ = load_mono(wet_path)
                telemetry, err, amp_out = nam_run(model, wet_path, tag)
                if err:
                    cases.append({"di": key, "amp": family, "variant": variant, "status": "FAIL", "reason": err})
                    continue
                rendered, rsr = load_mono(amp_out)
                cases.append({
                    "di": key, "amp": family, "amp_label": FAMILY_LABEL[family],
                    "variant": variant, "status": "OK",
                    "post": rb.post_cab_metrics(apply_ir(rendered, ir), rsr, telemetry),
                    "pre": {"wet": rb.pre_cab_metrics(wet, sr),
                            "amp": rb.pre_cab_metrics(rendered, rsr, telemetry.get("ood_fraction"))},
                    "telemetry": telemetry,
                    "wet_path": str(wet_path.relative_to(ROOT)),
                })
    return cases, wet_cache


def nam_gates(cases: list, wet_cache: dict) -> list:
    gates = []
    ok_cases = [c for c in cases if c["status"] == "OK"]
    gates.append(gate("nam_matrix_complete", len(ok_cases) == 60 and len(cases) == 60,
                      {"ok": len(ok_cases), "total": len(cases)}))
    non_finite = sum(int(c["telemetry"].get("non_finite_count") or 0) for c in ok_cases)
    max_ood = max((c["telemetry"].get("ood_fraction") or 0.0 for c in ok_cases), default=0.0)
    gates.append(gate("nam_finite_ood", non_finite == 0 and max_ood <= 0.15,
                      {"non_finite": non_finite, "max_ood": round(max_ood, 4)}))

    # Modes must differ audibly in the pre-amp domain.
    diffs = {}
    for short in {k[0] for k in wet_cache}:
        for family in FAMILY_PROFILE:
            variants = [v for (s, f, v) in wet_cache if s == short and f == family]
            if len(variants) < 4:
                continue
            arrays = {v: load_mono(wet_cache[(short, family, v)])[0] for v in variants}
            n = min(len(a) for a in arrays.values())
            for a, b in (("B1", "B2"), ("B1", "B3"), ("B2", "B3"), ("B3", "B4")):
                diffs[f"{short}_{family}_{a}v{b}"] = round(float(np.max(np.abs(arrays[a][:n] - arrays[b][:n]))), 4)
    distinct = all(v > 1e-2 for v in diffs.values())
    gates.append(gate("nam_modes_distinct", distinct, {"max_abs_diff": diffs}))

    rms = {}
    for short in {k[0] for k in wet_cache}:
        for family in FAMILY_PROFILE:
            vals = []
            for variant in ("B1", "B2", "B3", "B4"):
                path = wet_cache.get((short, family, variant))
                if path is None:
                    continue
                y, _ = load_mono(path)
                vals.append(20.0 * math.log10(max(float(np.sqrt(np.mean(y * y))), 1e-12)))
            if vals:
                rms[f"{short}_{family}"] = round(max(vals) - min(vals), 2)
    balance = all(v <= 6.0 for v in rms.values())
    gates.append(gate("nam_preset_loudness", balance, {"rms_spread_db": rms, "limit_db": 6.0}))

    sub_guard = {}
    for (short, family, variant), path in wet_cache.items():
        if variant != "B2":
            continue
        y, sr = load_mono(path)
        sub_guard[f"{short}_{family}"] = round(rb.band_energy(y, sr, 0.0, 35.0) * 100.0, 4)
    sub_ok = all(v < 2.0 for v in sub_guard.values())
    gates.append(gate("nam_sub_guard_b2", sub_ok, {"energy_below_35_pct": sub_guard}))
    return gates


# ---------------------------------------------------------------------------
# Audition + plots
# ---------------------------------------------------------------------------


def make_audition(selector: dict, ir: np.ndarray, features_cache: dict, wet_cache: dict) -> list:
    produced = []
    files = di_files()
    info = selector["families"]["5150_6505"]
    if info["status"] != "OK":
        return produced
    model = ROOT / info["path"]

    def emit(tag: str, wet_path: Path, dest_name: str):
        out = WORK / f"aud_{tag}_amp.wav"
        tel = WORK / f"aud_{tag}_amp.json"
        telemetry, err, amp_out = nam_run(model, wet_path, f"aud_{tag}")
        if err:
            return
        rendered, rsr = load_mono(amp_out)
        dest = AUDITION / dest_name
        write_wav(dest, apply_ir(rendered, ir), rsr)
        produced.append(str(dest.relative_to(ROOT)))

    # B1 CORE 0% vs 45% on Fast Riff.
    x, sr = load_mono(files["Fast Riff dop F"], 10.0)
    feats = features_cache[str(files["Fast Riff dop F"])]
    base = p3.PRESETS["B1"]
    for core in (0.0, 45.0):
        b = p3.PoleBParams(**{**p3.asdict(base.b), "core_core": core})
        preset = p3.PoleBPreset(base.name, base.pole_a, b)
        y = process_preset(x, sr, preset, 0, None, feats)
        wet = WORK / f"aud_b1_core{int(core)}.wav"
        write_wav(wet, y, sr)
        emit(f"b1_core{int(core)}", wet, f"B1_fast_riff_core{int(core)}__5150.wav")

    # B2 on Drop F and Riff C#.
    for label, key in (("drop_f", "Fast Riff dop F"), ("riff_cs", "Riff C#")):
        y = process_preset(*load_mono(files[key], 10.0), p3.PRESETS["B2"], 0, None,
                           features_cache[str(files[key])])
        wet = WORK / f"aud_b2_{label}.wav"
        write_wav(wet, y, load_mono(files[key], 10.0)[1])
        emit(f"b2_{label}", wet, f"B2_{label}__5150.wav")

    # B3 Lockhart vs Bounded Sine on Riff C#.
    x, sr = load_mono(files["Riff C#"], 10.0)
    feats = features_cache[str(files["Riff C#"])]
    for kind in ("lockhart", "sine"):
        b = p3.PoleBParams(**{**p3.asdict(p3.PRESETS["B3"].b), "fold_kind": kind})
        preset = p3.PoleBPreset("B3", p3.PRESETS["B3"].pole_a, b)
        y = process_preset(x, sr, preset, 0, None, feats)
        wet = WORK / f"aud_b3_{kind}.wav"
        write_wav(wet, y, sr)
        emit(f"b3_{kind}", wet, f"B3_riff_cs_{kind}__5150.wav")

    # B4 RAW / SMART / CHORD on Two Chords and High SOLO.
    for label, key in (("two_chords", "Two Chords"), ("high_solo", "High SOLO")):
        x, sr = load_mono(files[key], 10.0)
        feats = features_cache[str(files[key])]
        for mode, reg in ((0, "raw"), (1, "smart"), (2, "chord")):
            y = process_preset(x, sr, p3.PRESETS["B4"], 0, mode, feats)
            wet = WORK / f"aud_b4_{label}_{reg}.wav"
            write_wav(wet, y, sr)
            emit(f"b4_{label}_{reg}", wet, f"B4_{label}_{reg}__5150.wav")
    return produced


def make_plots(register: dict, sub: dict, fold: dict, cases: list) -> list:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    PLOTS.mkdir(parents=True, exist_ok=True)
    paths = []

    # 1. BOIL/SUB/FOLD physics.
    fs = 48000
    t = np.arange(int(1.5 * fs)) / fs
    note = 0.6 * np.sin(2 * math.pi * 55.0 * t) * np.exp(-t / 0.45)
    params = p3.PoleBParams(core_boil=80.0, core_weight=70.0, starve_volt=55.0, sputter_gate=60.0)
    rail, gate_env = p3._rail_and_gate(note, fs, params, True, 1.0, 0.0)
    fig, axs = plt.subplots(1, 3, figsize=(18, 5))
    axs[0].plot(t, note, label="input")
    axs[0].plot(t, rail, label="V_rail", lw=2)
    axs[0].plot(t, gate_env, label="sputter gate")
    axs[0].set_title("Starved rail + sputter gate on a decaying note")
    axs[0].set_xlabel("s")
    axs[0].legend(fontsize=8)
    axs[0].grid(alpha=0.3)

    for name in ("synth_ultralow_E1_48k.wav", "synth_riff_A1_48k.wav"):
        x, sr = load_mono(ROOT / "data" / "test_inputs" / name, 4.0)
        y = p3.process_chain(x, sr, p3.PRESETS["B2"])
        f = np.fft.rfftfreq(len(y), 1.0 / sr)
        p = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
        axs[1].semilogx(f, 10 * np.log10(p + 1e-20), label=name.replace("_48k.wav", ""), alpha=0.8)
    axs[1].axvline(35.0, color="red", ls="--", label="35 Hz guard")
    axs[1].set_xlim(20, 500)
    axs[1].set_title("SUB output spectrum and <35 Hz guard")
    axs[1].legend(fontsize=8)
    axs[1].grid(True, which="both", alpha=0.3)

    labels = ["Lockhart", "Bounded sine"]
    asr = [fold["lockhart"]["asr_db"], fold["sine"]["asr_db"]]
    axs[2].bar(labels, asr)
    axs[2].set_title("FOLD two-tone ASR (lower is better)")
    axs[2].set_ylabel("dB")
    for i, v in enumerate(asr):
        axs[2].annotate(f"{v:.1f}", (i, v), ha="center", va="bottom", fontsize=9)
    axs[2].grid(axis="y", alpha=0.3)
    p = PLOTS / "boil_sub_fold_physics_3a.png"
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    paths.append(str(p.relative_to(ROOT)))

    # 2. Register trajectories.
    fig, axs = plt.subplots(2, 2, figsize=(16, 9))
    for ax, key in zip(axs.ravel(), ["Fast Riff dop F", "Riff C#", "Two Chords", "High SOLO"]):
        path = di_files().get(key)
        if path is None:
            continue
        x, sr = load_mono(path, 8.0)
        feats = p3.analyze_register(x, sr)
        w = p3.register_weights(feats, p3.PoleBParams())
        tt = feats["times_s"]
        ax.plot(tt, w["w_sub"], label="w_sub")
        ax.plot(tt, w["w_riff"], label="w_riff")
        ax.plot(tt, w["w_chord"], label="w_chord")
        ax.plot(tt, w["w_lead"], label="w_lead")
        ax.plot(tt, w["periodicity"], "k:", lw=1, label="periodicity")
        ax.set_title(key)
        ax.set_xlabel("s")
        ax.set_ylim(-0.05, 1.05)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7)
    p = PLOTS / "register_brain_trajectories_3a.png"
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    paths.append(str(p.relative_to(ROOT)))

    # 3. NAM Pole B comparison.
    ok = [c for c in cases if c["status"] == "OK"]
    amps = ["5150_6505", "Diezel", "Marshall"]
    variants = ["baseline", "B1", "B2", "B3", "B4"]
    metrics = ["sub_mud_percent", "clank_band_percent", "roughness_vassilakis"]
    fig, axs = plt.subplots(1, 3, figsize=(18, 5))
    for ax, metric in zip(axs, metrics):
        width = 0.16
        for i, var in enumerate(variants):
            vals = []
            for amp in amps:
                rows = [c["post"][metric] for c in ok if c["amp"] == amp and c["variant"] == var]
                vals.append(statistics.fmean(rows) if rows else 0.0)
            ax.bar(np.arange(len(amps)) + (i - 2) * width, vals, width, label=var)
        ax.set_xticks(np.arange(len(amps)))
        ax.set_xticklabels([FAMILY_LABEL[a] for a in amps])
        ax.set_title(metric)
        ax.grid(axis="y", alpha=0.3)
        ax.legend(fontsize=7)
    p = PLOTS / "nam_pole_b_comparison_3a.png"
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    paths.append(str(p.relative_to(ROOT)))
    return paths


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="TENEBRAE 3A validation")
    parser.add_argument("--skip-nam", action="store_true")
    parser.add_argument("--out", default=str(PLOTS / "validation_iter_3a.json"))
    args = parser.parse_args()

    import shutil

    PLOTS.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    AUDITION.mkdir(parents=True, exist_ok=True)

    features_cache: dict = {}
    gates = [prototype_gate(), silence_gate(), phase_gate(), sub_gate(), fold_gate(), stack_gate()]
    register = register_classification(features_cache)
    gates.append(gate("register_classification", register["pass"], register))
    pick = pick_blanking()
    gates.append(gate("pick_transient_blanking", pick["pass"], pick))
    musical = musical_effect(features_cache)
    gates.append(gate("musical_effect_proof", musical["pass"], musical))

    cases: list = []
    audition: list = []
    wet_cache: dict = {}
    if not args.skip_nam:
        selector = rb.select_models()
        ir_info = rb.select_ir()
        ir = rb.load_ir(ROOT / ir_info["path"])
        cases, wet_cache = run_nam_matrix(selector, ir, features_cache)
        gates.extend(nam_gates(cases, wet_cache))
        audition = make_audition(selector, ir, features_cache, wet_cache)

    plots = make_plots(register, p3.sub_guard_probe(), p3.fold_compare(), cases)
    report = {
        "schema": "tenebrae.validation.3a",
        "generated_by": "src/scripts/validate_iter_3a.py",
        "phase": "A",
        "post_ir_trim_db": rb.POST_IR_TRIM_DB,
        "gates": gates,
        "pass": all(g["pass"] for g in gates),
        "gate_count": len(gates),
        "gates_passed": sum(1 for g in gates if g["pass"]),
        "register": register,
        "musical_effect": musical,
        "cases": cases,
        "audition": audition,
        "plots": plots,
        "production_cpp_touched": False,
    }
    out = Path(args.out)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"pass": report["pass"], "gates_passed": report["gates_passed"],
                      "gate_count": report["gate_count"], "cases": len(cases), "out": str(out)}))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
