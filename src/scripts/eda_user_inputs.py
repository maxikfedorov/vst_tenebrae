#!/usr/bin/env python3
"""Numeric audit of Customer inputs in ``user/`` (Iteration 1A, read-only).

Verifies the two new Customer folders without modifying them:

* ``user/gtr audio/``      — DI captures;
* ``user/nam profiles/``   — NAM profiles.

The WAV check is byte-level (RIFF chunk walk) and does not trust file
extensions, ``soundfile`` metadata or the OS. It proves the real container,
PCM tag, channel count, sample rate, bit depth, block alignment, frame count
and whether the low byte of every 24-bit sample actually carries data (i.e.
the file is not 16-bit audio padded to 24 bits).

Run with the isolated environment::

    .venv/bin/python src/scripts/eda_user_inputs.py
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
AUDIO_DIR = ROOT / "user" / "gtr audio"
NAM_DIR = ROOT / "user" / "nam profiles"
OUT = ROOT / "docs" / "reports" / "iter_1A_plots" / "iter_1a_user_inputs.json"

TARGET_SR = 48_000
TARGET_BITS = 24
TARGET_CHANNELS = 2
FULL_SCALE_24 = 0x7FFFFF
NAM_EXPECTED = ("5150", "Diezel", "Marshall")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_wav_header(path: Path) -> dict:
    """Walk RIFF chunks and return the raw ``fmt ``/``data`` facts."""
    raw = path.read_bytes()
    if len(raw) < 44 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"{path.name}: not a RIFF/WAVE file")

    riff_size = struct.unpack("<I", raw[4:8])[0]
    pos = 12
    chunks: dict[str, bytes] = {}
    order: list[str] = []
    while pos + 8 <= len(raw):
        chunk_id = raw[pos : pos + 4]
        size = struct.unpack("<I", raw[pos + 4 : pos + 8])[0]
        body = raw[pos + 8 : pos + 8 + size]
        name = chunk_id.decode("ascii", "replace")
        chunks[name] = body
        order.append(name)
        pos += 8 + size + (size & 1)

    fmt = chunks.get("fmt ")
    data = chunks.get("data")
    if fmt is None or data is None or len(fmt) < 16:
        raise ValueError(f"{path.name}: missing fmt/data chunk")

    tag, channels, sample_rate, byte_rate, block_align, bits = struct.unpack("<HHIIHH", fmt[:16])
    valid_bits = None
    subformat = None
    if tag == 0xFFFE and len(fmt) >= 40:
        valid_bits = struct.unpack("<H", fmt[18:20])[0]
        subformat = struct.unpack("<H", fmt[24:26])[0]

    frames = len(data) // block_align if block_align else 0
    return {
        "riff_size": riff_size,
        "file_size": len(raw),
        "riff_consistent": len(raw) - 8 == riff_size,
        "chunks": order,
        "audio_format": tag,
        "format_name": {1: "PCM", 3: "IEEE_FLOAT", 0xFFFE: "EXTENSIBLE"}.get(tag, "unknown"),
        "channels": channels,
        "sample_rate": sample_rate,
        "byte_rate": byte_rate,
        "block_align": block_align,
        "bits_per_sample": bits,
        "valid_bits": valid_bits,
        "subformat": subformat,
        "frames": frames,
        "duration_s": frames / sample_rate if sample_rate else None,
        "data_bytes": len(data),
        "data_aligned": len(data) % block_align == 0 if block_align else False,
    }


def read_int24(path: Path) -> np.ndarray:
    """Decode PCM24 data bytes into signed int32 samples (interleaved)."""
    raw = path.read_bytes()
    pos = 12
    while pos + 8 <= len(raw):
        cid = raw[pos : pos + 4]
        size = struct.unpack("<I", raw[pos + 4 : pos + 8])[0]
        if cid == b"data":
            body = np.frombuffer(raw[pos + 8 : pos + 8 + size], dtype=np.uint8).reshape(-1, 3)
            value = (
                body[:, 0].astype(np.int32)
                | (body[:, 1].astype(np.int32) << 8)
                | (body[:, 2].astype(np.int32) << 16)
            )
            return np.where(value & 0x800000, value - 0x1000000, value)
        pos += 8 + size + (size & 1)
    raise ValueError(f"{path.name}: data chunk not found")


def audio_metrics(path: Path) -> dict:
    header = parse_wav_header(path)
    interleaved = read_int24(path)
    if interleaved.size == 0:
        raise ValueError(f"{path.name}: empty data")
    frames = interleaved.reshape(-1, header["channels"])
    left, right = frames[:, 0], frames[:, 1]
    x = frames.astype(np.float64) / float(1 << (TARGET_BITS - 1))
    mono = x.mean(axis=1)

    nfft = 16_384
    freqs, power = signal.welch(mono, fs=header["sample_rate"], nperseg=nfft)
    total = float(power.sum())
    centroid = float((freqs * power).sum() / total) if total > 0 else 0.0
    low_120 = float(power[freqs < 120.0].sum() / total * 100.0) if total > 0 else 0.0

    # Lowest confident period in a 4 s steady segment (30..200 Hz).
    sr = header["sample_rate"]
    segment = mono[2 * sr : 6 * sr]
    segment = segment - segment.mean()
    estimate = None
    if segment.size > sr:
        ac = np.correlate(segment, segment, "full")[len(segment) - 1 :]
        if ac[0] > 0:
            ac = ac / ac[0]
            lo, hi = int(sr / 200.0), int(sr / 30.0)
            peaks, _ = signal.find_peaks(ac[lo:hi], height=0.3)
            if peaks.size:
                estimate = float(sr / (lo + int(peaks[0])))

    low_byte_nonzero = float(((interleaved & 0xFF) != 0).mean() * 100.0)
    clipped = int((np.abs(interleaved) >= FULL_SCALE_24).sum())
    max_delta = int(np.abs(left.astype(np.int64) - right.astype(np.int64)).max())
    correlation = float(np.corrcoef(left, right)[0, 1]) if left.std() > 0 and right.std() > 0 else 0.0
    return {
        "header": header,
        "audio": {
            "peak_dbfs": float(20.0 * math.log10(max(float(np.abs(interleaved).max()) / (1 << 23), 1e-12))),
            "rms_dbfs": float(20.0 * math.log10(max(float(np.sqrt(np.mean(x**2))), 1e-12))),
            "dc_offset": float(mono.mean()),
            "low_byte_nonzero_pct": round(low_byte_nonzero, 3),
            "clipped_samples_at_full_scale": clipped,
            "channels_bit_identical": bool(np.array_equal(left, right)),
            "channel_correlation": round(correlation, 6),
            "channel_max_delta_lsb24": max_delta,
            "spectral_centroid_hz": round(centroid, 1),
            "energy_below_120hz_pct": round(low_120, 2),
            "lowest_tracked_period_hz": None if estimate is None else round(estimate, 2),
        },
    }


def nam_metrics(path: Path) -> dict:
    raw = path.read_bytes()
    try:
        config = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {"filename": path.name, "bytes": len(raw), "sha256": sha256(path), "valid_json": False, "error": str(exc)}

    metadata = config.get("metadata") or {}
    submodels = (config.get("config") or {}).get("submodels")
    return {
        "filename": path.name,
        "bytes": len(raw),
        "sha256": sha256(path),
        "valid_json": True,
        "version": config.get("version"),
        "architecture": config.get("architecture"),
        "sample_rate": config.get("sample_rate"),
        "weights_count": len(config.get("weights") or []),
        "submodels_count": len(submodels) if isinstance(submodels, list) else None,
        "metadata": {
            "name": metadata.get("name"),
            "modeled_by": metadata.get("modeled_by"),
            "gear_type": metadata.get("gear_type"),
            "gear_make": metadata.get("gear_make"),
            "gear_model": metadata.get("gear_model"),
            "tone_type": metadata.get("tone_type"),
            "loudness_db": metadata.get("loudness"),
            "gain": metadata.get("gain"),
            "input_level_dbu": metadata.get("input_level_dbu"),
            "output_level_dbu": metadata.get("output_level_dbu"),
            "has_input_level_dbu": "input_level_dbu" in metadata,
            "has_output_level_dbu": "output_level_dbu" in metadata,
        },
    }


def gate(name: str, passed: bool, detail: object) -> dict:
    return {"name": name, "status": "PASS" if passed else "FAIL", "detail": detail}


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)

    audio_files = sorted(AUDIO_DIR.glob("*.wav"))
    nam_files = sorted(NAM_DIR.glob("*.nam"))

    audio_entries = []
    for path in audio_files:
        entry = {"filename": path.name, **audio_metrics(path)}
        entry["sha256"] = sha256(path)
        audio_entries.append(entry)

    nam_entries = [nam_metrics(path) for path in nam_files]

    all_48k = all(e["header"]["sample_rate"] == TARGET_SR for e in audio_entries)
    all_24bit = all(
        e["header"]["bits_per_sample"] == TARGET_BITS
        and (e["header"]["audio_format"] == 1 or (e["header"]["audio_format"] == 0xFFFE and e["header"]["valid_bits"] == 24))
        for e in audio_entries
    )
    all_stereo = all(e["header"]["channels"] == TARGET_CHANNELS for e in audio_entries)
    all_pcm = all(e["header"]["audio_format"] in (1, 0xFFFE) for e in audio_entries)
    all_aligned = all(
        e["header"]["riff_consistent"]
        and e["header"]["data_aligned"]
        and e["header"]["block_align"] == TARGET_CHANNELS * TARGET_BITS // 8
        and e["header"]["byte_rate"] == TARGET_SR * TARGET_CHANNELS * TARGET_BITS // 8
        for e in audio_entries
    )
    genuine_24bit = all(e["audio"]["low_byte_nonzero_pct"] > 90.0 for e in audio_entries)

    nam_names = " ".join(str(e.get("metadata", {}).get("name", "")) for e in nam_entries).lower()
    profiles_found = {target: target.lower() in nam_names for target in NAM_EXPECTED}

    gates = [
        gate("audio_files_present", len(audio_files) >= 1, len(audio_files)),
        gate("all_wav_48k", all_48k, [e["header"]["sample_rate"] for e in audio_entries]),
        gate("all_wav_24bit", all_24bit, [e["header"]["bits_per_sample"] for e in audio_entries]),
        gate("all_wav_stereo", all_stereo, [e["header"]["channels"] for e in audio_entries]),
        gate("all_wav_pcm", all_pcm, [e["header"]["format_name"] for e in audio_entries]),
        gate("all_wav_riff_aligned", all_aligned, len(audio_entries)),
        gate("true_24bit_not_16bit_padded", genuine_24bit,
             [e["audio"]["low_byte_nonzero_pct"] for e in audio_entries]),
        gate("nam_files_present", len(nam_files) >= 1, len(nam_files)),
        gate("nam_48k", all(e.get("sample_rate") == TARGET_SR for e in nam_entries),
             [e.get("sample_rate") for e in nam_entries]),
        gate("nam_version_0_7", all(e.get("version") == "0.7.0" for e in nam_entries),
             [e.get("version") for e in nam_entries]),
        gate("nam_input_level_dbu_present",
             all(e.get("metadata", {}).get("has_input_level_dbu") for e in nam_entries),
             [e.get("metadata", {}).get("input_level_dbu") for e in nam_entries]),
        gate("three_nam_profiles_present", all(profiles_found.values()), profiles_found),
    ]

    report = {
        "schema_version": 1,
        "generator": "src/scripts/eda_user_inputs.py",
        "read_only": True,
        "vision_used": False,
        "directories": [str(AUDIO_DIR.relative_to(ROOT)), str(NAM_DIR.relative_to(ROOT))],
        "audio": audio_entries,
        "nam": nam_entries,
        "summary": {
            "audio_files": len(audio_entries),
            "audio_total_bytes": sum(e["header"]["file_size"] for e in audio_entries),
            "audio_total_duration_s": round(sum(e["header"]["duration_s"] for e in audio_entries), 2),
            "audio_all_48k_24bit_stereo_pcm": all_48k and all_24bit and all_stereo and all_pcm,
            "audio_total_clipped_samples": sum(e["audio"]["clipped_samples_at_full_scale"] for e in audio_entries),
            "audio_channels_bit_identical": all(e["audio"]["channels_bit_identical"] for e in audio_entries),
            "nam_files": len(nam_entries),
            "nam_profiles_found": profiles_found,
        },
        "gates": gates,
        "all_pass": all(g["status"] == "PASS" for g in gates),
    }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    print(f"JSON: {OUT}")
    for entry in audio_entries:
        h, a = entry["header"], entry["audio"]
        print(f"[{'PASS' if h['sample_rate'] == TARGET_SR and h['bits_per_sample'] == TARGET_BITS else 'FAIL'}] "
              f"{entry['filename'][:58]:58s} {h['format_name']} {h['sample_rate']} Hz "
              f"{h['bits_per_sample']}-bit {h['channels']}ch {h['duration_s']:.2f}s "
              f"clip={a['clipped_samples_at_full_scale']}")
    for entry in nam_entries:
        print(f"[{'PASS' if entry.get('sample_rate') == TARGET_SR else 'FAIL'}] {entry['filename']} "
              f"{entry.get('architecture')} {entry.get('sample_rate')} Hz "
              f"input_level_dbu={entry.get('metadata', {}).get('input_level_dbu')}")
    for item in gates:
        print(f"[{item['status']}] {item['name']}: {item['detail']}")
    return 0 if all(g["status"] == "PASS" for g in gates if g["name"].startswith(("audio", "all_", "true_"))) else 1


if __name__ == "__main__":
    raise SystemExit(main())
