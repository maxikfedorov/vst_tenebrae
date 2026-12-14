#!/usr/bin/env python3
"""TENEBRAE Iteration 3A - Pole B + CORE + RegisterBrain Python prototype.

Phase-A calibration reference only: nothing here is imported by the plugin and
no production C++ is touched. The module reuses the calibrated Pole A reference
(``proto_clank_2a``) and adds, inside one 4x oversampled domain:

* ``BOIL``  - starved voltage-sag / sputter fuzz with Zero-Point Law;
* ``SUB``   - register-safe sub-octave with HPF guard and harmonic weight;
* ``FOLD``  - Lockhart vs bounded-sine wavefolder, both with ADAA1;
* ``CORE``  - LR4 split + phase-aligned Clank Core branch;
* ``RegisterBrain`` - two-contour sidechain with continuous smoothed weights.

All measurements are numerical; PNG files are only written for the Customer.
Run ``python proto_boil_register_3a.py --help`` for the audition renderer.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf
from scipy import signal
from scipy.ndimage import minimum_filter1d

import proto_clank_2a as proto

ROOT = Path(__file__).resolve().parents[2]
TEST_INPUTS = ROOT / "data" / "test_inputs"
AUDITION = ROOT / "data" / "iter_3a" / "audition"
EPS = 1e-12
DBFS_FLOOR = -160.0
_SINE_TABLE_CACHE: Dict[float, Tuple[np.ndarray, np.ndarray]] = {}

# ---------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------


@dataclass
class PoleBParams:
    """Tab III + Tab IV + routing parameters (physical units)."""

    core_boil: float = 50.0
    core_weight: float = 50.0
    core_core: float = 50.0
    core_register: int = 1  # 0 RAW, 1 SMART, 2 CHORD
    core_fuzz_mode: int = 0  # 0 BOIL, 1 SUB, 2 FOLD
    core_clank_on: bool = True
    core_boil_on: bool = True

    # Tab III - BOIL & FUZZ
    starve_volt: float = 70.0
    sputter_gate: float = 35.0
    sub_hpf: float = 38.0
    sub_oct_up: float = 35.0
    fold_sym: float = 0.0
    fold_kind: str = "lockhart"  # comparison switch: lockhart | sine
    core_xover: float = 650.0
    fuzz_tone: float = 4500.0
    boil_gain_db: float = 0.0

    # Tab IV - Register Brain
    reg_sens: float = 60.0
    reg_ultralow: float = 70.0
    reg_chord_assist: float = 60.0
    reg_lead_smooth: float = 60.0
    reg_attack_ms: float = 10.0
    reg_release_ms: float = 140.0
    reg_blank_ms: float = 6.0

    # Tab V
    stack_order: int = 0
    oversampling: int = 4
    stereo_mode: int = 0
    preset_trim_db: float = 0.0

    # sidechain / audition helpers
    sys_mix: float = 100.0


@dataclass
class PoleBPreset:
    name: str
    pole_a: proto.PoleAPreset
    b: PoleBParams


def _a1_base(**overrides) -> proto.PoleAPreset:
    base = asdict(proto.A1_LOATHE_CLANK)
    base.update({"tight_curve": "2b", "amp_profile": 0, "oversampling": 4})
    base.update(overrides)
    return proto.PoleAPreset(**base)


# Four target presets from the Iteration 3A brief.
B1_BUBBLING = PoleBPreset(
    "B1_bubbling_synth_fuzz",
    _a1_base(core_tight=65.0, core_clank=55.0, core_push_db=6.0),
    PoleBParams(core_fuzz_mode=0, core_boil=60.0, core_weight=60.0, core_core=45.0,
                core_register=1, core_clank_on=True, core_boil_on=True,
                starve_volt=62.0, sputter_gate=48.0, fuzz_tone=4300.0, preset_trim_db=-7.0),
)

B2_SUB_WEIGHT = PoleBPreset(
    "B2_sub_weight_thall_wall",
    _a1_base(core_tight=60.0, core_clank=25.0, core_push_db=6.0),
    PoleBParams(core_fuzz_mode=1, core_boil=70.0, core_weight=70.0, core_core=50.0,
                core_register=1, core_clank_on=False, core_boil_on=True,
                sub_hpf=40.0, sub_oct_up=40.0, fuzz_tone=3200.0, preset_trim_db=4.0),
)

B3_METALLIC_FOLD = PoleBPreset(
    "B3_metallic_wavefold_riff",
    _a1_base(core_tight=70.0, core_clank=45.0, core_push_db=8.0),
    PoleBParams(core_fuzz_mode=2, core_boil=55.0, core_weight=60.0, core_core=45.0,
                core_register=1, core_clank_on=True, core_boil_on=True,
                fold_sym=15.0, fuzz_tone=5200.0, preset_trim_db=0.5),
)

B4_COMPLEX_CHORDS = PoleBPreset(
    "B4_complex_shoegaze_chords",
    _a1_base(core_tight=55.0, core_clank=50.0, core_push_db=5.0),
    PoleBParams(core_fuzz_mode=0, core_boil=30.0, core_weight=40.0, core_core=65.0,
                core_register=2, core_clank_on=True, core_boil_on=True,
                starve_volt=80.0, sputter_gate=22.0, fuzz_tone=3800.0, preset_trim_db=3.0),
)

PRESETS = {"B1": B1_BUBBLING, "B2": B2_SUB_WEIGHT, "B3": B3_METALLIC_FOLD, "B4": B4_COMPLEX_CHORDS}

REGISTER_NAMES = ["RAW", "SMART", "CHORD"]
FUZZ_NAMES = ["BOIL", "SUB", "FOLD"]

# Fixed loudness trim per dual-channel topology, calibrated in 3A so switching
# order does not explode the level (RFC 3B keeps these constants).
STACK_TRIM_DB = {0: -2.5, 1: 7.5, 2: 4.3}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _onepole(tau_ms: float, fs: float) -> float:
    return 1.0 - math.exp(-1.0 / (max(tau_ms, 1e-3) * 0.001 * fs))


def _env(x: np.ndarray, fs: float, attack_ms: float, release_ms: float) -> np.ndarray:
    return proto.envelope_fast_release(np.asarray(x, dtype=np.float64), attack_ms, release_ms, fs)


def _dc_block(x: np.ndarray, fs: float) -> np.ndarray:
    return signal.sosfilt(proto.dc_block_sos(fs), x)


def _to_os(arr: np.ndarray, factor: int, n_os: int) -> np.ndarray:
    arr = np.asarray(arr, dtype=np.float64)
    if len(arr) == 0:
        return np.zeros(n_os)
    base_idx = np.arange(n_os, dtype=np.float64) / float(factor)
    return np.interp(base_idx, np.arange(len(arr), dtype=np.float64), arr)


def _interp_len(arr: np.ndarray, n: int) -> np.ndarray:
    arr = np.asarray(arr, dtype=np.float64)
    if len(arr) == 0:
        return np.zeros(n)
    return np.interp(np.linspace(0.0, len(arr) - 1.0, n), np.arange(len(arr), dtype=np.float64), arr)


def _root_f0(f0: np.ndarray, size: int = 25) -> np.ndarray:
    """Slow rolling minimum rejects isolated octave spikes during low riffs."""
    f0 = np.asarray(f0, dtype=np.float64)
    if len(f0) < 3:
        return f0
    return minimum_filter1d(f0, size=min(size, len(f0)), mode="nearest")


def _frame_cumsum_energy(y: np.ndarray, starts: np.ndarray, win: int) -> np.ndarray:
    sq = np.asarray(y, dtype=np.float64) ** 2
    csum = np.concatenate(([0.0], np.cumsum(sq)))
    ends = np.minimum(starts + win, len(y))
    return np.maximum((csum[ends] - csum[starts]) / np.maximum(ends - starts, 1), 0.0)


def _smooth_hop(values: np.ndarray, attack_ms: float, release_ms: float, hop_ms: float) -> np.ndarray:
    """Asymmetric one-pole smoothing at the hop rate."""
    a = 1.0 - math.exp(-hop_ms / max(attack_ms, 1e-3))
    r = 1.0 - math.exp(-hop_ms / max(release_ms, 1e-3))
    out = np.empty_like(values, dtype=np.float64)
    state = 0.0
    for i, v in enumerate(values):
        coeff = a if v > state else r
        state += coeff * (v - state)
        out[i] = state
    return out


# ---------------------------------------------------------------------------
# RegisterBrain
# ---------------------------------------------------------------------------


def _yin_frame(frame: np.ndarray, fs_d: float, tau_min: int, tau_max: int) -> Tuple[float, float]:
    """Return (f0, aperiodicity d'(tau*)) for one frame."""
    x = np.asarray(frame, dtype=np.float64)
    x = x - x.mean()
    if len(x) < tau_max + 8 or float(np.max(np.abs(x))) < 1e-9:
        return 0.0, 1.0
    W = len(x) - tau_max
    if W < 16:
        return 0.0, 1.0
    head = x[:W]
    e0 = float(np.dot(head, head))
    if e0 < 1e-18:
        return 0.0, 1.0
    # r[tau] = sum_{j=0}^{W-1} x[j] * x[j+tau]
    r = np.correlate(x, head, mode="valid")[: tau_max + 1]
    sq = x * x
    csum = np.concatenate(([0.0], np.cumsum(sq)))
    taus = np.arange(tau_max + 1)
    e_tau = csum[taus + W] - csum[taus]
    d = np.maximum(e0 + e_tau - 2.0 * r, 0.0)
    d[0] = 0.0
    cmnd = np.ones_like(d)
    running = 0.0
    for tau in range(1, tau_max + 1):
        running += d[tau]
        cmnd[tau] = d[tau] * tau / (running + 1e-18) if running > 0 else 1.0
    span = cmnd[tau_min: tau_max + 1]
    if len(span) == 0:
        return 0.0, 1.0
    best_local = None
    for i in range(1, len(span) - 1):
        if span[i] < 0.10 and span[i] <= span[i - 1] and span[i] <= span[i + 1]:
            best_local = i
            break
    idx = best_local if best_local is not None else int(np.argmin(span))
    tau = tau_min + idx
    if tau <= 0:
        return 0.0, 1.0
    # Parabolic interpolation around the chosen tau.
    if 0 < tau < tau_max:
        y0, y1, y2 = cmnd[tau - 1], cmnd[tau], cmnd[tau + 1]
        denom = y0 - 2.0 * y1 + y2
        shift = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-12 else 0.0
        tau_eff = tau + max(min(shift, 1.0), -1.0)
    else:
        tau_eff = float(tau)
    f0 = fs_d / tau_eff
    aper = float(min(max(cmnd[tau], 0.0), 1.0))
    return f0, aper


def analyze_register(x: np.ndarray, fs: float, hop_ms: float = 4.0, win_ms: float = 30.0) -> dict:
    """Fast band/SFM/tilt contour + decimated YIN contour (no audio latency)."""
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    hop = max(1, int(round(hop_ms * 0.001 * fs)))
    win = max(64, int(round(win_ms * 0.001 * fs)))
    starts = np.arange(0, max(n - win, 1), hop, dtype=np.int64)
    if len(starts) == 0:
        starts = np.array([0], dtype=np.int64)

    edges = [(20.0, 65.0), (65.0, 180.0), (180.0, 650.0), (650.0, min(4000.0, fs * 0.45))]
    energies = []
    for lo, hi in edges:
        sos = signal.butter(2, [lo, hi], btype="bandpass", fs=fs, output="sos")
        energies.append(_frame_cumsum_energy(signal.sosfilt(sos, x), starts, win))
    total = np.sum(energies, axis=0) + EPS
    ratios = [e / total for e in energies]
    r_sub, r_low, r_mid, r_high = ratios
    energy_db = 10.0 * np.log10(total)

    # Spectral tilt split at 350 Hz.
    sos_lo = signal.butter(2, 350.0, btype="lowpass", fs=fs, output="sos")
    sos_hi = signal.butter(2, 350.0, btype="highpass", fs=fs, output="sos")
    e_lo = _frame_cumsum_energy(signal.sosfilt(sos_lo, x), starts, win) + EPS
    e_hi = _frame_cumsum_energy(signal.sosfilt(sos_hi, x), starts, win) + EPS
    tilt_db = 10.0 * np.log10(e_hi / e_lo)

    e_stack = np.vstack(energies) + EPS
    geo = np.exp(np.mean(np.log(e_stack), axis=0))
    sfm = geo / (np.mean(e_stack, axis=0) + EPS)

    # Short (one-hop) energy contour for pick-transient blanking.
    attack_db = 10.0 * np.log10(_frame_cumsum_energy(x, starts, hop) + EPS)

    # Decimated YIN.
    decim = max(1, int(round(fs / 6000.0)))
    fs_d = fs / decim
    x_d = signal.sosfilt(signal.butter(4, min(0.45 * fs_d, 2400.0), btype="lowpass", fs=fs, output="sos"), x)[::decim]
    hop_d = max(1, int(round(hop_ms * 0.001 * fs_d)))
    win_d = max(64, int(round(win_ms * 0.001 * fs_d)))
    tau_min = max(2, int(fs_d / 1000.0))
    tau_max = min(int(fs_d / 30.0), win_d - 16)
    f0 = np.zeros(len(starts), dtype=np.float64)
    aper = np.ones(len(starts), dtype=np.float64)
    for k, s in enumerate(starts):
        s_d = (int(s) // decim)
        frame = x_d[s_d: s_d + win_d]
        f0[k], aper[k] = _yin_frame(frame, fs_d, tau_min, tau_max)

    # Zero-crossing fallback for very low notes when YIN is unsure.
    low = signal.sosfilt(signal.butter(4, 120.0, btype="lowpass", fs=fs, output="sos"), x)
    crossings = np.flatnonzero(np.diff(np.signbit(low)) != 0)
    if len(crossings) > 2:
        starts_c = np.searchsorted(crossings, starts)
        ends_c = np.searchsorted(crossings, starts + win)
        counts = np.maximum(ends_c - starts_c, 0)
        zc_f0 = counts / (2.0 * win / fs)
        use_zc = (zc_f0 > 25.0) & (zc_f0 < 160.0)
        f0 = np.where(use_zc, zc_f0, f0)

    # Real Customer DI captures often have a weak/missing fundamental: the
    # lowest strong partial sits an octave above the written note (F1 -> 87 Hz).
    # Restore the register root when there is no sub-band energy at the partial.
    f0_root = np.where((f0 >= 60.0) & (f0 < 160.0) & (r_sub < 0.12), f0 * 0.5, f0)

    # Rhythmic attack density on non-overlapping 10 ms blocks: palm-muted
    # riffs have many onsets, wide shoegaze chords ring out.
    blk = max(1, int(round(0.010 * fs)))
    nblk = len(x) // blk
    if nblk > 4:
        blk_e = np.sum(x[: nblk * blk].reshape(nblk, blk) ** 2, axis=1)
        blk_db = 10.0 * np.log10(blk_e + 1e-12)
        active = blk_db > (np.max(blk_db) - 25.0)
        jumps = np.diff(blk_db)
        active_dur = max(float(np.sum(active)) * blk / fs, 1e-6)
        onset_rate = float(np.sum((jumps > 4.0) & active[1:]) / active_dur)
    else:
        onset_rate = 0.0

    return {
        "times_s": starts / fs,
        "hop_s": hop / fs,
        "f0_hz": f0_root,
        "f0_partial_hz": f0,
        "onset_rate": onset_rate,
        "aperiodicity": aper,
        "r_sub": r_sub,
        "r_low": r_low,
        "r_mid": r_mid,
        "r_high": r_high,
        "sfm": sfm,
        "tilt_db": tilt_db,
        "energy_db": energy_db,
        "attack_db": attack_db,
    }


def register_weights(features: dict, p: PoleBParams) -> dict:
    """Continuous softmax weights with pick-transient blanking."""
    f0 = np.asarray(features["f0_hz"])
    aper = np.asarray(features["aperiodicity"])
    periodicity = np.clip(1.0 - aper, 0.0, 1.0)
    # Ultra-low notes are poorly resolved by a 30 ms YIN window: trust the
    # low-band energy for the sub weight there.
    r_sub = np.asarray(features["r_sub"])
    r_low = np.asarray(features["r_low"])
    r_mid = np.asarray(features["r_mid"])
    r_high = np.asarray(features["r_high"])
    sfm = np.asarray(features["sfm"])
    periodicity = np.where(f0 < 55.0, np.maximum(periodicity, 0.65), periodicity)

    sens = p.reg_sens / 100.0
    onset = float(features.get("onset_rate", 0.0))
    rhythm = float(np.clip(onset / 18.0, 0.0, 1.5))
    palm = max(0.0, rhythm - 1.0) * float(np.clip(1.0 - 2.0 * float(np.median(r_sub)), 0.0, 1.0))
    z_sub = 4.0 * r_sub - 2.0 * periodicity + 2.5 * np.clip((58.0 - f0) / 20.0, 0.0, 1.0)
    z_riff = 4.0 * r_low + 2.0 * r_sub - 1.0 * sfm + 2.0 * rhythm + 20.0 * palm
    z_chord = (5.0 * (1.0 - periodicity) + 2.5 * sfm + 3.0 * r_mid
               + 4.0 * r_low - 4.0 * np.maximum(r_high - 0.12, 0.0)
               - 8.0 * np.maximum(r_high - 0.30, 0.0)
               - 0.8 * rhythm - 20.0 * palm)
    z_lead = (4.0 * r_high + 2.0 * periodicity - 1.0 * r_sub - 2.0 * r_low
              - 2.0 * np.clip((100.0 - f0) / 50.0, 0.0, 1.0))
    if p.core_register == 2:  # CHORD adds priority to transparency.
        z_chord = z_chord + 3.0 * (p.reg_chord_assist / 100.0)
    z = np.vstack([z_sub, z_riff, z_chord, z_lead]) * (0.9 * sens)
    z -= np.max(z, axis=0, keepdims=True)
    w = np.exp(z)
    w /= np.sum(w, axis=0, keepdims=True) + EPS
    w_sub, w_riff, w_chord, w_lead = w

    # Pick-transient blanking: freeze updates during a >6 dB attack jump.
    hop_s = float(features["hop_s"])
    e_db = np.asarray(features.get("attack_db", features["energy_db"]))
    blank_frames = max(0, int(round((p.reg_blank_ms * 0.001) / hop_s)))
    if blank_frames > 0 and len(e_db) > 1:
        jump = np.zeros_like(e_db)
        jump[1:] = e_db[1:] - e_db[:-1]
        hold = 0
        for i in range(len(e_db)):
            if jump[i] > 6.0:
                hold = blank_frames
            if hold > 0 and i > 0:
                w_sub[i] = w_sub[i - 1]
                w_riff[i] = w_riff[i - 1]
                w_chord[i] = w_chord[i - 1]
                w_lead[i] = w_lead[i - 1]
                hold -= 1

    w_sub = _smooth_hop(w_sub, p.reg_attack_ms, p.reg_release_ms, hop_s * 1000.0)
    w_riff = _smooth_hop(w_riff, p.reg_attack_ms, p.reg_release_ms, hop_s * 1000.0)
    w_chord = _smooth_hop(w_chord, p.reg_attack_ms, p.reg_release_ms, hop_s * 1000.0)
    w_lead = _smooth_hop(w_lead, p.reg_attack_ms, p.reg_release_ms, hop_s * 1000.0)
    return {
        "w_sub": w_sub,
        "w_riff": w_riff,
        "w_chord": w_chord,
        "w_lead": w_lead,
        "f0": f0,
        "aperiodicity": aper,
        "periodicity": periodicity,
    }


def register_controls(weights: dict, p: PoleBParams) -> dict:
    """Map weights to neutral-at-RAW DSP coefficients (control rate)."""
    w_sub = np.asarray(weights["w_sub"])
    w_riff = np.asarray(weights["w_riff"])
    w_chord = np.asarray(weights["w_chord"])
    w_lead = np.asarray(weights["w_lead"])
    if p.core_register == 0:  # RAW: neutral coefficients, f0 still supplied.
        zeros = np.zeros_like(w_sub)
        ones = np.ones_like(w_sub)
        return {
            "guard": zeros,
            "clip_scale": ones,
            "starve_scale": ones,
            "core_boost": zeros,
            "lead_bell_cut": zeros,
            "riff_drive": ones,
            "rail_boost": zeros,
            "lead_trim": ones,
        }
    u = p.reg_ultralow / 100.0
    a = p.reg_chord_assist / 100.0
    l = p.reg_lead_smooth / 100.0
    return {
        "guard": np.clip(u * w_sub, 0.0, 1.0),
        "clip_scale": np.clip(1.0 - 0.72 * a * w_chord, 0.15, 1.0),
        "starve_scale": np.clip((1.0 - 0.75 * a * w_chord) * (1.0 - 0.85 * l * w_lead), 0.05, 1.0),
        "core_boost": np.clip(0.32 * a * w_chord, 0.0, 0.25),
        "lead_bell_cut": np.clip(6.0 * l * w_lead, 0.0, 6.0),
        "riff_drive": 1.0 + 0.15 * w_riff,
        "rail_boost": 0.30 * l * w_lead,
        "lead_trim": np.clip(1.0 - 0.25 * l * w_lead, 0.5, 1.0),
    }


# ---------------------------------------------------------------------------
# Wavefolders
# ---------------------------------------------------------------------------

_LOCKHART = {"R": 15000.0, "Is": 1e-17, "Vt": 0.025864}


def _wright_omega(z: np.ndarray) -> np.ndarray:
    z = np.clip(np.asarray(z, dtype=np.float64), -60.0, 40.0)
    omega = np.empty_like(z)
    low = z < -3.341459552768620
    high = z >= 8.0
    mid = ~(low | high)
    omega[low] = np.exp(z[low])
    omega[high] = z[high] - np.log(np.maximum(z[high], 1.0))
    zm = z[mid]
    omega[mid] = (
        0.631318346429682
        + zm * (0.363195263804445 + zm * (0.04775931364975583 + zm * (-0.001314293149877800)))
    )
    for _ in range(3):
        omega = omega - (omega - np.exp(z - omega)) / (omega + 1.0)
    return omega


def lockhart_core(x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Lockhart cell fL and its antiderivative FL (Wright Omega, 3 Newton steps)."""
    c = _LOCKHART
    b1 = 1.0 / c["Vt"]
    b2 = 2.0 * b1 / c["R"]
    d1 = c["Is"] * b1
    a1 = 2.0 / c["R"]
    s = np.sign(x)
    z = math.log(d1 * c["R"]) + s * (b1 + b2 * c["R"]) * x
    om = _wright_omega(z)
    f = a1 * c["R"] * x - s * c["Vt"] * om
    F = 0.5 * a1 * c["R"] * x * x - c["Vt"] / (2.0 * (b1 + b2 * c["R"])) * om * (om + 2.0)
    return f, F


def lockhart_folder(x: np.ndarray, drive: float, sym: float) -> Tuple[np.ndarray, np.ndarray]:
    q = 0.35 * float(np.clip(sym, -100.0, 100.0)) / 100.0
    u = drive * x + q
    f, F = lockhart_core(u)
    fq, _ = lockhart_core(np.array([q], dtype=np.float64))
    # A light output normalization keeps the folder at instrument level.
    scale = 0.5
    return (f - fq[0]) * scale, (F / drive - x * fq[0]) * scale


def _sine_antiderivative(k: float) -> Tuple[np.ndarray, np.ndarray]:
    key = round(float(k), 4)
    cached = _SINE_TABLE_CACHE.get(key)
    if cached is not None:
        return cached
    u = np.linspace(-14.0, 14.0, 28001)
    f = np.sin(key * np.pi * np.tanh(u))
    F = np.concatenate(([0.0], np.cumsum((f[1:] + f[:-1]) * 0.5 * np.diff(u))))
    _SINE_TABLE_CACHE[key] = (u, F)
    return u, F


def sine_folder(x: np.ndarray, drive: float, sym: float, k: float = 1.15) -> Tuple[np.ndarray, np.ndarray]:
    q = 0.35 * float(np.clip(sym, -100.0, 100.0)) / 100.0
    u = drive * x + q
    f = np.sin(k * np.pi * np.tanh(u))
    ug, Fg = _sine_antiderivative(k)
    F = np.interp(u, ug, Fg)
    fq = math.sin(k * math.pi * math.tanh(q))
    return f - fq, F / drive - x * fq


def adaa1_pair(x: np.ndarray, f: np.ndarray, F: np.ndarray) -> np.ndarray:
    """Vectorized ADAA1 with midpoint fallback; f/F are already evaluated."""
    y = np.empty_like(x)
    y[0] = f[0]
    if len(x) < 2:
        return y
    dx = np.diff(x)
    dF = np.diff(F)
    mask = np.abs(dx) > 1e-5
    y[1:][mask] = dF[mask] / dx[mask]
    mid = 0.5 * (f[1:] + f[:-1])
    y[1:][~mask] = mid[~mask]
    return y


# ---------------------------------------------------------------------------
# BOIL modes (all operate in the 4x domain)
# ---------------------------------------------------------------------------


def _rail_and_gate(x: np.ndarray, fs_os: float, p: PoleBParams, boil_on: bool,
                   depth_scale: float = 1.0, rail_boost: float = 0.0) -> Tuple[np.ndarray, np.ndarray]:
    """Return per-sample V_rail and sputter gate gain at fs_os."""
    b = p.core_boil / 100.0
    w = p.core_weight / 100.0
    v_nom = max(0.25, p.starve_volt / 100.0)
    e = _env(x, fs_os, 0.5, 25.0)
    dec = max(1, int(round(fs_os * 0.0015)))  # ~1.5 ms control grid
    e_d = e[::dec]
    t = np.arange(len(e_d), dtype=np.float64) / fs_os
    v_rest = max(0.08, v_nom * (1.0 - 0.55 * b)) * (1.0 + 0.6 * rail_boost)
    depth = b * (0.35 + 0.65 * w) * max(depth_scale, 0.05)
    v_tgt = np.maximum(0.08, v_rest * (1.0 - 0.75 * depth * np.tanh(e_d / 0.25)))
    att = _onepole(1.5, fs_os)
    rec = _onepole(20.0 + 100.0 * (1.0 - b), fs_os)
    rail = np.empty_like(v_tgt)
    v = v_rest
    for i in range(len(v_tgt)):
        coeff = att if v_tgt[i] < v else rec
        v += coeff * (v_tgt[i] - v)
        rail[i] = max(v, 0.08)

    # Sputter gate on the same control grid.
    s = p.sputter_gate / 100.0
    thr_db = -60.0 + 36.0 * s + 12.0 * w
    hyst_db = 4.0 + 2.0 * s
    thr = 10.0 ** (thr_db / 20.0)
    open_thr = thr * 10.0 ** (hyst_db / 20.0)
    gain = np.zeros_like(v_tgt)
    g = 0.0
    ga = _onepole(2.0, fs_os / dec)
    gr = _onepole(20.0, fs_os / dec)
    open_state = True
    for i in range(len(e_d)):
        level = e_d[i]
        if level > open_thr:
            open_state = True
        elif level < thr:
            open_state = False
        target = 1.0 if open_state else 0.0
        coeff = ga if target > g else gr
        g += coeff * (target - g)
        gain[i] = g
    return _interp_len(rail, len(x)), _interp_len(gain, len(x))


def boil_mode_boil(x: np.ndarray, fs_os: float, p: PoleBParams, ctrl: Optional[dict] = None) -> np.ndarray:
    b = p.core_boil / 100.0
    w = p.core_weight / 100.0
    clip_scale = _to_os(ctrl["clip_scale"], p.oversampling, len(x)) if ctrl else 1.0
    starve_scale = float(np.mean(ctrl["starve_scale"])) if ctrl else 1.0
    rail_boost = float(np.mean(ctrl["rail_boost"])) if ctrl else 0.0

    v_rail, gate = _rail_and_gate(x, fs_os, p, True, starve_scale, rail_boost)
    v_rail = np.clip(v_rail, 0.08, 1.5)
    beta = 0.30 * (1.0 - v_rail)
    g = (1.0 + 11.0 * b) * clip_scale
    thresh = v_rail
    stat = np.tanh(beta / np.maximum(thresh, 1e-6))
    y = np.tanh((g * x + beta) / np.maximum(thresh, 1e-6)) - stat

    # 2-pole DC blocker, then sputter gate, then soft deadzone.
    y = _dc_block(_dc_block(y, fs_os), fs_os)
    s = p.sputter_gate / 100.0
    dz = 0.02 + 0.10 * s * w
    y = y * gate
    y = y * (np.abs(y) / dz) / (1.0 + np.abs(y) / dz)
    # Digital-zero noise guard.
    y[np.abs(y) < 10.0 ** (-78.0 / 20.0)] = 0.0
    return y


def _sub_branch(x: np.ndarray, fs_os: float, p: PoleBParams, f0_os: np.ndarray,
                guard_os: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (sub_mix, naive_sub, protected_sub) for the SUB guard audit."""
    hpf = np.clip(p.sub_hpf, 32.0, 80.0)
    x_hp = signal.sosfilt(proto.dc_block_sos(fs_os), x)
    # 4-pole ZDF HPF guard (two 2nd-order sections).
    sos_h = signal.butter(2, hpf, btype="highpass", fs=fs_os, output="sos")
    x_hp = signal.sosfilt(sos_h, signal.sosfilt(sos_h, x_hp))

    ax = signal.hilbert(x_hp)
    env = np.abs(ax)
    theta = np.unwrap(np.angle(ax))
    s_sub = env * np.sin(0.5 * theta)
    # Naive divider has no HPF and keeps the destructive 20.6 Hz content.
    ana_x = signal.hilbert(x)
    naive = np.abs(ana_x) * np.sin(0.5 * np.unwrap(np.angle(ana_x)))
    harm = env * (0.5 * np.sin(2.0 * theta) + (1.0 / 3.0) * np.sin(3.0 * theta))
    harm = harm / 0.8333

    w_low = np.clip(0.5 * (1.0 - np.tanh((np.clip(f0_os, 20.0, 1000.0) - 58.0) / 2.0)) + guard_os, 0.0, 1.0)
    sub_mix = (1.0 - w_low) * s_sub + w_low * harm
    # Mandatory post-filter of the sub branch: 4-pole HPF(ADV_SUB_HPF) + LPF.
    sos_out = signal.butter(2, hpf, btype="highpass", fs=fs_os, output="sos")
    sub_mix = signal.sosfilt(sos_out, signal.sosfilt(sos_out, sub_mix))
    sos_lp = signal.butter(2, 240.0, btype="lowpass", fs=fs_os, output="sos")
    sub_mix = signal.sosfilt(sos_lp, sub_mix)
    return sub_mix, naive, s_sub


def boil_mode_sub(x: np.ndarray, fs_os: float, p: PoleBParams, ctrl: Optional[dict],
                  f0_os: np.ndarray) -> np.ndarray:
    b = p.core_boil / 100.0
    w = p.core_weight / 100.0
    guard = _to_os(ctrl["guard"], p.oversampling, len(x)) if ctrl else 0.0
    sub_mix, _, _ = _sub_branch(x, fs_os, p, f0_os, guard)
    # Register-safe input for the CMOS fuzz: the same 4-pole HPF guard keeps the
    # destructive sub-fundamental out of the direct branch as well.
    hpf = np.clip(p.sub_hpf, 32.0, 80.0)
    sos_h = signal.butter(2, hpf, btype="highpass", fs=fs_os, output="sos")
    x_hp = signal.sosfilt(sos_h, signal.sosfilt(sos_h, x))
    # +1 oct Green-Ringer-like rectifier.
    x_bp = signal.sosfilt(signal.butter(4, [120.0, 2000.0], btype="bandpass", fs=fs_os, output="sos"), x)
    rect = _dc_block(np.abs(x_bp), fs_os)
    o = np.clip(p.sub_oct_up / 100.0, 0.0, 1.0)
    u_sub = (1.0 - o) * sub_mix + o * rect
    f_cmos = np.tanh((1.0 + 7.0 * b) * x_hp)
    y = (1.0 - w) * f_cmos + w * u_sub
    return y


def boil_mode_fold(x: np.ndarray, fs_os: float, p: PoleBParams, ctrl: Optional[dict]) -> np.ndarray:
    w = p.core_weight / 100.0
    clip_scale = _to_os(ctrl["clip_scale"], p.oversampling, len(x)) if ctrl else 1.0
    drive = (1.0 + 7.0 * w) * float(np.mean(clip_scale)) if np.isscalar(clip_scale) else (1.0 + 7.0 * w) * clip_scale
    if p.fold_kind == "sine":
        f, F = sine_folder(x, drive, p.fold_sym, k=0.8 + 0.7 * w)
    else:
        f, F = lockhart_folder(x, drive, p.fold_sym)
    y = adaa1_pair(x, f, F)
    return _dc_block(y, fs_os)


# ---------------------------------------------------------------------------
# CORE, routing and the shared OS chain
# ---------------------------------------------------------------------------


def _lr4_split(x: np.ndarray, fs: float, fc: float) -> Tuple[np.ndarray, np.ndarray]:
    fc = float(np.clip(fc, 40.0, min(1400.0, fs * 0.45)))
    sos = signal.butter(2, fc, btype="lowpass", fs=fs, output="sos")
    lp = signal.sosfilt(sos, signal.sosfilt(sos, x))
    sos_h = signal.butter(2, fc, btype="highpass", fs=fs, output="sos")
    hp = signal.sosfilt(sos_h, signal.sosfilt(sos_h, x))
    return lp, hp


def _core_branch(h: np.ndarray, fs_os: float) -> np.ndarray:
    y = signal.sosfilt(signal.butter(2, 800.0, btype="highpass", fs=fs_os, output="sos"), h)
    y = signal.sosfilt(proto.peaking_sos(2200.0, 1.0, 3.0, fs_os), y)
    y = signal.sosfilt(signal.butter(2, 3000.0, btype="lowpass", fs=fs_os, output="sos"), y)
    return 0.5 * (y + np.concatenate(([y[0]], y[:-1])))


def _boil_total(x: np.ndarray, fs_os: float, p: PoleBParams, ctrl: Optional[dict],
                f0_os: np.ndarray) -> np.ndarray:
    lp, hp = _lr4_split(x, fs_os, p.core_xover)
    c = float(np.clip(p.core_core / 100.0, 0.0, 1.0))
    if ctrl is not None:
        c = float(np.clip(c + float(np.mean(ctrl["core_boost"])), 0.0, 1.0))
    u_b = lp + (1.0 - c) * hp
    if p.core_fuzz_mode == 0:
        wet = boil_mode_boil(u_b, fs_os, p, ctrl)
    elif p.core_fuzz_mode == 1:
        wet = boil_mode_sub(u_b, fs_os, p, ctrl, f0_os)
    else:
        wet = boil_mode_fold(u_b, fs_os, p, ctrl)
    wet = signal.sosfilt(proto._anti_fizz_sos(p.fuzz_tone, fs_os), wet)
    core = _core_branch(hp, fs_os)
    total = wet + c * core
    return total * (10.0 ** (p.boil_gain_db / 20.0))


def _clank_os(up: np.ndarray, fs_os: float, p: PoleBParams, pole_a: proto.PoleAPreset,
              ctrl: Optional[dict]) -> np.ndarray:
    c = float(np.clip(pole_a.core_clank / 100.0, 0.0, 1.0))
    if c <= 1e-9:
        return up.copy()
    a = float(np.clip(pole_a.clank_asym / 100.0, 0.0, 1.0))
    k = float(np.clip(pole_a.clank_knee / 100.0, 0.0, 1.0))
    drive_mod = float(np.mean(ctrl["riff_drive"] * ctrl["clip_scale"])) if ctrl else 1.0
    g = (1.0 + 9.0 * c) * drive_mod
    gp = float(max(g * (1.0 + a), 1e-4))
    gn = float(max(g * (1.0 - a), 1e-4))
    env, level = proto._bias_envelope(up, pole_a.clank_sag, fs_os)
    bias = 0.25 * a * (1.0 - np.tanh(env / 0.08)) * level
    wet = proto.adaa1_biased(up, bias, gp, gn, k)
    wet = signal.sosfilt(proto._anti_fizz_sos(pole_a.fizz_lpf_hz, fs_os), wet)
    wet = _dc_block(wet, fs_os)
    return wet / (1.0 + 9.0 * c)


def process_chain(x: np.ndarray, fs: float, preset: PoleBPreset,
                  register_mode: Optional[int] = None,
                  features: Optional[dict] = None,
                  wet_only: bool = False) -> np.ndarray:
    """Full Pole A (2B curve) + Pole B + CORE + RegisterBrain chain."""
    p = preset.b
    pole_a = preset.pole_a
    if register_mode is not None:
        p = PoleBParams(**{**asdict(p), "core_register": int(register_mode)})
    x = np.asarray(x, dtype=np.float64)
    s = proto.stage0(x, fs, pole_a, with_gate=True)

    feats = features if features is not None else analyze_register(s, fs)
    weights = register_weights(feats, p)
    ctrl = register_controls(weights, p)
    hop_times = np.asarray(feats["times_s"])
    t_base = np.arange(len(s), dtype=np.float64) / fs
    ctrl_base = {k: np.interp(t_base, hop_times, v) for k, v in ctrl.items()}
    f0_os_src = np.interp(t_base, hop_times, _root_f0(weights["f0"]))

    R = max(1, int(p.oversampling))
    fs_os = fs * R

    # CLANK pre-tone at base rate, then one shared HIIR-style OS domain.
    if p.core_clank_on:
        pre = signal.sosfilt(proto.one_pole_hpf_sos(proto.pre_hpf_fc(pole_a), fs), s)
        dip = proto.tight_dip_db(pole_a)
        if dip != 0.0:
            pre = signal.sosfilt(proto.peaking_sos(250.0, 1.0, dip, fs), pre)
        lead_cut = float(np.mean(ctrl_base["lead_bell_cut"]))
        bell_gain = max(0.0, 12.0 * (pole_a.core_clank / 100.0) - lead_cut)
        pre = signal.sosfilt(proto.peaking_sos(pole_a.clank_freq_hz, 1.0, bell_gain, fs), pre)
    else:
        pre = s

    up = signal.resample_poly(pre, R, 1) if R > 1 else pre
    n_os = len(up)
    f0_os = np.interp(np.arange(n_os) / R, np.arange(len(f0_os_src)), f0_os_src)

    clank = _clank_os(up, fs_os, p, pole_a, ctrl) if p.core_clank_on else up

    if p.core_boil_on:
        if p.stack_order == 0:
            wet = _boil_total(clank, fs_os, p, ctrl, f0_os)
        elif p.stack_order == 1:
            wet = _clank_os(_boil_total(up, fs_os, p, ctrl, f0_os), fs_os, p, pole_a, ctrl)
        else:
            b = _boil_total(up, fs_os, p, ctrl, f0_os)
            if p.core_clank_on:
                wet = 0.5 * clank + 0.5 * b
            else:
                wet = b
    else:
        wet = clank

    if p.core_clank_on and p.core_boil_on:
        wet = wet * (10.0 ** (STACK_TRIM_DB.get(int(p.stack_order), 0.0) / 20.0))

    # SYS_MIX strictly inside the oversampled domain.
    mixed = wet if wet_only else (1.0 - p.sys_mix / 100.0) * up + (p.sys_mix / 100.0) * wet
    if p.core_clank_on and p.sys_mix < 100.0:
        mixed = (1.0 - p.sys_mix / 100.0) * 0.5 * (up + np.concatenate(([up[0]], up[:-1]))) + (
            p.sys_mix / 100.0
        ) * wet
    out = signal.resample_poly(mixed, 1, R)[: len(x)] if R > 1 else mixed

    push = 10.0 ** (pole_a.core_push_db / 20.0)
    out = out * push
    out = proto.amp_interface(out, fs, pole_a.amp_profile)
    out = out * (10.0 ** (p.preset_trim_db / 20.0))
    return out


# ---------------------------------------------------------------------------
# Probes used by the validator
# ---------------------------------------------------------------------------


def silence_probe(fs: float = 48000.0, n: int = 4800) -> dict:
    """Sweep all BOIL/SUB/FOLD asymmetries on a digital zero."""
    x = np.zeros(n)
    peak = 0.0
    dc = 0.0
    for mode in (0, 1, 2):
        for boil in (0.0, 50.0, 100.0):
            for weight in (0.0, 50.0, 100.0):
                p = PoleBParams(core_fuzz_mode=mode, core_boil=boil, core_weight=weight,
                                starve_volt=25.0, sputter_gate=100.0, fold_sym=100.0,
                                sys_mix=100.0, core_clank_on=False, core_boil_on=True,
                                reg_sens=100.0)
                preset = PoleBPreset("silence", _a1_base(amp_profile=3), p)
                y = process_chain(x, fs, preset)
                peak = max(peak, float(np.max(np.abs(y))))
                dc = max(dc, abs(float(np.mean(y))))
    return {"peak_dbfs": 20.0 * math.log10(peak) if peak > 0 else -1000.0, "dc_abs": dc,
            "pass": peak < 10.0 ** (-120.0 / 20.0) and dc < 1e-12}


def phase_probe(fs: float = 48000.0) -> dict:
    """50/50 phase comb in the shared 4x domain + CORE reconstruction."""
    clank = proto.phase_comb_ripple(fs, core_clank=100.0, mix=50.0)
    n = 65536
    imp = np.zeros(n)
    imp[4096] = 1e-3
    up = signal.resample_poly(imp, 4, 1)
    lp, hp = _lr4_split(up, fs * 4, 650.0)
    recon = signal.resample_poly(lp + hp, 1, 4)[:n]
    freqs = np.fft.rfftfreq(n, 1.0 / fs)
    mag = 20.0 * np.log10(np.abs(np.fft.rfft(recon)) / 1e-3 + 1e-30)
    band = (freqs >= 100.0) & (freqs <= 14000.0)
    core_ripple = float(mag[band].max() - mag[band].min())
    ripple = max(float(clank["ripple_db"]), core_ripple)
    return {"clank_ripple_db": round(float(clank["ripple_db"]), 4),
            "core_reconstruction_ripple_db": round(core_ripple, 4),
            "ripple_db": round(ripple, 4), "pass": ripple < 0.5}


def sub_guard_probe(fs: float = 48000.0) -> dict:
    out = {}
    real = [p for p in sorted((ROOT / "user" / "gtr audio").glob("*.wav")) if "Riff C#" in p.name]
    cases = [
        ("synth_ultralow_E1_48k.wav", TEST_INPUTS / "synth_ultralow_E1_48k.wav", 41.2, "guard"),
        ("synth_riff_A1_48k.wav", TEST_INPUTS / "synth_riff_A1_48k.wav", 82.4, "sub_present"),
    ]
    if real:
        cases.insert(1, ("live_riff_cs.wav", real[0], 34.5, "guard"))
    ok = True
    for name, path, f_nom, kind in cases:
        x, sr = sf.read(path, always_2d=False)
        x = np.asarray(x, dtype=np.float64)
        if x.ndim > 1:
            x = x.mean(axis=1)
        x = x[: sr * 12]
        R = 4
        up = signal.resample_poly(x, R, 1)
        fs_os = sr * R
        p = PoleBParams(core_fuzz_mode=1, core_weight=70.0, sub_hpf=40.0, sub_oct_up=0.0,
                        core_clank_on=False, core_boil_on=True, core_boil=70.0)
        preset = PoleBPreset("sub", _a1_base(amp_profile=3), p)
        s = proto.stage0(x, sr, preset.pole_a)
        feats = analyze_register(s, sr)
        weights = register_weights(feats, p)
        ctrl = register_controls(weights, p)
        t = np.arange(len(x)) / sr
        guard = np.interp(t, feats["times_s"], ctrl["guard"])
        f0 = np.interp(t, feats["times_s"], _root_f0(weights["f0"]))
        f0_os = np.interp(np.arange(len(up)) / R, np.arange(len(x)), f0)
        guard_os = np.interp(np.arange(len(up)) / R, np.arange(len(x)), guard)
        sub_mix, naive, s_sub = _sub_branch(up, fs_os, p, f0_os, guard_os)
        y = signal.resample_poly(sub_mix, 1, R)[: len(x)]
        naive_l = signal.resample_poly(naive, 1, R)[: len(x)]
        e35 = rb_band_energy(y, sr, 0.0, 35.0)
        n35 = rb_band_energy(naive_l, sr, 0.0, 35.0)
        suppression = 10.0 * math.log10((n35 + 1e-18) / (e35 + 1e-18))
        f_sub = f_nom / 2.0
        sub_present = rb_band_energy(y, sr, max(20.0, f_sub * 0.8), f_sub * 1.25)
        row = {
            "file": name,
            "f0_hz": f_nom,
            "kind": kind,
            "energy_below_35_pct": round(100.0 * e35, 4),
            "naive_energy_below_35_pct": round(100.0 * n35, 4),
            "suppression_db": round(suppression, 3),
            "suboctave_band_pct": round(100.0 * sub_present, 4),
        }
        if kind == "guard":
            row["pass"] = (100.0 * e35 < 2.0) and suppression >= 20.0
        else:
            # Above 65 Hz the honest sub-octave must remain measurable.
            row["pass"] = 100.0 * sub_present > 0.5
        ok = ok and row["pass"]
        out[name] = row
    out["pass"] = ok
    return out


def rb_band_energy(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    return rb_band_energy_from_metrics(x, sr, lo, hi)


def rb_band_energy_from_metrics(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    n = len(x)
    if n < 16:
        return 0.0
    w = np.hanning(n)
    p = np.abs(np.fft.rfft(x * w)) ** 2
    f = np.fft.rfftfreq(n, 1.0 / sr)
    band = (f >= lo) & (f < hi)
    total = float(np.sum(p))
    return float(np.sum(p[band]) / total) if total > 0 else 0.0


def fold_compare(fs: float = 48000.0) -> dict:
    from reamp_bench import two_tone_asr_db, ultra_hf_percent

    x = sf.read(TEST_INPUTS / "synth_twotone_asr_48k.wav", always_2d=False)[0]
    x = np.asarray(x, dtype=np.float64)
    result = {}
    for kind in ("lockhart", "sine"):
        p = PoleBParams(core_fuzz_mode=2, core_weight=60.0, fold_kind=kind, sys_mix=100.0,
                        core_clank_on=False, core_boil_on=True, fold_sym=30.0,
                        core_register=0)
        preset = PoleBPreset("fold", _a1_base(amp_profile=3), p)
        y = process_chain(x, fs, preset)
        result[kind] = {
            "asr_db": round(two_tone_asr_db(y, fs), 3),
            "ultra_hf_pct": round(ultra_hf_percent(y, fs), 4),
            "rms_dbfs": round(20.0 * math.log10(max(float(np.sqrt(np.mean(y * y))), 1e-12)), 3),
            "ops_per_sample": 9 if kind == "sine" else 28,
            "peak": float(np.max(np.abs(y))),
        }
    winner = min(result, key=lambda k: (result[k]["asr_db"], result[k]["ops_per_sample"]))
    result["winner"] = winner
    result["pass"] = all(math.isfinite(v["peak"]) for v in (result["lockhart"], result["sine"]))
    return result


def stack_order_probe(fs: float = 48000.0) -> dict:
    x, sr = sf.read(TEST_INPUTS / "synth_riff_A1_48k.wav", always_2d=False)
    x = np.asarray(x, dtype=np.float64)
    outs = {}
    for order in (0, 1, 2):
        p = PoleBParams(core_fuzz_mode=0, core_boil=70.0, core_weight=60.0, core_core=45.0,
                        core_clank_on=True, core_boil_on=True, stack_order=order,
                        sys_mix=100.0, core_register=1)
        preset = PoleBPreset("stack", _a1_base(amp_profile=3), p)
        y = process_chain(x, sr, preset)
        outs[order] = y
    rms = {k: float(np.sqrt(np.mean(v * v))) for k, v in outs.items()}
    db = {k: 20.0 * math.log10(max(v, 1e-12)) for k, v in rms.items()}
    diffs = {}
    for a, b in ((0, 1), (0, 2), (1, 2)):
        n = min(len(outs[a]), len(outs[b]))
        diffs[f"{a}v{b}"] = float(np.max(np.abs(outs[a][:n] - outs[b][:n])))
    ok = all(d > 1e-2 for d in diffs.values()) and (max(db.values()) - min(db.values()) <= 3.0)
    return {"rms_dbfs": {str(k): round(v, 3) for k, v in db.items()},
            "max_abs_diff": diffs, "spread_db": round(max(db.values()) - min(db.values()), 3),
            "pass": ok}


# ---------------------------------------------------------------------------
# CLI audition renderer
# ---------------------------------------------------------------------------


def render_file(src: Path, dst: Path, preset: PoleBPreset, register_mode: Optional[int] = None) -> dict:
    x, fs = sf.read(src, always_2d=False)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    y = process_chain(x, fs, preset, register_mode=register_mode)
    dst.parent.mkdir(parents=True, exist_ok=True)
    sf.write(dst, y.astype(np.float32), int(fs), subtype="FLOAT")
    return {"out": str(dst), "frames": len(y),
            "peak_dbfs": 20.0 * math.log10(max(float(np.max(np.abs(y))), 1e-30))}


def main() -> int:
    parser = argparse.ArgumentParser(description="TENEBRAE 3A Pole B prototype")
    parser.add_argument("--in", dest="input")
    parser.add_argument("--out")
    parser.add_argument("--preset", choices=sorted(PRESETS), default="B1")
    parser.add_argument("--register", type=int, choices=(0, 1, 2), default=None)
    parser.add_argument("--fold-kind", choices=("lockhart", "sine"), default=None)
    parser.add_argument("--json")
    args = parser.parse_args()
    if not args.input or not args.out:
        parser.print_help()
        return 2
    preset = PRESETS[args.preset]
    if args.fold_kind:
        preset = PoleBPreset(preset.name, preset.pole_a,
                             PoleBParams(**{**asdict(preset.b), "fold_kind": args.fold_kind}))
    result = render_file(Path(args.input), Path(args.out), preset, args.register)
    text = json.dumps(result)
    print(text)
    if args.json:
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
