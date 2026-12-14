#!/usr/bin/env python3
"""Iteration 3C validation: single HIIR domain + smoothed Pole B + NAM + JCM800.

All checks are numeric; PNG files are only dashboards for the Customer.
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

import reamp_bench as rb  # noqa: E402

BUILD = ROOT / "build_linux"
CLI = BUILD / "tenebrae_cli"
NAM = BUILD / "nam_reamp_cli"
OUT_DIR = ROOT / "docs" / "iterations" / "iter_3c"
PLOTS = OUT_DIR / "plots"
WORK = ROOT / "data" / "iter_3c" / "work"
AUDITION = ROOT / "data" / "iter_3c" / "audition"

FAMILY_PROFILE = {"5150_6505": 0, "Diezel": 1, "Marshall": 2, "JCM800": 2}
FAMILY_LABEL = {"5150_6505": "5150", "Diezel": "Diezel", "Marshall": "Marshall", "JCM800": "JCM800"}
TARGET_KEYS = ["Fast Riff dop F", "Riff C# open strings", "Two Chords Play Open Strings", "High SOLO Open Strings"]
LABELS = {
    "Fast Riff dop F": "Fast Riff dop F",
    "Riff C# open strings": "Riff C#",
    "Two Chords Play Open Strings": "Two Chords",
    "High SOLO Open Strings": "High SOLO",
}
SYNTH = {
    "synth_ultralow": ROOT / "data" / "test_inputs" / "synth_ultralow_E1_48k.wav",
    "synth_riff": ROOT / "data" / "test_inputs" / "synth_riff_A1_48k.wav",
    "synth_chord": ROOT / "data" / "test_inputs" / "synth_chord_add9_48k.wav",
    "synth_lead": ROOT / "data" / "test_inputs" / "synth_lead_B4_48k.wav",
}
VARIANTS = ["baseline", "A1", "B1", "B1b", "B2", "B3", "B4"]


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


def load_mono(path: Path, seconds: float | None = None):
    x, sr = sf.read(path, always_2d=False)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if seconds:
        x = x[: int(seconds * sr)]
    return x, sr


def write_wav(path: Path, x: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, np.asarray(x, dtype=np.float32), int(sr), subtype="FLOAT")


def di_files() -> dict:
    result = {}
    for key in TARGET_KEYS:
        matches = [p for p in sorted((ROOT / "user" / "gtr audio").glob("*.wav")) if key in p.name]
        if matches:
            result[LABELS[key]] = matches[0]
    return result


def apply_ir(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    wet = signal.fftconvolve(x, ir, mode="full")[: len(x)]
    return wet * (10.0 ** (rb.POST_IR_TRIM_DB / 20.0))


def render_cli(di: Path, preset: str, tag: str, params: list[str] | None = None) -> Path:
    out = WORK / "wet" / f"{tag}.wav"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [CLI, "--in", di, "--out", out, "--preset", preset]
    for p in params or []:
        cmd += ["--param", p]
    proc = run(cmd)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip())
    return out


def nam_run(model: Path, source: Path, tag: str):
    out = WORK / "nam" / f"{tag}_amp.wav"
    tel = WORK / "nam" / f"{tag}_amp.json"
    if out.exists() and tel.exists():
        return json.loads(tel.read_text(encoding="utf-8")), None, out
    out.parent.mkdir(parents=True, exist_ok=True)
    telemetry, error = rb.run_cli(model, source, out, tel)
    return telemetry, error, out


# ---------------------------------------------------------------------------
# Core gates
# ---------------------------------------------------------------------------


def artifacts_gate() -> dict:
    return gate("native_build_artifacts", CLI.exists() and NAM.exists(),
                {"tenebrae_cli": CLI.exists(), "nam_reamp_cli": NAM.exists()})


def null_gate() -> dict:
    files = sorted((ROOT / "data" / "test_inputs").glob("synth_*.wav"))
    for path in di_files().values():
        files.append(path)
    rows = []
    ok = True
    for path in files:
        data, error = run_json([CLI, "--null-test", "--in", path])
        good = error is None and data.get("pass") is True and data.get("max_abs_diff") == 0.0
        ok = ok and good
        rows.append({"file": path.name, "pass": good,
                     "max_abs_diff": None if data is None else data.get("max_abs_diff")})
    return gate("null_test", ok, {"cases": rows})


def phase_gate() -> dict:
    data, error = run_json([CLI, "--hiir-phase-test"])
    if error:
        return gate("phase_comb", False, error)
    return gate("phase_comb", bool(data.get("pass")), data)


def boil_sub_fold_gate() -> tuple[dict, dict]:
    data, error = run_json([CLI, "--boil-sub-fold-test",
                            "--in", ROOT / "data" / "test_inputs" / "synth_ultralow_E1_48k.wav",
                            "--in2", ROOT / "data" / "test_inputs" / "synth_twotone_asr_48k.wav"])
    if error:
        return gate("boil_sub_fold_physics", False, error), {}
    sub_ok = float(data["sub_below_35_pct"]) < 0.5
    fold_ok = float(data["fold_asr_db"]) <= -55.0 and float(data["fold_ultra_hf_pct"]) < 0.08
    silence_ok = float(data["silence_peak_dbfs"]) < -120.0
    ok = sub_ok and fold_ok and silence_ok
    detail = {"cli": data, "sub_guard_pass": sub_ok, "fold_pass": fold_ok, "silence_pass": silence_ok}
    return gate("boil_sub_fold_physics", ok, detail), data


def sub_live_gate() -> dict:
    rows = {}
    ok = True
    for label, path in di_files().items():
        if label not in ("Riff C#", "Fast Riff dop F"):
            continue
        wet = render_cli(path, "B2", f"subguard_{label.replace(' ', '_')}")
        x, sr = load_mono(wet)
        pct = rb.band_energy(x, sr, 0.0, 35.0) * 100.0
        rows[label] = {"below_35_pct": round(pct, 5), "pass": pct < 0.5}
        ok = ok and pct < 0.5
    # Honest sub-octave presence above 65 Hz.
    wet = render_cli(ROOT / "data" / "test_inputs" / "synth_riff_A1_48k.wav", "B2", "subguard_synth_riff")
    x, sr = load_mono(wet)
    sub_pct = rb.band_energy(x, sr, 30.0, 60.0) * 100.0
    rows["synth_riff_sub_30_60_pct"] = round(sub_pct, 3)
    ok = ok and sub_pct > 2.0
    return gate("sub_blocking_guard_cpp", ok, rows)


def distinctness_gate() -> tuple[dict, dict]:
    path = di_files()["Fast Riff dop F"]
    rows = {}
    ok = True
    for preset in ("A1", "B1", "B2", "B3"):
        wet = render_cli(path, preset, f"distinct_{preset}")
        x, sr = load_mono(wet)
        peak = 20.0 * math.log10(max(float(np.max(np.abs(x))), 1e-12))
        rms = 20.0 * math.log10(max(float(np.sqrt(np.mean(x * x))), 1e-12))
        m = rb.spectral_metrics(x, sr)
        rows[preset] = {"crest_db": round(peak - rms, 3), "centroid_hz": round(m["spectral_centroid_hz"], 1),
                        "rms_dbfs": round(rms, 2)}
    a1 = rows["A1"]
    b1 = rows["B1"]
    b2 = rows["B2"]
    b3 = rows["B3"]
    # Distinctness: BOIL must flatten/sustain (crest) or move the spectrum hard;
    # SUB must be a low-mid wall; FOLD must crush the crest.
    ok = ((a1["crest_db"] - b1["crest_db"] >= 1.5 or abs(a1["centroid_hz"] - b1["centroid_hz"]) > 200.0)
          and abs(a1["centroid_hz"] - b2["centroid_hz"]) > 200.0
          and a1["crest_db"] - b3["crest_db"] >= 2.0)
    # Pairwise waveform distance.
    arrays = {}
    n = None
    for preset in ("A1", "B1", "B2", "B3"):
        arrays[preset], _ = load_mono(render_cli(path, preset, f"distinct_{preset}"))
        n = len(arrays[preset]) if n is None else min(n, len(arrays[preset]))
    for a, b in (("A1", "B1"), ("A1", "B2"), ("A1", "B3"), ("B1", "B2"), ("B2", "B3")):
        diff = float(np.max(np.abs(arrays[a][:n] - arrays[b][:n])))
        rows[f"diff_{a}_{b}"] = round(diff, 4)
        ok = ok and diff > 1e-2
    return gate("pole_b_vs_a1_distinctness", ok, rows), rows


def register_gate() -> dict:
    rows = {}
    ok = True
    for label, path in list(SYNTH.items()) + [(k, v) for k, v in di_files().items()]:
        data, error = run_json([CLI, "--register-classify", "--in", path])
        if error:
            ok = False
            rows[label] = {"error": error}
            continue
        rows[label] = {k: round(float(data[k]), 4) for k in
                       ("w_sub", "w_riff", "w_chord", "w_lead", "f0_hz", "aperiodicity", "onset_rate")}
    def dom(row):
        return max(("w_sub", "w_riff", "w_chord", "w_lead"), key=lambda k: row[k])
    checks = {}
    for key in ("Fast Riff dop F", "Riff C#"):
        good = dom(rows[key]) in ("w_sub", "w_riff")
        checks[key] = good
        ok = ok and good
    good = dom(rows["Two Chords"]) == "w_chord" and rows["Two Chords"]["w_chord"] - rows["High SOLO"]["w_chord"] >= 0.25
    checks["two_chords"] = good
    ok = ok and good
    good = dom(rows["High SOLO"]) == "w_lead"
    checks["high_solo"] = good
    ok = ok and good
    good = dom(rows["synth_chord"]) == "w_chord" and rows["synth_chord"]["w_chord"] - rows["synth_lead"]["w_chord"] >= 0.25
    checks["synth_chord"] = good
    ok = ok and good
    good = dom(rows["synth_lead"]) == "w_lead"
    checks["synth_lead"] = good
    ok = ok and good
    return gate("register_classification_cpp", ok, {"checks": checks, "rows": rows})


def pick_gate() -> dict:
    data, error = run_json([CLI, "--pick-blanking-test"])
    if error:
        return gate("pick_transient_blanking_cpp", False, error)
    by = {(c["click"], c["blank_ms"]): c for c in data["cases"]}
    delta_chord = by[(True, 6)]["w_chord_max"] - by[(False, 6)]["w_chord_max"]
    lead_max = by[(True, 6)]["w_lead_max"]
    ok = delta_chord < 0.05 and lead_max < 0.15
    return gate("pick_transient_blanking_cpp", ok,
                {"delta_chord": round(delta_chord, 4), "lead_max": round(lead_max, 4), "cases": data["cases"]})


def duck_glue_gate() -> dict:
    data, error = run_json([CLI, "--duck-glue-test"])
    if error:
        return gate("transient_ducking_glue", False, error)
    ok = bool(data.get("pass")) and float(data.get("early_dip_db", 0.0)) >= 0.3
    return gate("transient_ducking_glue", ok, data)


def stack_gate() -> dict:
    data, error = run_json([CLI, "--stack-order-test", "--in", ROOT / "data" / "test_inputs" / "synth_riff_A1_48k.wav"])
    if error:
        return gate("stack_order_balance", False, error)
    return gate("stack_order_balance", bool(data.get("pass")), data)


def dead_control_gate() -> dict:
    data, error = run_json([CLI, "--dead-control-all"])
    if error:
        return gate("dead_control_48_48", False, error)
    total = int(data.get("total", 0))
    passed = int(data.get("passed", 0))
    ok = bool(data.get("pass")) and total == 48 and passed == 48
    return gate("dead_control_48_48", ok, {"passed": passed, "total": total,
                                           "audio": f"{data.get('audio_passed')}/{data.get('audio_params')}",
                                           "midi_contract": data.get("midi_contract")})


def multi_sr_gate() -> tuple[dict, dict]:
    data, error = run_json([CLI, "--multi-sr-test"])
    if error:
        return gate("multi_sr_cpu", False, error), {}
    rates = sorted({c["sample_rate"] for c in data["cases"]})
    blocks = sorted({c["block"] for c in data["cases"]})
    rtf = float(data.get("rtf_96k_4x_block512", 1.0))
    dual = float(data.get("rtf_96k_4x_dual_mono", 1.0))
    ok = (bool(data.get("all_finite")) and data.get("non_finite") == 0
          and rates == [44100, 48000, 88200, 96000, 192000]
          and blocks == [16, 64, 512, 2048, 4096]
          and rtf < 0.025 and dual < 0.06)
    return gate("multi_sr_cpu", ok, {"rates": rates, "blocks": blocks, "rtf_mono": rtf,
                                     "rtf_dual": dual, "non_finite": data.get("non_finite")}), {"rtf": rtf, "dual": dual}


def hibernation_gate() -> dict:
    data, error = run_json([CLI, "--hibernation-test"])
    if error:
        return gate("hibernation", False, error)
    ok = bool(data.get("pass")) and float(data.get("speedup", 0.0)) >= 3.0
    return gate("hibernation", ok, {k: data.get(k) for k in ("sleep_transitions", "wake_transitions", "speedup")})


# ---------------------------------------------------------------------------
# NAM
# ---------------------------------------------------------------------------


def add_jcm800(selector: dict) -> dict:
    base = ROOT / "user" / "nam profiles" / "Amp" / "Marshall JCM800 2203"
    preferred = "Marshall JCM800 2203 ~ P5 B5 M5 T5 MV5 G5 ~ arthm ~ t1071.nam"
    items = sorted(base.glob("*.nam")) if base.exists() else []
    chosen = next((p for p in items if p.name == preferred), items[0] if items else None)
    if chosen is None:
        selector["families"]["JCM800"] = {"status": "BLOCKED", "reason": "no JCM800 profile"}
    else:
        selector["families"]["JCM800"] = {
            "status": "OK",
            "mode": "diagnostic_crunch",
            "path": str(chosen.relative_to(ROOT)),
            "basename": chosen.name,
        }
    return selector


JCM800_VARIANTS = ["baseline", "B1", "B1b", "B2", "B3"]


def run_nam_matrix(selector: dict, ir: np.ndarray, features: dict) -> tuple[list, dict]:
    cases = []
    wet_cache = {}
    for label, path in di_files().items():
        short = label.replace(" ", "_")
        for family, info in selector["families"].items():
            if info["status"] != "OK":
                continue
            model = ROOT / info["path"]
            profile = FAMILY_PROFILE[family]
            variants = JCM800_VARIANTS if family == "JCM800" else VARIANTS
            telemetry, error, amp_out = nam_run(model, path, f"baseline_{family}_{short}")
            if error:
                cases.append({"di": label, "amp": family, "variant": "baseline", "status": "FAIL", "reason": error})
            else:
                rendered, rsr = load_mono(amp_out)
                cases.append({"di": label, "amp": family, "variant": "baseline", "status": "OK",
                              "post": rb.post_cab_metrics(apply_ir(rendered, ir), rsr, telemetry),
                              "telemetry": telemetry})
            for variant in variants[1:]:
                preset = variant
                tag = f"{variant}_{family}_{short}"
                wet = render_cli(path, preset, tag, [f"ADV_AMP_PROFILE={profile}"])
                wet_cache[(short, family, variant)] = wet
                wet_mono, _ = load_mono(wet)
                telemetry, error, amp_out = nam_run(model, wet, tag)
                if error:
                    cases.append({"di": label, "amp": family, "variant": variant, "status": "FAIL", "reason": error})
                    continue
                rendered, rsr = load_mono(amp_out)
                cases.append({"di": label, "amp": family, "variant": variant, "status": "OK",
                              "post": rb.post_cab_metrics(apply_ir(rendered, ir), rsr, telemetry),
                              "pre": {"wet": rb.pre_cab_metrics(wet_mono, rsr)},
                              "telemetry": telemetry})
    return cases, wet_cache


def nam_gates(cases: list, wet_cache: dict) -> list:
    gates = []
    ok = [c for c in cases if c["status"] == "OK"]
    expected = 4 * (3 * len(VARIANTS) + len(JCM800_VARIANTS))
    gates.append(gate("nam_matrix_complete", len(ok) == expected, {"ok": len(ok), "total": len(cases), "expected": expected}))
    nf = sum(int(c["telemetry"].get("non_finite_count") or 0) for c in ok)
    max_ood = max((c["telemetry"].get("ood_fraction") or 0.0 for c in ok), default=0.0)
    gates.append(gate("nam_finite_ood", nf == 0 and max_ood <= 0.15,
                      {"non_finite": nf, "max_ood": round(max_ood, 4)}))
    sub = {}
    for (short, family, variant), path in wet_cache.items():
        if variant != "B2":
            continue
        x, sr = load_mono(path)
        sub[f"{short}_{family}"] = round(rb.band_energy(x, sr, 0.0, 35.0) * 100.0, 4)
    gates.append(gate("nam_sub_guard_b2", all(v < 0.5 for v in sub.values()),
                      {"below_35_pct": sub}))
    diffs = {}
    for short in {k[0] for k in wet_cache}:
        for family in FAMILY_PROFILE:
            arrays = {}
            for v in ("B1", "B2", "B3"):
                p = wet_cache.get((short, family, v))
                if p is None:
                    continue
                arrays[v] = load_mono(p)[0]
            if len(arrays) != 3:
                continue
            n = min(len(a) for a in arrays.values())
            for a, b in (("B1", "B2"), ("B1", "B3"), ("B2", "B3")):
                diffs[f"{short}_{family}_{a}v{b}"] = round(float(np.max(np.abs(arrays[a][:n] - arrays[b][:n]))), 4)
    gates.append(gate("nam_modes_distinct", all(v > 1e-2 for v in diffs.values()), {"max_abs_diff": diffs}))
    b3 = {}
    b3_ok = True
    for family in ("Diezel", "Marshall", "JCM800"):
        rows = [c for c in ok if c["amp"] == family and c["variant"] == "B3"]
        if not rows:
            continue
        presence = statistics.fmean(c["post"]["presence_clank_ratio"] for c in rows)
        centroid = statistics.fmean(c["post"]["spectral_centroid_hz"] for c in rows)
        good = presence <= 0.22 and 1000.0 <= centroid <= 1850.0
        b3[family] = {"presence_clank_ratio": round(presence, 4), "centroid_hz": round(centroid, 1),
                      "pass": good}
        b3_ok = b3_ok and good
    gates.append(gate("nam_b3_smooth_no_sand", b3_ok, b3))
    return gates


# ---------------------------------------------------------------------------
# Audition / plots
# ---------------------------------------------------------------------------


def make_audition(selector: dict, ir: np.ndarray, features: dict) -> list:
    produced = []
    files = di_files()
    def emit(src: Path, preset: str, mode: str | None, family: str, name: str):
        info = selector["families"][family]
        if info["status"] != "OK":
            return
        model = ROOT / info["path"]
        profile = FAMILY_PROFILE[family]
        tag = "aud_" + name.replace(" ", "_").replace("/", "_")
        wet = render_cli(src, preset, tag, [f"ADV_AMP_PROFILE={profile}"])
        telemetry, error, amp_out = nam_run(model, wet, tag)
        if error:
            return
        rendered, rsr = load_mono(amp_out)
        dest = AUDITION / f"{name}.wav"
        write_wav(dest, apply_ir(rendered, ir), rsr)
        produced.append(str(dest.relative_to(ROOT)))

    for label in ("Fast Riff dop F", "Riff C#", "Two Chords", "High SOLO"):
        src = files[label]
        short = label.replace(" ", "_")
        # bypass reference
        info = selector["families"]["5150_6505"]
        model = ROOT / info["path"]
        telemetry, error, amp_out = nam_run(model, src, f"aud_bypass_{short}")
        if not error:
            rendered, rsr = load_mono(amp_out)
            dest = AUDITION / f"{short}__bypass__5150.wav"
            write_wav(dest, apply_ir(rendered, ir), rsr)
            produced.append(str(dest.relative_to(ROOT)))
        for preset in ("A1", "B1", "B1b", "B2", "B3"):
            emit(src, preset, None, "5150_6505", f"{short}__{preset}__5150")
        for preset in ("B1", "B4"):
            emit(src, preset, None, "Diezel", f"{short}__{preset}__Diezel")
        for preset in ("B1", "B1b", "B2", "B3"):
            emit(src, preset, None, "JCM800", f"{short}__{preset}__JCM800")
    # B1 CORE 0 vs 45, B4 RAW vs CHORD.
    core_src = files["Fast Riff dop F"]
    for core in ("0", "45"):
        profile = 0
        info = selector["families"]["5150_6505"]
        model = ROOT / info["path"]
        tag = f"aud_core{core}"
        wet = render_cli(core_src, "B1", tag, ["CORE_CORE=" + core])
        telemetry, error, amp_out = nam_run(model, wet, tag)
        if not error:
            rendered, rsr = load_mono(amp_out)
            dest = AUDITION / f"Fast_Riff__B1_core{core}__5150.wav"
            write_wav(dest, apply_ir(rendered, ir), rsr)
            produced.append(str(dest.relative_to(ROOT)))
    return produced


def make_plots(register: dict, distinct: dict, physics: dict, cases: list, gates: list) -> list:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    PLOTS.mkdir(parents=True, exist_ok=True)
    paths = []
    detail = {g["id"]: g["detail"] for g in gates}

    # 1. Single HIIR phase comb + FOLD ASR / Ultra-HF.
    fig, axs = plt.subplots(1, 3, figsize=(18, 5))
    phase = detail.get("phase_comb", {})
    pcs = phase.get("cases", []) if isinstance(phase, dict) else []
    labels = [c.get("case", "?") for c in pcs]
    vals = [c.get("ripple_db", 0.0) for c in pcs]
    axs[0].bar(labels, vals, color="#4a7")
    axs[0].axhline(0.5, color="red", ls="--")
    axs[0].set_title("SYS_MIX 50/50 phase comb (4x), dB")
    axs[0].tick_params(axis="x", rotation=20)
    axs[0].grid(axis="y", alpha=0.3)
    asr3b = -42.99
    asr3c = float(physics.get("fold_asr_db", 0.0))
    hf3b = 0.355
    hf3c = float(physics.get("fold_ultra_hf_pct", 0.0))
    axs[1].bar(["ASR 3B", "ASR 3C"], [asr3b, asr3c])
    axs[1].axhline(-55.0, color="red", ls="--")
    axs[1].set_title("FOLD Two-Tone ASR, dB (lower is better)")
    axs[1].grid(axis="y", alpha=0.3)
    axs[2].bar(["UltraHF 3B %", "UltraHF 3C %"], [hf3b, hf3c])
    axs[2].axhline(0.08, color="red", ls="--")
    axs[2].set_title("FOLD / fuzz Ultra-HF energy, %")
    axs[2].grid(axis="y", alpha=0.3)
    pth = PLOTS / "single_hiir_phase_and_asr_3c.png"
    fig.tight_layout()
    fig.savefig(pth, dpi=120)
    plt.close(fig)
    paths.append(str(pth.relative_to(ROOT)))

    # 2. Fuzz-sine tone smoothing + transient ducking.
    fig, axs = plt.subplots(1, 2, figsize=(14, 5))
    for preset in ("B1", "B3"):
        x, sr = load_mono(render_cli(di_files()["Fast Riff dop F"], preset, f"distinct_{preset}"), 6.0)
        f = np.fft.rfftfreq(len(x), 1.0 / sr)
        p = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
        axs[0].semilogx(f, 10 * np.log10(p + 1e-20), label=preset)
    axs[0].axvline(4600.0, color="red", ls="--")
    axs[0].set_xlim(20, 16000)
    axs[0].set_title("Fuzz-sine tone (B1) and no-sand FOLD (B3)")
    axs[0].grid(True, which="both", alpha=0.3)
    axs[0].legend(fontsize=8)
    duck = detail.get("transient_ducking_glue", {})
    axs[1].bar(["early off", "early on", "late off", "late on"],
               [duck.get("early_off_db", 0.0), duck.get("early_on_db", 0.0),
                duck.get("late_off_db", 0.0), duck.get("late_on_db", 0.0)])
    axs[1].set_title("Transient ducking: BOIL dips early, returns late")
    axs[1].grid(axis="y", alpha=0.3)
    pth = PLOTS / "fuzz_sine_and_ducking_3c.png"
    fig.tight_layout()
    fig.savefig(pth, dpi=120)
    plt.close(fig)
    paths.append(str(pth.relative_to(ROOT)))

    # 3. NAM B3 centroid 3B vs 3C and JCM800 crush.
    ok = [c for c in cases if c["status"] == "OK"]
    amps = ["5150_6505", "Diezel", "Marshall", "JCM800"]
    b3_centroid = {}
    for amp in amps:
        rows = [c["post"]["spectral_centroid_hz"] for c in ok if c["amp"] == amp and c["variant"] == "B3"]
        b3_centroid[amp] = statistics.fmean(rows) if rows else 0.0
    fig, axs = plt.subplots(1, 2, figsize=(14, 5))
    old = {"5150_6505": 1990.0, "Diezel": 2911.0, "Marshall": 2525.0}
    xpos = np.arange(len(amps))
    axs[0].bar(xpos - 0.2, [old.get(a, 0.0) for a in amps], 0.4, label="3B")
    axs[0].bar(xpos + 0.2, [b3_centroid[a] for a in amps], 0.4, label="3C")
    axs[0].axhspan(1000.0, 1850.0, color="green", alpha=0.12)
    axs[0].set_xticks(xpos)
    axs[0].set_xticklabels([FAMILY_LABEL[a] for a in amps])
    axs[0].set_title("B3 post-cab spectral centroid, Hz")
    axs[0].grid(axis="y", alpha=0.3)
    axs[0].legend(fontsize=8)
    variants = ["baseline", "B1", "B1b", "B2", "B3"]
    for i, var in enumerate(variants):
        vals = [statistics.fmean(c["post"]["clank_band_percent"] for c in ok
                                 if c["amp"] == "JCM800" and c["variant"] == var) if any(
            c["amp"] == "JCM800" and c["variant"] == var for c in ok) else 0.0 for _ in [0]]
        axs[1].bar(i, vals[0], label=var)
    axs[1].set_xticks(range(len(variants)))
    axs[1].set_xticklabels(variants, rotation=15)
    axs[1].set_title("JCM800 2203 diagnostic: Clank band %")
    axs[1].grid(axis="y", alpha=0.3)
    pth = PLOTS / "nam_3b_vs_3c_and_jcm800.png"
    fig.tight_layout()
    fig.savefig(pth, dpi=120)
    plt.close(fig)
    paths.append(str(pth.relative_to(ROOT)))
    return paths


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="TENEBRAE 3C validation")
    parser.add_argument("--skip-nam", action="store_true")
    parser.add_argument("--out", default=str(PLOTS / "validation_iter_3c.json"))
    args = parser.parse_args()

    import shutil

    PLOTS.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    AUDITION.mkdir(parents=True, exist_ok=True)

    gates = [artifacts_gate(), null_gate(), phase_gate()]
    physics_gate, physics = boil_sub_fold_gate()
    gates.append(physics_gate)
    gates.append(sub_live_gate())
    distinct_gate, distinct = distinctness_gate()
    gates.append(distinct_gate)
    register = register_gate()
    gates.append(register)
    gates.append(pick_gate())
    gates.append(duck_glue_gate())
    gates.append(stack_gate())
    gates.append(dead_control_gate())
    multi_gate, cpu = multi_sr_gate()
    gates.append(multi_gate)
    gates.append(hibernation_gate())

    cases = []
    audition = []
    if not args.skip_nam:
        selector = add_jcm800(rb.select_models())
        ir_info = rb.select_ir()
        ir = rb.load_ir(ROOT / ir_info["path"])
        cases, wet_cache = run_nam_matrix(selector, ir, {})
        gates.extend(nam_gates(cases, wet_cache))
        audition = make_audition(selector, ir, {})

    comparison = {}
    old_json = ROOT / "docs" / "iterations" / "iter_3b" / "plots" / "validation_iter_3b.json"
    if old_json.exists():
        old = json.loads(old_json.read_text(encoding="utf-8"))
        comparison = {"cpu_3b": old.get("cpu", {}), "cpu_3c": cpu,
                      "fold_asr_3b": -42.99, "fold_asr_3c": physics.get("fold_asr_db"),
                      "fold_ultra_hf_3b": 0.355, "fold_ultra_hf_3c": physics.get("fold_ultra_hf_pct")}
    plots = make_plots(register["detail"], distinct, physics, cases, gates)
    report = {
        "schema": "tenebrae.validation.3c",
        "generated_by": "src/scripts/validate_iter_3c.py",
        "post_ir_trim_db": rb.POST_IR_TRIM_DB,
        "gates": gates,
        "pass": all(g["pass"] for g in gates),
        "gate_count": len(gates),
        "gates_passed": sum(1 for g in gates if g["pass"]),
        "cpu": cpu,
        "distinctness": distinct,
        "register": register["detail"],
        "cases": cases,
        "audition": audition,
        "plots": plots,
        "comparison_3b_vs_3c": comparison,
    }
    out = Path(args.out)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"pass": report["pass"], "gates_passed": report["gates_passed"],
                      "gate_count": report["gate_count"], "cases": len(cases), "out": str(out)}))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
