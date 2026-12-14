#!/usr/bin/env python3
"""TENEBRAE Iteration 2A - Pole A Python prototype (DI Sculpt + CLANK + PUSH + Amp Interface).

This module is the calibration reference for the future C++20 implementation.
Linear sections use bilinear/prewarped biquads equivalent to the Cytomic TPT/ZDF
SVF response; nonlinear sections use the RFC 1A LED-like clipper with a
corrected continuous antiderivative and ADAA1 in double precision.

Nothing here is imported by the plugin. Run ``python proto_clank_2a.py --help``
for audition rendering.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
TEST_INPUTS = ROOT / "data" / "test_inputs"
AUDITION = ROOT / "data" / "iter_2a"

DBFS_FLOOR = -160.0
EPS = 1e-12

# ---------------------------------------------------------------------------
# Presets
# ---------------------------------------------------------------------------


@dataclass
class PoleAPreset:
    name: str = "flat"
    core_tight: float = 50.0
    core_clank: float = 50.0
    core_push_db: float = 0.0
    sys_mix: float = 100.0
    dehum_mix: float = 50.0
    dehum_voice: int = 0  # 0 P90, 1 Single, 2 Bass VI
    input_trim_db: float = 0.0
    gate_enable: bool = True
    gate_thresh_db: float = -54.0
    gate_release_ms: float = 60.0
    pick_attack: float = 35.0
    mud_cut: float = 35.0
    tight_freq_link: bool = True
    # "2a" keeps the historical 2A calibration reference; "2b" selects the
    # production TIGHT curve `50 + 500*t^1.42` plus the >65% lower-mid dip.
    tight_curve: str = "2a"
    hpf_manual_hz: float = 180.0
    clank_freq_hz: float = 1700.0
    clank_asym: float = 35.0
    clank_knee: float = 45.0
    fizz_lpf_hz: float = 5500.0
    clank_sag: float = 50.0
    amp_profile: int = 3  # 0 Modern, 1 Dark, 2 Crunch, 3 Flat
    oversampling: int = 4
    output_trim_db: float = 0.0


A1_LOATHE_CLANK = PoleAPreset(
    name="A1_loathe_clank",
    core_tight=65.0,
    core_clank=55.0,
    core_push_db=6.0,
    dehum_mix=100.0,
    dehum_voice=2,  # Bass VI
    mud_cut=45.0,
    pick_attack=45.0,
    fizz_lpf_hz=5800.0,
    clank_asym=35.0,
    clank_knee=45.0,
    clank_sag=50.0,
    amp_profile=0,
)

A2_MODERN_TIGHT_BOOST = PoleAPreset(
    name="A2_tight_boost",
    core_tight=80.0,
    core_clank=30.0,
    core_push_db=12.0,
    dehum_mix=100.0,
    dehum_voice=1,  # Single
    mud_cut=55.0,
    pick_attack=50.0,
    fizz_lpf_hz=6200.0,
    clank_asym=30.0,
    clank_knee=50.0,
    clank_sag=45.0,
    amp_profile=0,
)

A3_EXTREME_PUSH = PoleAPreset(
    name="A3_extreme_push",
    core_tight=75.0,
    core_clank=80.0,
    core_push_db=18.0,
    dehum_mix=100.0,
    dehum_voice=0,  # P90
    mud_cut=50.0,
    pick_attack=45.0,
    fizz_lpf_hz=6000.0,
    clank_asym=60.0,
    clank_knee=70.0,
    clank_sag=70.0,
    amp_profile=0,
)

PRESETS = {
    "A1": A1_LOATHE_CLANK,
    "A2": A2_MODERN_TIGHT_BOOST,
    "A3": A3_EXTREME_PUSH,
}

VOICE_NAMES = ["P90", "Single", "Bass VI"]

# De-Humbucker analog profiles. The source resonance is calibrated to 2.1 kHz
# (loaded humbucker + cable) instead of the 3.0 kHz placeholder in RFC 1A.
DEHUM_SOURCE = {"fp": 2100.0, "Qp": 1.05, "fz": 20000.0, "Qz": 0.707}
DEHUM_VOICES = [
    {"fp": 3900.0, "Qp": 1.80, "fz": 20000.0, "Qz": 0.707},  # P90
    {"fp": 4800.0, "Qp": 2.40, "fz": 20000.0, "Qz": 0.707},  # Single
    {"fp": 3300.0, "Qp": 1.40, "fz": 20000.0, "Qz": 0.707},  # Bass VI (calibrated for 2.8 kHz peak)
]

CLIPPER_KNEE = 0.0  # informational: LED threshold is implicit in clamp(u,-1,1)


# ---------------------------------------------------------------------------
# Biquad helpers (bilinear / prewarped; matches TPT SVF magnitude response)
# ---------------------------------------------------------------------------


def _sos(b: Iterable[float], a: Iterable[float]) -> np.ndarray:
    return signal.tf2sos(np.asarray(b, dtype=np.float64), np.asarray(a, dtype=np.float64))


def peaking_sos(fc: float, q: float, gain_db: float, fs: float) -> np.ndarray:
    a_gain = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * min(fc, fs * 0.49) / fs
    alpha = math.sin(w0) / (2.0 * max(q, 1e-3))
    cw = math.cos(w0)
    b = [1.0 + alpha * a_gain, -2.0 * cw, 1.0 - alpha * a_gain]
    a = [1.0 + alpha / a_gain, -2.0 * cw, 1.0 - alpha / a_gain]
    return _sos(b, a)


def lowshelf_sos(fc: float, gain_db: float, fs: float) -> np.ndarray:
    a_gain = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * min(fc, fs * 0.49) / fs
    alpha = math.sin(w0) / 2.0 * math.sqrt((a_gain + 1.0 / a_gain) * (1.0 / 1.0 - 1.0) + 2.0)
    cw = math.cos(w0)
    two_sqrt_a_alpha = 2.0 * math.sqrt(a_gain) * alpha
    b0 = a_gain * ((a_gain + 1) - (a_gain - 1) * cw + two_sqrt_a_alpha)
    b1 = 2 * a_gain * ((a_gain - 1) - (a_gain + 1) * cw)
    b2 = a_gain * ((a_gain + 1) - (a_gain - 1) * cw - two_sqrt_a_alpha)
    a0 = (a_gain + 1) + (a_gain - 1) * cw + two_sqrt_a_alpha
    a1 = -2 * ((a_gain - 1) + (a_gain + 1) * cw)
    a2 = (a_gain + 1) + (a_gain - 1) * cw - two_sqrt_a_alpha
    return _sos([b0 / a0, b1 / a0, b2 / a0], [1.0, a1 / a0, a2 / a0])


def one_pole_lpf_sos(fc: float, fs: float) -> np.ndarray:
    return signal.butter(1, min(fc, fs * 0.49), btype="lowpass", fs=fs, output="sos")


def one_pole_hpf_sos(fc: float, fs: float) -> np.ndarray:
    return signal.butter(1, max(fc, 10.0), btype="highpass", fs=fs, output="sos")


def dc_block_sos(fs: float) -> np.ndarray:
    return signal.butter(2, 20.0, btype="highpass", fs=fs, output="sos")


def dehum_sos(m: float, voice: int, fs: float) -> np.ndarray:
    m = float(np.clip(m, 0.0, 1.0))
    src = DEHUM_SOURCE
    dst = DEHUM_VOICES[int(np.clip(voice, 0, 2))]
    fp = src["fp"] * (dst["fp"] / src["fp"]) ** m
    qp = src["Qp"] * (dst["Qp"] / src["Qp"]) ** m
    fz = src["fz"] * (dst["fz"] / src["fz"]) ** m
    qz = src["Qz"] * (dst["Qz"] / src["Qz"]) ** m
    fp = min(fp, fs * 0.49)
    fz = min(fz, fs * 0.49)
    # Prewarped analog frequencies for the bilinear transform.
    wp = 2.0 * fs * math.tan(math.pi * fp / fs)
    wz = 2.0 * fs * math.tan(math.pi * fz / fs)
    gain = (wp ** 2) / (wz ** 2)
    num = [gain, gain * wz / qz, gain * wz ** 2]
    den = [1.0, wp / qp, wp ** 2]
    b, a = signal.bilinear(num, den, fs)
    return _sos(b, a)


# ---------------------------------------------------------------------------
# Envelopes and dynamics
# ---------------------------------------------------------------------------


def _onepole_coeff(tau_ms: float, fs: float) -> float:
    tau = max(tau_ms, 1e-3) * 0.001
    return 1.0 - math.exp(-1.0 / (tau * fs))


def envelope_fast_release(x: np.ndarray, attack_ms: float, release_ms: float, fs: float) -> np.ndarray:
    """Fast-attack / slow-release envelope approximation via max of two one-poles."""
    attack = _onepole_coeff(attack_ms, fs)
    release = _onepole_coeff(release_ms, fs)
    mag = np.abs(x)
    env_a = signal.lfilter([attack], [1.0, attack - 1.0], mag)
    env_r = signal.lfilter([release], [1.0, release - 1.0], mag)
    return np.maximum(env_a, env_r)


def input_gate(x: np.ndarray, fs: float, enabled: bool, thresh_db: float, release_ms: float) -> np.ndarray:
    if not enabled:
        return x
    thresh = 10.0 ** (thresh_db / 20.0)
    open_thresh = thresh * 10.0 ** (5.0 / 20.0)  # 5 dB hysteresis
    attack_coeff = _onepole_coeff(1.5, fs)
    release_coeff = _onepole_coeff(max(release_ms, 1.0), fs)
    det_attack = _onepole_coeff(0.5, fs)
    det_release = _onepole_coeff(max(release_ms, 5.0), fs)
    det = 0.0
    gain = 0.0
    out = np.empty_like(x)
    for i in range(len(x)):
        level = abs(x[i])
        if level > det:
            det += det_attack * (level - det)
        else:
            det += det_release * (level - det)
        target = 1.0 if det > (open_thresh if gain < 0.5 else thresh) else 0.0
        coeff = attack_coeff if target > gain else release_coeff
        gain += coeff * (target - gain)
        out[i] = x[i] * gain
    return out


def dynamic_tilt(x: np.ndarray, component: np.ndarray, gain_db: np.ndarray) -> np.ndarray:
    """Apply a time-varying peaking component: y = x + (10^(g/20)-1) * comp."""
    return x + (np.power(10.0, gain_db / 20.0) - 1.0) * component


# ---------------------------------------------------------------------------
# LED-like asymmetric clipper + ADAA1
# ---------------------------------------------------------------------------


def _clamp_antiderivative(u: np.ndarray) -> np.ndarray:
    """Continuous antiderivative of clamp(u, -1, 1), zero at zero.

    RFC 1A listed ``-u`` for ``u < -1``; the continuous branch is
    ``-u - 0.5``. This correction removes a unit jump at ``u = -1`` that would
    otherwise destroy ADAA1.
    """
    return np.where(u < -1.0, -u - 0.5, np.where(u <= 1.0, 0.5 * u * u, u - 0.5))


def _q(u: np.ndarray, knee: float) -> np.ndarray:
    return (1.0 - knee) * np.clip(u, -1.0, 1.0) + knee * np.tanh(u)


def _q_antiderivative(u: np.ndarray, knee: float) -> np.ndarray:
    # log(cosh(u)) = logaddexp(u, -u) - log(2); zero at u = 0.
    return (1.0 - knee) * _clamp_antiderivative(u) + knee * (np.logaddexp(u, -u) - math.log(2.0))


def _clipper_raw(x: np.ndarray, gp: float, gn: float, knee: float) -> np.ndarray:
    return np.where(x >= 0.0, _q(gp * x, knee), _q(gn * x, knee))


def _clipper_antiderivative(x: np.ndarray, gp: float, gn: float, knee: float) -> np.ndarray:
    return np.where(
        x >= 0.0,
        _q_antiderivative(gp * x, knee) / gp,
        _q_antiderivative(gn * x, knee) / gn,
    )


def clipper_biased(x: np.ndarray, bias: np.ndarray, gp: float, gn: float, knee: float) -> np.ndarray:
    fb = _clipper_raw(bias, gp, gn, knee)
    return _clipper_raw(x + bias, gp, gn, knee) - fb


def clipper_biased_antiderivative(x: np.ndarray, bias: np.ndarray, gp: float, gn: float, knee: float) -> np.ndarray:
    fb = _clipper_raw(bias, gp, gn, knee)
    return _clipper_antiderivative(x + bias, gp, gn, knee) - x * fb


def adaa1_biased(x: np.ndarray, bias: np.ndarray, gp: float, gn: float, knee: float) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    bias = np.asarray(bias, dtype=np.float64)
    y = np.empty_like(x)
    if len(x) == 0:
        return y
    y[0] = clipper_biased(x[:1], bias[:1], gp, gn, knee)[0]
    if len(x) == 1:
        return y
    dx = x[1:] - x[:-1]
    # Hold the bias constant over the sample interval: ADAA is only valid for a
    # fixed memoryless function, so a per-sample bias jump must not enter F.
    b_hold = bias[:-1]
    f1 = clipper_biased_antiderivative(x[1:], b_hold, gp, gn, knee)
    f0 = clipper_biased_antiderivative(x[:-1], b_hold, gp, gn, knee)
    mask = np.abs(dx) > 1e-5
    y[1:][mask] = (f1[mask] - f0[mask]) / dx[mask]
    mid = (x[1:] + x[:-1]) * 0.5
    y[1:][~mask] = clipper_biased(mid[~mask], b_hold[~mask], gp, gn, knee)
    return y


# ---------------------------------------------------------------------------
# Stage 0
# ---------------------------------------------------------------------------


def stage0(x: np.ndarray, fs: float, p: PoleAPreset, with_gate: bool = True) -> np.ndarray:
    y = signal.sosfilt(dc_block_sos(fs), x)
    y = y * (10.0 ** (p.input_trim_db / 20.0))
    if with_gate:
        y = input_gate(y, fs, p.gate_enable, p.gate_thresh_db, p.gate_release_ms)

    m = 1.0 - (1.0 - p.core_tight / 100.0) * (1.0 - p.dehum_mix / 100.0)
    y = signal.sosfilt(dehum_sos(m, p.dehum_voice, fs), y)
    y = signal.sosfilt(one_pole_lpf_sos(8000.0, fs), y)

    # Dynamic mud cut: full-gain bell contribution scaled by MUD_CUT and envelope.
    if p.mud_cut > 0.0:
        bell = peaking_sos(320.0, 0.90, -9.0, fs)
        component = signal.sosfilt(bell, y) - y
        env = envelope_fast_release(y, 3.0, 60.0, fs)
        r = np.tanh(env / 0.20)
        depth = -(p.mud_cut / 100.0) * r
        y = dynamic_tilt(y, component, depth)

    # In-line dynamic pick attack (peaking component, not parallel HPF).
    if p.pick_attack > 0.0:
        bell = peaking_sos(3200.0, 0.85, 9.0, fs)
        component = signal.sosfilt(bell, y) - y
        fast = envelope_fast_release(y, 0.2, 10.0, fs)
        slow = envelope_fast_release(y, 20.0, 120.0, fs)
        r = np.clip((fast - slow) / (fast + 1e-9), 0.0, 1.0) * np.tanh(fast / 0.25)
        gain_db = 9.0 * (p.pick_attack / 100.0) * r
        y = dynamic_tilt(y, component, gain_db)

    return y


def stage0_fr(fs: float, voice: int, dehum_mix: float = 100.0, core_tight: float = 100.0) -> Tuple[np.ndarray, np.ndarray]:
    """Impulse response of De-Humbucker + guard only (mud/pick/gate disabled)."""
    p = PoleAPreset(
        core_tight=core_tight,
        dehum_mix=dehum_mix,
        dehum_voice=voice,
        gate_enable=False,
        mud_cut=0.0,
        pick_attack=0.0,
    )
    n = 65536
    impulse = np.zeros(n)
    impulse[0] = 0.5
    ir = stage0(impulse, fs, p, with_gate=False)
    spectrum = np.fft.rfft(ir)
    freqs = np.fft.rfftfreq(n, 1.0 / fs)
    db = 20.0 * np.log10(np.abs(spectrum) / 0.5 + 1e-30)
    return freqs, db


# ---------------------------------------------------------------------------
# CLANK
# ---------------------------------------------------------------------------


def pre_hpf_fc(p: PoleAPreset) -> float:
    if p.tight_freq_link:
        t = np.clip(p.core_tight, 0.0, 100.0) / 100.0
        if getattr(p, "tight_curve", "2a") == "2b":
            # Iteration 2B production curve: 50..550 Hz, A1 321 Hz, A2 447 Hz.
            return 50.0 + 500.0 * t**1.42
        # 60..360 Hz, progressive taper: 65% -> ~280 Hz, 100% -> 360 Hz.
        return 60.0 + 300.0 * t**0.30
    return p.hpf_manual_hz


def tight_dip_db(p: PoleAPreset) -> float:
    """2B lower-mid dip: -2 dB @250 Hz only above TIGHT 65%."""
    if getattr(p, "tight_curve", "2a") != "2b":
        return 0.0
    tight = float(np.clip(p.core_tight, 0.0, 100.0))
    return -2.0 * (tight - 65.0) / 35.0 if tight > 65.0 else 0.0


def _anti_fizz_sos(fc: float, fs: float) -> np.ndarray:
    return signal.butter(2, min(fc, fs * 0.49), btype="lowpass", fs=fs, output="sos")


def _bias_envelope(x: np.ndarray, sag: float, fs: float) -> Tuple[np.ndarray, np.ndarray]:
    tau_ms = 80.0 * (1.0 - sag / 100.0) ** 2 + 2.0
    env = envelope_fast_release(x, 1.0, tau_ms, fs)
    level = np.clip(
        (env - 10.0 ** (-75.0 / 20.0)) / (10.0 ** (-60.0 / 20.0) - 10.0 ** (-75.0 / 20.0)),
        0.0,
        1.0,
    )
    return env, level


def clipper_curve(core_clank: float, asym: float, knee: float) -> dict:
    c = float(np.clip(core_clank / 100.0, 0.0, 1.0))
    a = float(np.clip(asym / 100.0, 0.0, 1.0))
    k = float(np.clip(knee / 100.0, 0.0, 1.0))
    g = 1.0 + 9.0 * c
    return {"c": c, "a": a, "k": k, "g": g, "gp": max(g * (1.0 + a), 1e-4), "gn": max(g * (1.0 - a), 1e-4)}


def clank_oversampled(
    x: np.ndarray,
    fs: float,
    p: PoleAPreset,
    os_factor: int = 4,
    use_adaa: bool = True,
    anti_fizz: bool = True,
    bypass_tone: bool = False,
) -> np.ndarray:
    """Pre-HPF -> Mid-Clank -> 4x clipper/ADAA -> anti-fizz -> PUSH."""
    c = np.clip(p.core_clank / 100.0, 0.0, 1.0)
    if bypass_tone:
        y = x
    else:
        y = signal.sosfilt(one_pole_hpf_sos(pre_hpf_fc(p), fs), x)
        dip = tight_dip_db(p)
        if dip != 0.0:
            y = signal.sosfilt(peaking_sos(250.0, 1.0, dip, fs), y)
        y = signal.sosfilt(peaking_sos(p.clank_freq_hz, 1.0, 12.0 * c, fs), y)

    if os_factor not in (1, 4):
        raise ValueError("prototype supports 1x or 4x")
    factor = int(os_factor)
    up = signal.resample_poly(y, factor, 1) if factor > 1 else y
    fs_os = fs * factor

    if c <= 1e-9:
        wet = up
    else:
        a = np.clip(p.clank_asym / 100.0, 0.0, 1.0)
        k = np.clip(p.clank_knee / 100.0, 0.0, 1.0)
        g = 1.0 + 9.0 * c
        gp = max(g * (1.0 + a), 1e-4)
        gn = max(g * (1.0 - a), 1e-4)
        env, level = _bias_envelope(up, p.clank_sag, fs_os)
        b0 = 0.25 * a
        r = np.tanh(env / 0.08)
        bias = b0 * (1.0 - r) * level
        if use_adaa:
            wet = adaa1_biased(up, bias, gp, gn, k)
        else:
            wet = clipper_biased(up, bias, gp, gn, k)

    if anti_fizz:
        wet = signal.sosfilt(_anti_fizz_sos(p.fizz_lpf_hz, fs_os), wet)
        # Post-clip DC blocker (RFC 6.4) keeps asymmetric rectification out of
        # the sub band before downsampling.
        wet = signal.sosfilt(dc_block_sos(fs_os), wet)

    dry = up
    if c > 1e-9 and use_adaa:
        # 2-tap FIR (1 + z^-1)/2 compensates the ADAA1 half-sample delay.
        dry = 0.5 * (up + np.concatenate(([up[0]], up[:-1])))

    mix = np.clip(p.sys_mix / 100.0, 0.0, 1.0)
    mixed = (1.0 - mix) * dry + mix * wet
    if factor > 1:
        mixed = signal.resample_poly(mixed, 1, factor)[: len(x)]
    y = mixed

    # Drive compensation: the LED clipper is level-normalized, so the CLANK
    # knob changes texture, not loudness. PUSH remains the only level control.
    if c > 1e-9:
        y = y / (1.0 + 9.0 * c)
    push = 10.0 ** (p.core_push_db / 20.0)
    return y * push


def clank_stage(x: np.ndarray, fs: float, p: PoleAPreset) -> np.ndarray:
    return clank_oversampled(x, fs, p, os_factor=p.oversampling, use_adaa=True, anti_fizz=True)


# ---------------------------------------------------------------------------
# Amp Interface profiles (2-3 ZDF sections + fixed trim)
# ---------------------------------------------------------------------------


@dataclass
class AmpProfile:
    name: str
    filters: List[Tuple[str, float, float, float]]
    trim_db: float


AMP_PROFILES = [
    AmpProfile("Modern (5150)", [("highpass", 130.0, 0.707, 0.0), ("lowshelf", 110.0, 0.0, -1.5), ("peaking", 2200.0, 1.0, 1.8)], 0.0),
    AmpProfile("Dark (Diezel)", [("highpass", 60.0, 0.707, 0.0), ("lowshelf", 90.0, 0.0, 2.0), ("peaking", 3200.0, 0.9, 2.2), ("lowpass", 8200.0, 0.707, 0.0)], -0.5),
    AmpProfile("Crunch (Marshall)", [("highpass", 85.0, 0.707, 0.0), ("peaking", 1200.0, 0.9, 3.0), ("lowpass", 6200.0, 0.707, 0.0)], 4.0),
    AmpProfile("Flat (Direct)", [], 0.0),
]


def amp_profile_sos(profile: AmpProfile, fs: float) -> Tuple[np.ndarray, float]:
    sections = []
    for kind, fc, q, gain in profile.filters:
        if kind == "highpass":
            sections.append(signal.butter(2, fc, btype="highpass", fs=fs, output="sos"))
        elif kind == "lowpass":
            sections.append(signal.butter(2, fc, btype="lowpass", fs=fs, output="sos"))
        elif kind == "peaking":
            sections.append(peaking_sos(fc, q, gain, fs))
        elif kind == "lowshelf":
            sections.append(lowshelf_sos(fc, gain, fs))
    if not sections:
        return np.zeros((0, 6)), profile.trim_db
    return np.vstack(sections), profile.trim_db


def amp_interface(x: np.ndarray, fs: float, profile_index: int) -> np.ndarray:
    profile = AMP_PROFILES[int(np.clip(profile_index, 0, len(AMP_PROFILES) - 1))]
    sos, trim = amp_profile_sos(profile, fs)
    y = signal.sosfilt(sos, x) if len(sos) else x
    return y * (10.0 ** (trim / 20.0))


# ---------------------------------------------------------------------------
# Full Pole A chain
# ---------------------------------------------------------------------------


def safety_limiter(x: np.ndarray, knee: float = 0.80, ceiling_db: float = -0.1) -> np.ndarray:
    ceiling = 10.0 ** (ceiling_db / 20.0)
    ax = np.abs(x)
    over = ax > knee
    if not np.any(over):
        return x
    y = x.copy()
    sign = np.sign(x[over])
    y[over] = sign * (knee + (ceiling - knee) * np.tanh((ax[over] - knee) / (ceiling - knee)))
    return y


def process_pole_a(x: np.ndarray, fs: float, p: PoleAPreset, limiter: bool = False) -> np.ndarray:
    y = stage0(x, fs, p, with_gate=True)
    y = clank_stage(y, fs, p)
    y = amp_interface(y, fs, p.amp_profile)
    if p.output_trim_db:
        y = y * (10.0 ** (p.output_trim_db / 20.0))
    if limiter:
        y = safety_limiter(y)
    return y


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


def phase_comb_ripple(fs: float, core_clank: float, mix: float = 50.0) -> dict:
    """Isolated OS + ADAA + 2-tap compensation response (no tone stack)."""
    n = 65536
    amp = 1e-3
    impulse = np.zeros(n)
    impulse[4096] = amp
    p = PoleAPreset(
        core_clank=core_clank,
        sys_mix=mix,
        clank_asym=0.0,
        clank_knee=45.0,
        clank_sag=50.0,
        oversampling=4,
    )
    y = clank_oversampled(impulse, fs, p, os_factor=4, use_adaa=True, anti_fizz=False, bypass_tone=True)
    spectrum = np.fft.rfft(y)
    freqs = np.fft.rfftfreq(n, 1.0 / fs)
    mag = 20.0 * np.log10(np.abs(spectrum) / amp + 1e-30)
    band = (freqs >= 100.0) & (freqs <= 14000.0)
    return {
        "core_clank": core_clank,
        "mix": mix,
        "ripple_db": float(mag[band].max() - mag[band].min()),
        "min_db": float(mag[band].min()),
        "max_db": float(mag[band].max()),
    }


def _twotone_signal(fs: float = 48000.0, seconds: float = 6.0) -> np.ndarray:
    path = TEST_INPUTS / "synth_twotone_asr_48k.wav"
    if path.exists():
        x, sr = sf.read(path, always_2d=False)
        if sr == fs:
            return np.asarray(x, dtype=np.float64)
    t = np.arange(int(fs * seconds)) / fs
    return 0.35 * (np.sin(2 * math.pi * 1000 * t) + np.sin(2 * math.pi * 1100 * t)) / 2.0


def filter_fr(sos: np.ndarray, fs: float, n: int = 65536) -> Tuple[np.ndarray, np.ndarray]:
    impulse = np.zeros(n)
    impulse[0] = 0.5
    ir = signal.sosfilt(sos, impulse)
    spectrum = np.fft.rfft(ir)
    freqs = np.fft.rfftfreq(n, 1.0 / fs)
    return freqs, 20.0 * np.log10(np.abs(spectrum) / 0.5 + 1e-30)


def stage0_source_fr(fs: float = 48000.0) -> Tuple[np.ndarray, np.ndarray]:
    """Loaded-humbucker source response (DEHUM_MIX = 0)."""
    return stage0_fr(fs, voice=0, dehum_mix=0.0, core_tight=0.0)


def alias_compare(fs: float = 48000.0) -> dict:
    from reamp_bench import two_tone_asr_db, ultra_hf_percent

    x = _twotone_signal(fs)
    p = PoleAPreset(
        core_clank=100.0,
        clank_asym=35.0,
        clank_knee=100.0,
        clank_sag=70.0,
        fizz_lpf_hz=5800.0,
        sys_mix=100.0,
    )

    def run(signal_in: np.ndarray, factor: int, adaa: bool, lpf: bool) -> np.ndarray:
        pp = PoleAPreset(**{**asdict(p), "oversampling": factor})
        return clank_oversampled(signal_in, fs, pp, os_factor=factor, use_adaa=adaa, anti_fizz=lpf, bypass_tone=True)

    y_1x = run(x, 1, False, False)
    y_4x = run(x, 4, False, False)
    y_4x_adaa = run(x, 4, True, False)
    y_4x_adaa_lpf = run(x, 4, True, True)

    # High-frequency control probe (same 300 Hz spacing, shifted to 7.0/7.3 kHz)
    # exposes aliasing that the 1 kHz file cannot fold into the audible band.
    t = np.arange(len(x)) / fs
    x_hf = 0.35 * (np.sin(2 * math.pi * 7000 * t) + np.sin(2 * math.pi * 7300 * t)) / 2.0
    hf_1x = run(x_hf, 1, False, False)
    hf_4x = run(x_hf, 4, False, False)
    hf_4x_adaa = run(x_hf, 4, True, False)
    hf_4x_adaa_lpf = run(x_hf, 4, True, True)

    return {
        "1x_no_adaa": {"asr_db": two_tone_asr_db(y_1x, fs), "ultra_hf_percent": ultra_hf_percent(y_1x, fs)},
        "4x_no_adaa": {"asr_db": two_tone_asr_db(y_4x, fs), "ultra_hf_percent": ultra_hf_percent(y_4x, fs)},
        "4x_adaa": {"asr_db": two_tone_asr_db(y_4x_adaa, fs), "ultra_hf_percent": ultra_hf_percent(y_4x_adaa, fs)},
        "4x_adaa_lpf": {
            "asr_db": two_tone_asr_db(y_4x_adaa_lpf, fs),
            "ultra_hf_percent": ultra_hf_percent(y_4x_adaa_lpf, fs),
        },
        "hf_control_7k": {
            "1x_no_adaa_asr_db": two_tone_asr_db(hf_1x, fs, 7000.0, 7300.0),
            "4x_no_adaa_asr_db": two_tone_asr_db(hf_4x, fs, 7000.0, 7300.0),
            "4x_adaa_asr_db": two_tone_asr_db(hf_4x_adaa, fs, 7000.0, 7300.0),
            "4x_adaa_lpf_asr_db": two_tone_asr_db(hf_4x_adaa_lpf, fs, 7000.0, 7300.0),
        },
    }


def dehum_fr_audit(fs: float = 48000.0) -> dict:
    out = {}
    for voice, name in enumerate(VOICE_NAMES):
        freqs, db = stage0_fr(fs, voice)
        band = (freqs >= 200.0) & (freqs <= 12000.0)
        fb = freqs[band]
        db_b = db[band]
        target = (fb >= 2600.0) & (fb <= 4300.0)
        peak_idx = int(np.argmax(db_b[target]))
        peak_freq = float(fb[target][peak_idx])
        peak_gain = float(db_b[target][peak_idx])
        at_21 = float(db[np.argmin(np.abs(freqs - 2100.0))])
        at_12k = float(db[np.argmin(np.abs(freqs - 12000.0))])
        at_16k = float(db[np.argmin(np.abs(freqs - 16000.0))])
        out[name] = {
            "peak_freq_hz": peak_freq,
            "peak_gain_db": peak_gain,
            "gain_2100hz_db": at_21,
            "gain_12000hz_db": at_12k,
            "gain_16000hz_db": at_16k,
            "hump_suppression_db": peak_gain - at_21,
        }
    return out


# ---------------------------------------------------------------------------
# CLI audition renderer
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="TENEBRAE 2A Pole A prototype")
    parser.add_argument("--in", dest="input")
    parser.add_argument("--out")
    parser.add_argument("--preset", choices=sorted(PRESETS) + ["flat"], default="A1")
    parser.add_argument("--amp-profile", type=int, default=None)
    parser.add_argument("--json")
    args = parser.parse_args()

    if not args.input or not args.out:
        parser.print_help()
        return 2

    x, fs = sf.read(args.input, always_2d=False)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    p = PoleAPreset(name="flat") if args.preset == "flat" else PRESETS[args.preset]
    if args.amp_profile is not None:
        p = PoleAPreset(**{**asdict(p), "amp_profile": int(args.amp_profile)})
    y = process_pole_a(x, fs, p)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_path, y.astype(np.float32), int(fs), subtype="FLOAT")
    result = {"preset": p.name, "frames": len(y), "peak_dbfs": 20.0 * math.log10(max(float(np.max(np.abs(y))), 1e-30))}
    text = json.dumps(result)
    print(text)
    if args.json:
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
