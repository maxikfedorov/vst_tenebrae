#!/usr/bin/env python3
"""Generate deterministic 48 kHz mono float32 synthetic test inputs for TENEBRAE.

The files complement live Customer DI captures and are intentionally synthetic:
they are suitable for CI, register coverage, aliasing/IMD probes and impulse
response checks. WAV files are written to ``data/test_inputs`` (gitignored);
the strict validation contract is written to
``docs/iterations/iter_1a/plots/iter_1a_synth_inputs.json``.

Run from the project root with the isolated environment::

    .venv/bin/python src/scripts/make_test_inputs.py
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
import struct
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "test_inputs"
REPORT = ROOT / "docs" / "iterations" / "iter_1a" / "plots" / "iter_1a_synth_inputs.json"

SR = 48_000
TWO_PI = 2.0 * math.pi

E1 = 41.203
RIFF_FREQS = (55.0, 61.735, 65.406, 73.416, 82.407)
CHORD_FREQS = (82.407, 123.471, 164.814, 185.0, 195.998, 246.942, 311.127)
LEAD_START = 493.883
LEAD_END = 880.0
TONE_A = 1000.0
TONE_B = 1100.0
SWEEP_START = 20.0
SWEEP_END = 20_000.0


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def edge_fade(x: np.ndarray, attack_s: float, release_s: float) -> np.ndarray:
    """Apply linear click-free edges without changing the interior."""
    y = np.array(x, dtype=np.float64, copy=True)
    attack = min(int(attack_s * SR), len(y) // 2)
    release = min(int(release_s * SR), len(y) // 2)
    if attack:
        y[:attack] *= np.linspace(0.0, 1.0, attack, endpoint=False)
    if release:
        y[-release:] *= np.linspace(1.0, 0.0, release, endpoint=False)
    return y


def deterministic_noise(n: int, seed: int) -> np.ndarray:
    """Small fixed PCG64 noise burst; no wall-clock or OS entropy is used."""
    return np.random.Generator(np.random.PCG64(seed)).uniform(-1.0, 1.0, n)


def additive_note(
    freq: float,
    duration_s: float,
    *,
    harmonics: int,
    rolloff: float,
    decay_base: float,
    decay_harmonic: float,
    phase: float = 0.0,
) -> np.ndarray:
    n = int(duration_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    y = np.zeros(n, dtype=np.float64)
    for h in range(1, harmonics + 1):
        if freq * h >= 0.45 * SR:
            break
        amplitude = h ** (-rolloff)
        envelope = np.exp(-t * (decay_base + decay_harmonic * (h - 1)))
        y += amplitude * envelope * np.sin(TWO_PI * freq * h * t + phase * h)
    return edge_fade(y, 0.002, 0.005)


def add_pick_transient(y: np.ndarray, seed: int, amount: float) -> np.ndarray:
    n = min(int(0.006 * SR), len(y))
    t = np.arange(n, dtype=np.float64) / SR
    noise = deterministic_noise(n, seed)
    burst = np.diff(noise, prepend=noise[0]) * np.exp(-t / 0.0015)
    y = np.array(y, dtype=np.float64, copy=True)
    y[:n] += amount * burst
    return y


def normalize(y: np.ndarray, peak: float) -> np.ndarray:
    current = float(np.max(np.abs(y)))
    if current == 0.0:
        raise ValueError("cannot normalize an all-zero signal")
    return y * (peak / current)


def make_ultralow() -> tuple[np.ndarray, dict]:
    duration_s = 12.0
    y = np.zeros(int(duration_s * SR), dtype=np.float64)
    for index, start_s in enumerate((0.25, 4.25, 8.25)):
        note = additive_note(
            E1,
            2.6,
            harmonics=14,
            rolloff=0.85,
            decay_base=0.55,
            decay_harmonic=0.24,
            phase=0.11 * index,
        )
        note = add_pick_transient(note, 0xE100 + index, 0.07)
        start = int(start_s * SR)
        y[start : start + len(note)] += note
    return normalize(y, 0.70).astype(np.float32), {
        "expected_fundamental_hz": E1,
        "note_starts_s": [0.25, 4.25, 8.25],
        "pause_windows_s": [[2.9, 4.2], [6.9, 8.2]],
    }


def make_riff() -> tuple[np.ndarray, dict]:
    duration_s = 10.0
    y = np.zeros(int(duration_s * SR), dtype=np.float64)
    pattern = (55.0, 55.0, 65.406, 55.0, 73.416, 55.0, 82.407, 61.735)
    step_s = 0.5
    note_s = 0.40
    for index in range(20):
        freq = pattern[index % len(pattern)]
        note = additive_note(
            freq,
            note_s,
            harmonics=10,
            rolloff=0.95,
            decay_base=5.2,
            decay_harmonic=1.3,
            phase=0.07 * index,
        )
        note = add_pick_transient(note, 0xA100 + index, 0.10)
        start = int(index * step_s * SR)
        y[start : start + len(note)] += note
    return normalize(y, 0.80).astype(np.float32), {
        "expected_fundamentals_hz": list(RIFF_FREQS),
        "step_s": step_s,
        "note_duration_s": note_s,
    }


def make_chord() -> tuple[np.ndarray, dict]:
    duration_s = 12.0
    y = np.zeros(int(duration_s * SR), dtype=np.float64)
    starts_s = (0.25, 4.25, 8.25)
    strum_step_s = 0.012
    for chord_index, start_s in enumerate(starts_s):
        for note_index, freq in enumerate(CHORD_FREQS):
            note = additive_note(
                freq,
                3.4,
                harmonics=8,
                rolloff=1.10,
                decay_base=0.70,
                decay_harmonic=0.28,
                phase=0.05 * (note_index + chord_index),
            )
            note = add_pick_transient(note, 0xC000 + 31 * chord_index + note_index, 0.035)
            start = int((start_s + note_index * strum_step_s) * SR)
            y[start : start + len(note)] += note
    return normalize(y, 0.80).astype(np.float32), {
        "expected_fundamentals_hz": list(CHORD_FREQS),
        "chord_name": "Em(add9)/maj7",
        "chord_starts_s": list(starts_s),
        "strum_step_s": strum_step_s,
    }


def make_lead() -> tuple[np.ndarray, dict]:
    duration_s = 12.0
    n = int(duration_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    glide = np.clip(t / 5.0, 0.0, 1.0)
    glide = glide * glide * (3.0 - 2.0 * glide)
    base = LEAD_START * (LEAD_END / LEAD_START) ** glide
    vibrato_depth = 0.012 * np.clip((t - 0.5) / 0.75, 0.0, 1.0)
    freq = base * (1.0 + vibrato_depth * np.sin(TWO_PI * 5.5 * t))
    phase = TWO_PI * np.cumsum(freq) / SR
    y = np.zeros(n, dtype=np.float64)
    for h in range(1, 7):
        y += h ** -1.2 * np.sin(h * phase + 0.13 * h)
    envelope = np.minimum(1.0, t / 0.02) * np.minimum(1.0, (duration_s - t) / 0.08)
    y *= envelope
    return normalize(y, 0.70).astype(np.float32), {
        "expected_fundamental_range_hz": [LEAD_START, LEAD_END],
        "vibrato_rate_hz": 5.5,
        "vibrato_depth": 0.012,
    }


def make_twotone() -> tuple[np.ndarray, dict]:
    duration_s = 10.0
    n = int(duration_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    y = 0.25 * np.sin(TWO_PI * TONE_A * t) + 0.25 * np.sin(TWO_PI * TONE_B * t)
    y = edge_fade(y, 0.010, 0.010)
    return y.astype(np.float32), {
        "expected_tones_hz": [TONE_A, TONE_B],
        "expected_peak": 0.5,
    }


def make_impulse() -> tuple[np.ndarray, dict]:
    duration_s = 10.0
    n = int(duration_s * SR)
    y = np.zeros(n, dtype=np.float64)
    impulse_index = int(0.5 * SR)
    y[impulse_index] = 1.0
    sweep_start_index = int(1.0 * SR)
    sweep_n = int(8.0 * SR)
    ts = np.arange(sweep_n, dtype=np.float64) / SR
    k = math.log(SWEEP_END / SWEEP_START) / 8.0
    phase = TWO_PI * SWEEP_START * (np.exp(k * ts) - 1.0) / k
    sweep = edge_fade(0.5 * np.sin(phase), 0.005, 0.005)
    y[sweep_start_index : sweep_start_index + sweep_n] += sweep
    return y.astype(np.float32), {
        "impulse_index": impulse_index,
        "impulse_value": 1.0,
        "sweep_start_index": sweep_start_index,
        "sweep_duration_s": 8.0,
        "sweep_range_hz": [SWEEP_START, SWEEP_END],
    }


def write_wav(name: str, data: np.ndarray) -> Path:
    """Write a canonical RIFF/IEEE-float32 WAV without a timestamped PEAK chunk.

    libsndfile may add a PEAK chunk containing the current time to float WAV
    files. That changes the file hash on every run, so the byte layout is
    written explicitly here: RIFF + 16-byte fmt (format 3) + data.
    """
    path = OUT / name
    samples = np.asarray(data, dtype="<f4")
    if samples.ndim != 1:
        raise ValueError("only mono signals are supported")
    payload = samples.tobytes(order="C")
    fmt = struct.pack(
        "<HHIIHH",
        3,              # WAVE_FORMAT_IEEE_FLOAT
        1,              # mono
        SR,
        SR * 4,         # byte rate
        4,              # block align
        32,             # bits per sample
    )
    with path.open("wb") as stream:
        stream.write(b"RIFF")
        stream.write(struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(payload)))
        stream.write(b"WAVE")
        stream.write(b"fmt ")
        stream.write(struct.pack("<I", len(fmt)))
        stream.write(fmt)
        stream.write(b"data")
        stream.write(struct.pack("<I", len(payload)))
        stream.write(payload)
    return path


def spectral_peak(x: np.ndarray, center_hz: float, tolerance_hz: float) -> tuple[float, float]:
    window = np.hanning(len(x))
    spectrum = np.abs(np.fft.rfft(x.astype(np.float64) * window))
    freqs = np.fft.rfftfreq(len(x), 1.0 / SR)
    mask = (freqs >= center_hz - tolerance_hz) & (freqs <= center_hz + tolerance_hz)
    indices = np.flatnonzero(mask)
    local = indices[int(np.argmax(spectrum[indices]))]
    return float(freqs[local]), float(spectrum[local])


def db_ratio(value: float, reference: float) -> float:
    if value <= 0.0 or reference <= 0.0:
        return -300.0
    return float(20.0 * math.log10(value / reference))


def validate_common(path: Path) -> tuple[np.ndarray, dict, list[dict]]:
    info = sf.info(str(path))
    x, sample_rate = sf.read(str(path), dtype="float32", always_2d=False)
    gates = [
        {"name": "sample_rate_48k", "status": "PASS" if sample_rate == SR else "FAIL", "detail": sample_rate},
        {"name": "mono", "status": "PASS" if info.channels == 1 else "FAIL", "detail": info.channels},
        {"name": "float32_wav", "status": "PASS" if info.subtype == "FLOAT" else "FAIL", "detail": info.subtype},
        {"name": "dtype_float32", "status": "PASS" if x.dtype == np.float32 else "FAIL", "detail": str(x.dtype)},
        {"name": "finite", "status": "PASS" if bool(np.isfinite(x).all()) else "FAIL", "detail": int(np.size(x) - np.isfinite(x).sum())},
        {"name": "peak_le_1", "status": "PASS" if float(np.max(np.abs(x))) <= 1.0 else "FAIL", "detail": float(np.max(np.abs(x)))},
    ]
    metrics = {
        "frames": int(len(x)),
        "duration_s": float(len(x) / SR),
        "peak": float(np.max(np.abs(x))),
        "rms": float(np.sqrt(np.mean(np.square(x.astype(np.float64))))),
        "dc_offset": float(np.mean(x, dtype=np.float64)),
        "non_finite_count": int(np.size(x) - np.isfinite(x).sum()),
        "container": info.format,
        "subtype": info.subtype,
        "channels": info.channels,
        "sample_rate": sample_rate,
    }
    return x, metrics, gates


def gate(name: str, passed: bool, detail: object) -> dict:
    return {"name": name, "status": "PASS" if passed else "FAIL", "detail": detail}


def validate_ultralow(x: np.ndarray) -> tuple[list[dict], dict]:
    peak_hz, _ = spectral_peak(x, E1, 1.5)
    gates = [gate("fundamental_near_e1", abs(peak_hz - E1) <= 0.5, peak_hz)]
    pause = np.concatenate((x[int(3.2 * SR) : int(4.1 * SR)], x[int(7.2 * SR) : int(8.1 * SR)]))
    gates.append(gate("pauses_present", float(np.max(np.abs(pause))) < 1e-6, float(np.max(np.abs(pause)))))
    return gates, {"measured_fundamental_hz": peak_hz}


def validate_riff(x: np.ndarray) -> tuple[list[dict], dict]:
    # Analyze individual palm-muted notes. A whole-file FFT is intentionally
    # avoided because the 0.5 s pattern creates legitimate AM sidebands.
    pattern = (55.0, 55.0, 65.406, 55.0, 73.416, 55.0, 82.407, 61.735)
    step_s = 0.5
    note_s = 0.40
    nfft = 1 << 18
    measured = {}
    gates = []
    for freq in RIFF_FREQS:
        peaks = []
        for index in range(20):
            if pattern[index % len(pattern)] != freq:
                continue
            start = int(index * step_s * SR)
            segment = x[start : start + int(note_s * SR)].astype(np.float64)
            spectrum = np.abs(np.fft.rfft(segment * np.hanning(len(segment)), nfft))
            frequencies = np.fft.rfftfreq(nfft, 1.0 / SR)
            band = np.flatnonzero((frequencies >= freq - 3.0) & (frequencies <= freq + 3.0))
            peaks.append(float(frequencies[band[np.argmax(spectrum[band])]]))
        peak_hz = float(np.median(peaks))
        measured[f"{freq:.3f}"] = peak_hz
        gates.append(gate(f"riff_{freq:.3f}_present", abs(peak_hz - freq) <= 0.15 and len(peaks) > 0,
                          {"median_peak_hz": peak_hz, "note_occurrences": len(peaks)}))
    return gates, {"measured_fundamentals_hz": measured}


def validate_chord(x: np.ndarray) -> tuple[list[dict], dict]:
    _, reference = spectral_peak(x, CHORD_FREQS[0], 1.0)
    measured = {}
    gates = []
    for freq in CHORD_FREQS:
        peak_hz, magnitude = spectral_peak(x, freq, 1.0)
        measured[f"{freq:.3f}"] = peak_hz
        gates.append(gate(f"chord_{freq:.3f}_present", abs(peak_hz - freq) <= 0.4 and db_ratio(magnitude, reference) > -45.0,
                          {"peak_hz": peak_hz, "relative_db": db_ratio(magnitude, reference)}))
    return gates, {"measured_fundamentals_hz": measured}


def validate_lead(x: np.ndarray) -> tuple[list[dict], dict]:
    frequencies, _, z = signal.stft(
        x.astype(np.float64), fs=SR, window="hann", nperseg=4096, noverlap=3072, nfft=65536,
        boundary=None, padded=False,
    )
    band = (frequencies >= 450.0) & (frequencies <= 950.0)
    band_indices = np.flatnonzero(band)
    magnitudes = np.abs(z)
    frame_peaks = band_indices[np.argmax(magnitudes[band_indices, :], axis=0)]
    tracked = frequencies[frame_peaks]
    measured_min = float(np.min(tracked))
    measured_max = float(np.max(tracked))
    vibrato_limit_hz = LEAD_END * 0.012 + 2.0
    gates = [
        gate("lead_starts_near_b4", abs(measured_min - LEAD_START) <= 4.0, measured_min),
        gate("lead_reaches_a5_with_vibrato", abs(measured_max - LEAD_END) <= vibrato_limit_hz, measured_max),
        gate("lead_range_ordered", measured_max > measured_min + 300.0, [measured_min, measured_max]),
    ]
    return gates, {"tracked_fundamental_min_hz": measured_min, "tracked_fundamental_max_hz": measured_max}


def validate_twotone(x: np.ndarray) -> tuple[list[dict], dict]:
    # Exclude the 10 ms edge fades. The remaining 9.8 s still contains an
    # integer number of periods for both tones, so leakage is not a tone.
    interior = x[int(0.1 * SR) : len(x) - int(0.1 * SR)].astype(np.float64)
    spectrum = np.abs(np.fft.rfft(interior))
    freqs = np.fft.rfftfreq(len(interior), 1.0 / SR)
    order = np.argsort(spectrum)[::-1]
    top = sorted(float(freqs[index]) for index in order[:2])
    residual = spectrum.copy()
    for freq in (TONE_A, TONE_B):
        residual[int(round(freq * len(interior) / SR))] = 0.0
    residual_db = db_ratio(float(np.max(residual)), float(np.max(spectrum)))
    gates = [
        gate("two_expected_tones", all(abs(actual - expected) <= 1e-6 for actual, expected in zip(top, (TONE_A, TONE_B))), top),
        gate("no_unexpected_tone", residual_db < -100.0, residual_db),
    ]
    return gates, {"top_tones_hz": top, "residual_db": residual_db}


def validate_impulse(x: np.ndarray) -> tuple[list[dict], dict]:
    impulse_index = int(0.5 * SR)
    sweep_start = int(1.0 * SR)
    before_sweep = x[:sweep_start]
    nonzero_before = np.flatnonzero(before_sweep)
    impulse_only = np.array_equal(nonzero_before, np.array([impulse_index]))
    sweep_end = sweep_start + int(8.0 * SR)
    frequencies, _, z = signal.stft(
        x[sweep_start:sweep_end].astype(np.float64), fs=SR, window="hann", nperseg=4096, noverlap=3072,
        nfft=65536, boundary=None, padded=False,
    )
    magnitudes = np.abs(z)
    tracked = frequencies[np.argmax(magnitudes, axis=0)]
    first_hz = float(tracked[0])
    last_hz = float(tracked[-1])
    gates = [
        gate("unit_impulse_exact", impulse_only and float(x[impulse_index]) == 1.0,
             {"index": impulse_index, "value": float(x[impulse_index])}),
        gate("sweep_starts_near_20hz", first_hz <= 30.0, first_hz),
        gate("sweep_ends_near_20khz", last_hz >= 18_000.0, last_hz),
    ]
    return gates, {"impulse_index": impulse_index, "sweep_first_hz": first_hz, "sweep_last_hz": last_hz}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)

    generators = {
        "synth_ultralow_E1_48k.wav": (make_ultralow, validate_ultralow),
        "synth_riff_A1_48k.wav": (make_riff, validate_riff),
        "synth_chord_add9_48k.wav": (make_chord, validate_chord),
        "synth_lead_B4_48k.wav": (make_lead, validate_lead),
        "synth_twotone_asr_48k.wav": (make_twotone, validate_twotone),
        "synth_impulse_48k.wav": (make_impulse, validate_impulse),
    }

    files = []
    all_gates = []
    for name, (generator, validator) in generators.items():
        generated, contract = generator()
        path = write_wav(name, generated)
        x, metrics, gates = validate_common(path)
        signal_gates, signal_metrics = validator(x)
        gates.extend(signal_gates)
        all_gates.extend(gates)
        files.append({
            "filename": name,
            "relative_path": str(path.relative_to(ROOT)),
            "sha256": sha256(path),
            "bytes": path.stat().st_size,
            "contract": contract,
            "metrics": metrics,
            "validation": signal_metrics,
            "gates": gates,
            "valid": all(item["status"] == "PASS" for item in gates),
        })

    report = {
        "schema_version": 1,
        "generator": "src/scripts/make_test_inputs.py",
        "deterministic": True,
        "format": {"sample_rate": SR, "channels": 1, "subtype": "FLOAT", "dtype": "float32"},
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "soundfile": sf.__version__,
            "scipy": sys.modules["scipy"].__version__,
        },
        "files": files,
        "gate_summary": {
            "total": len(all_gates),
            "passed": sum(item["status"] == "PASS" for item in all_gates),
            "failed": sum(item["status"] == "FAIL" for item in all_gates),
        },
        "all_pass": all(item["status"] == "PASS" for item in all_gates),
    }
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    print(f"WAV  : {OUT}")
    print(f"JSON : {REPORT}")
    for item in files:
        print(f"[{'PASS' if item['valid'] else 'FAIL'}] {item['filename']} sha256={item['sha256']}")
    print(f"GATES: {report['gate_summary']['passed']}/{report['gate_summary']['total']} PASS")
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
