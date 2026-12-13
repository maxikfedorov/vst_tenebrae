#!/usr/bin/env python3
"""Numeric audit of Customer inputs in ``user/`` (Iteration 1A, read-only).

Verifies the Customer folders without modifying them:

* ``user/gtr audio/``      — DI captures (recursive);
* ``user/nam profiles/``   — NAM amp profiles and cab IRs (recursive).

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
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
AUDIO_DIR = ROOT / "user" / "gtr audio"
NAM_DIR = ROOT / "user" / "nam profiles"
OUT = ROOT / "docs" / "iterations" / "iter_1a" / "plots" / "iter_1a_user_inputs.json"

TARGET_SR = 48_000
TARGET_BITS = 24
TARGET_CHANNELS = 2
FULL_SCALE_24 = 0x7FFFFF

# Preferred amp-only bench trio (no baked cab), matched by relative path.
RECOMMENDED = {
    "5150": "Amp/Peavey 5150/Peavey 5150 ~ Green ~ doubleyoud ~ t87953.nam",
    "Diezel": "Amp/Diezel Herbert/Diezel Herbert ~ (Ch 2-) EOB bal [18dBu] ~ kenazmusic ~ t57816.nam",
    "Marshall": "Amp/Marshall JCM800 2203/Marshall JCM800 2203 ~ P5 B5 M5 T5 MV5 G5 ~ arthm ~ t1071.nam",
}
VENDOR_PATTERNS = {
    "Peavey 5150": re.compile(r"5150", re.I),
    "Peavey 6505": re.compile(r"6505", re.I),
    "Marshall": re.compile(r"marshall|jcm\s*800|jvm", re.I),
    "Diezel": re.compile(r"diezel|herbert|vh4", re.I),
    "Friedman": re.compile(r"friedman|be-?100", re.I),
}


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
    if tag == 0xFFFE and len(fmt) >= 40:
        valid_bits = struct.unpack("<H", fmt[18:20])[0]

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


def scope_of(rel: Path) -> str:
    head = rel.parts[0]
    return "_trash" if head == "_trash" else head


def vendor_of(rel: Path) -> str:
    text = str(rel)
    for vendor, pattern in VENDOR_PATTERNS.items():
        if pattern.search(text):
            return vendor
    return "Other"


def nam_entry(path: Path) -> dict:
    rel = path.relative_to(NAM_DIR)
    raw = path.read_bytes()
    entry = {
        "relative_path": str(rel),
        "scope": scope_of(rel),
        "vendor": vendor_of(rel),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    try:
        config = json.loads(raw)
    except json.JSONDecodeError as exc:
        entry.update({"valid_json": False, "error": str(exc)})
        return entry

    metadata = config.get("metadata") or {}
    submodels = (config.get("config") or {}).get("submodels")
    entry.update(
        {
            "valid_json": True,
            "version": config.get("version"),
            "architecture": config.get("architecture"),
            "sample_rate": config.get("sample_rate"),
            "weights_count": len(config.get("weights") or []),
            "submodels_count": len(submodels) if isinstance(submodels, list) else None,
            "name": metadata.get("name"),
            "gear_make": metadata.get("gear_make"),
            "gear_model": metadata.get("gear_model"),
            "tone_type": metadata.get("tone_type"),
            "loudness_db": metadata.get("loudness"),
            "gain": metadata.get("gain"),
            "input_level_dbu": metadata.get("input_level_dbu"),
            "output_level_dbu": metadata.get("output_level_dbu"),
            "has_input_level_dbu": "input_level_dbu" in metadata,
            "has_output_level_dbu": "output_level_dbu" in metadata,
        }
    )
    return entry


def ir_entry(path: Path) -> dict:
    header = parse_wav_header(path)
    rel = path.relative_to(NAM_DIR)
    return {
        "relative_path": str(rel),
        "bytes": header["file_size"],
        "sha256": sha256(path),
        "header": header,
    }


def gate(name: str, passed: bool, detail: object) -> dict:
    return {"name": name, "status": "PASS" if passed else "FAIL", "detail": detail}


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)

    audio_files = sorted(AUDIO_DIR.rglob("*.wav"))
    nam_files = sorted(NAM_DIR.rglob("*.nam"))
    ir_files = sorted(NAM_DIR.rglob("*.wav"))

    audio_entries = []
    for path in audio_files:
        entry = {"relative_path": str(path.relative_to(AUDIO_DIR)), **audio_metrics(path)}
        entry["sha256"] = sha256(path)
        audio_entries.append(entry)

    nam_entries = [nam_entry(path) for path in nam_files]
    ir_entries = [ir_entry(path) for path in ir_files]

    active = [e for e in nam_entries if e["scope"] != "_trash"]
    trash = [e for e in nam_entries if e["scope"] == "_trash"]
    vendors = Counter(e["vendor"] for e in active)
    formats = {
        "sample_rates": dict(Counter(e.get("sample_rate") for e in nam_entries)),
        "versions": dict(Counter(e.get("version") for e in nam_entries)),
        "architectures": dict(Counter(e.get("architecture") for e in nam_entries)),
    }
    calibration = {
        "input_level_present": sum(bool(e.get("has_input_level_dbu")) for e in nam_entries),
        "output_level_present": sum(bool(e.get("has_output_level_dbu")) for e in nam_entries),
        "total": len(nam_entries),
        "active_input_level_present": sum(bool(e.get("has_input_level_dbu")) for e in active),
        "active_total": len(active),
    }
    by_hash: dict[str, list[str]] = defaultdict(list)
    for entry in nam_entries:
        by_hash[entry["sha256"]].append(entry["relative_path"])
    duplicates = {digest: paths for digest, paths in by_hash.items() if len(paths) > 1}

    by_path = {e["relative_path"]: e for e in nam_entries}
    recommended = []
    for vendor, rel in RECOMMENDED.items():
        entry = by_path.get(rel)
        recommended.append(
            {
                "vendor": vendor,
                "relative_path": rel,
                "available": entry is not None,
                "sha256": entry["sha256"] if entry else None,
                "name": entry.get("name") if entry else None,
                "sample_rate": entry.get("sample_rate") if entry else None,
                "input_level_dbu": entry.get("input_level_dbu") if entry else None,
                "output_level_dbu": entry.get("output_level_dbu") if entry else None,
                "has_input_level_dbu": entry.get("has_input_level_dbu") if entry else None,
            }
        )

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

    vendors_ok = {vendor: vendors.get(vendor, 0) > 0 for vendor in ("Peavey 5150", "Diezel", "Marshall")}
    recommended_available = all(item["available"] for item in recommended)
    recommended_calibrated = all(item["has_input_level_dbu"] for item in recommended)

    ir_sr = Counter(e["header"]["sample_rate"] for e in ir_entries)
    ir_pcm = all(e["header"]["audio_format"] in (1, 3) for e in ir_entries)
    ir_mono = all(e["header"]["channels"] == 1 for e in ir_entries)
    ir_4x12 = any("4x12" in e["relative_path"] or "1960" in e["relative_path"] for e in ir_entries)

    gates = [
        gate("audio_files_present", len(audio_files) >= 1, len(audio_files)),
        gate("all_di_48k", all_48k, sorted({e["header"]["sample_rate"] for e in audio_entries})),
        gate("all_di_24bit", all_24bit, sorted({e["header"]["bits_per_sample"] for e in audio_entries})),
        gate("all_di_stereo", all_stereo, sorted({e["header"]["channels"] for e in audio_entries})),
        gate("all_di_pcm", all_pcm, sorted({e["header"]["format_name"] for e in audio_entries})),
        gate("all_di_riff_aligned", all_aligned, len(audio_entries)),
        gate("true_24bit_not_16bit_padded", genuine_24bit,
             sorted({e["audio"]["low_byte_nonzero_pct"] for e in audio_entries})),
        gate("nam_files_present", len(nam_files) >= 1, len(nam_files)),
        gate("nam_all_48k", all(e.get("sample_rate") == TARGET_SR for e in nam_entries), formats["sample_rates"]),
        gate("nam_all_version_0_7", all(e.get("version") == "0.7.0" for e in nam_entries), formats["versions"]),
        gate("nam_three_vendor_families_active", all(vendors_ok.values()), vendors_ok),
        gate("nam_recommended_trio_available", recommended_available,
             [item["available"] for item in recommended]),
        gate("nam_recommended_trio_calibrated", recommended_calibrated,
             [item["input_level_dbu"] for item in recommended]),
        gate("nam_duplicate_free", len(duplicates) == 0, len(duplicates)),
        gate("ir_files_present", len(ir_files) >= 1, len(ir_files)),
        gate("ir_all_mono", ir_mono, sorted({e["header"]["channels"] for e in ir_entries})),
        gate("ir_all_pcm_or_float", ir_pcm, sorted({e["header"]["format_name"] for e in ir_entries})),
        gate("ir_4x12_present", ir_4x12, True),
        gate("ir_48k_present", 48000 in ir_sr, dict(ir_sr)),
    ]

    report = {
        "schema_version": 2,
        "generator": "src/scripts/eda_user_inputs.py",
        "read_only": True,
        "vision_used": False,
        "directories": [str(AUDIO_DIR.relative_to(ROOT)), str(NAM_DIR.relative_to(ROOT))],
        "di": audio_entries,
        "nam": {
            "summary": {
                "total": len(nam_entries),
                "active": len(active),
                "trash": len(trash),
                "active_by_scope": dict(Counter(e["scope"] for e in active)),
                "active_by_vendor": dict(vendors),
                "formats": formats,
                "calibration": calibration,
                "duplicate_groups": {digest: paths for digest, paths in duplicates.items()},
            },
            "recommended_bench_trio": recommended,
            "files": nam_entries,
        },
        "irs": {"summary": {"count": len(ir_entries), "sample_rates": dict(ir_sr)}, "files": ir_entries},
        "gates": gates,
        "all_pass": all(g["status"] == "PASS" for g in gates),
        "open_blockers": [g["name"] for g in gates if g["status"] != "PASS"],
    }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    print(f"JSON: {OUT}")
    for entry in audio_entries:
        h, a = entry["header"], entry["audio"]
        print(f"[{'PASS' if h['sample_rate'] == TARGET_SR and h['bits_per_sample'] == TARGET_BITS else 'FAIL'}] "
              f"{entry['relative_path'][:58]:58s} {h['format_name']} {h['sample_rate']} Hz "
              f"{h['bits_per_sample']}-bit {h['channels']}ch {h['duration_s']:.2f}s "
              f"clip={a['clipped_samples_at_full_scale']}")
    print(f"NAM: total={len(nam_entries)} active={len(active)} trash={len(trash)} vendors={dict(vendors)}")
    for item in recommended:
        print(f"  [{ 'PASS' if item['available'] else 'FAIL'}] {item['vendor']}: {item['relative_path']} "
              f"input_level_dbu={item['input_level_dbu']}")
    print(f"IR: count={len(ir_entries)} sample_rates={dict(ir_sr)}")
    for item in gates:
        print(f"[{item['status']}] {item['name']}: {item['detail']}")
    return 0 if all(g["status"] == "PASS" for g in gates if g["name"].startswith(("audio", "all_di", "true_"))) else 1


if __name__ == "__main__":
    raise SystemExit(main())
