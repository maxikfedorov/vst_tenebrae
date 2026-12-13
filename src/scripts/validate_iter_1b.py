#!/usr/bin/env python3
"""Iteration 1B validation orchestrator (no vision, strict JSON).

Runs APVTS registry parity, DSP invariant gates, the NAM calibration-sign unit
test, the real baseline NAM bench, the offline UI snapshot and the optional
Windows x64 cross-build/deploy audit.
"""

from __future__ import annotations

import argparse
import json
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build_linux"
WIN = ROOT / "build_win"
PLOTS = ROOT / "docs" / "iterations" / "iter_1b" / "plots"
VENV = ROOT / ".venv" / "bin" / "python"
CLI = BUILD / "tenebrae_cli"
SNAPSHOT = BUILD / "tenebrae_ui_snapshot"
NAMCli = BUILD / "nam_reamp_cli"


def run(cmd, **kwargs):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kwargs)


def run_json(cmd, **kwargs):
    proc = run(cmd, **kwargs)
    if proc.returncode != 0:
        return None, (proc.stderr or proc.stdout).strip()
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1]), None
    except Exception as exc:
        return None, f"json parse: {exc}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def registry_ids() -> list[str]:
    text = (ROOT / "docs" / "PARAMETER_REGISTRY.md").read_text(encoding="utf-8")
    ids = re.findall(r"^\|\s*`((?:CORE|SYS|ADV)_[A-Z0-9_]+)`\s*\|", text, re.MULTILINE)
    return ids


def apvts_gate() -> dict:
    registry = registry_ids()
    dumped, error = run_json([CLI, "--dump-params"])
    if error:
        return {"id": "apvts_registry_parity", "pass": False, "detail": error}
    cpp_ids = [p["id"] for p in dumped["params"]]
    missing = sorted(set(registry) - set(cpp_ids))
    extra = sorted(set(cpp_ids) - set(registry))
    duplicates = sorted({x for x in cpp_ids if cpp_ids.count(x) > 1})
    ok = (
        len(registry) == 48
        and len(cpp_ids) == 48
        and len(set(registry)) == 48
        and not missing
        and not extra
        and not duplicates
    )
    return {
        "id": "apvts_registry_parity",
        "pass": ok,
        "detail": {
            "registry_count": len(registry),
            "cpp_count": len(cpp_ids),
            "missing": missing,
            "extra": extra,
            "duplicates": duplicates,
        },
    }


def null_gate() -> dict:
    synthetic = sorted((ROOT / "data" / "test_inputs").glob("synth_*.wav"))
    live = []
    for key in ["Fast Riff dop F", "Riff C# open strings", "Two Chords Play Open Strings", "High SOLO Open Strings"]:
        match = [p for p in sorted((ROOT / "user" / "gtr audio").glob("*.wav")) if key in p.name]
        if match:
            live.append(match[0])
    cases = []
    ok = True
    for path in synthetic + live:
        data, error = run_json([CLI, "--null-test", "--in", path])
        if error:
            cases.append({"file": path.name, "pass": False, "error": error})
            ok = False
            continue
        good = data.get("pass") is True and data.get("max_abs_diff") == 0.0 and data.get("non_finite") == 0
        ok = ok and good
        cases.append({"file": path.name, "pass": good, "max_abs_diff": data.get("max_abs_diff")})
    return {"id": "null_test", "pass": ok, "detail": {"cases": cases, "synthetic": len(synthetic), "live": len(live)}}


def simple_gate(gate_id: str, cmd: list, key_pass: str = "pass") -> dict:
    data, error = run_json(cmd)
    if error:
        return {"id": gate_id, "pass": False, "detail": error}
    return {"id": gate_id, "pass": bool(data.get(key_pass)), "detail": data}


def calibration_gate() -> dict:
    data, error = run_json([NAMCli, "--calibration-selftest"])
    if error:
        return {"id": "nam_calibration_sign", "pass": False, "detail": error}
    ok = data.get("pass") is True and data.get("gain_in_db_a") == -6.0 and data.get("gain_in_db_b") == 6.0
    return {"id": "nam_calibration_sign", "pass": ok, "detail": data}


def utf8_gate() -> dict:
    offenders = []
    for path in sorted((ROOT / "src").rglob("*")):
        if path.suffix not in {".h", ".cpp", ".hpp"}:
            continue
        raw = path.read_bytes()
        try:
            raw.decode("ascii")
        except UnicodeDecodeError:
            text = raw.decode("utf-8", errors="replace")
            if "fromUTF8" not in text:
                offenders.append(str(path.relative_to(ROOT)))
    return {"id": "utf8_source_audit", "pass": not offenders, "detail": {"offenders": offenders}}


def snapshot_gate() -> dict:
    PLOTS.mkdir(parents=True, exist_ok=True)
    png = PLOTS / "ui_snapshot_1b.png"
    data, error = run_json([SNAPSHOT, "--out", png])
    if error:
        return {"id": "ui_snapshot", "pass": False, "detail": error}
    exists = png.exists() and png.stat().st_size > 0
    ok = bool(data.get("pass")) and exists and data.get("width") == 960 and data.get("height") == 720
    return {
        "id": "ui_snapshot",
        "pass": ok,
        "detail": {
            **data,
            "png": str(png.relative_to(ROOT)),
            "png_bytes": png.stat().st_size if exists else 0,
        },
    }


def nam_gate(skip: bool) -> dict:
    if skip:
        return {"id": "nam_baseline", "pass": True, "detail": {"skipped": True}}
    report_path = PLOTS / "nam_baseline_1b.json"
    proc = run([VENV, ROOT / "src" / "scripts" / "reamp_bench.py", "--json", report_path])
    if not report_path.exists():
        return {"id": "nam_baseline", "pass": False, "detail": (proc.stderr or proc.stdout).strip()}
    data = json.loads(report_path.read_text(encoding="utf-8"))
    ok = data.get("all_complete") is True and data.get("cases_ok") == data.get("cases_total")
    return {
        "id": "nam_baseline",
        "pass": ok,
        "detail": {
            "cases_ok": data.get("cases_ok"),
            "cases_total": data.get("cases_total"),
            "report": str(report_path.relative_to(ROOT)),
            "selector": data.get("selector"),
            "ir": data.get("ir"),
        },
    }


def windows_gate(deploy: bool) -> dict:
    cmake = [
        "cmake",
        "-S",
        ROOT,
        "-B",
        WIN,
        "-G",
        "Ninja",
        "-DCMAKE_TOOLCHAIN_FILE=" + str(ROOT / "cmake" / "toolchain-mingw-w64-x86_64.cmake"),
        "-DCMAKE_BUILD_TYPE=Release",
    ]
    configure = run(cmake)
    if configure.returncode != 0:
        return {"id": "windows_build", "pass": False, "detail": (configure.stderr or configure.stdout)[-4000:]}
    build = run(["cmake", "--build", WIN, "-j", "4", "--target", "Tenebrae_VST3", "Tenebrae_Standalone"])
    if build.returncode != 0:
        return {"id": "windows_build", "pass": False, "detail": (build.stderr or build.stdout)[-4000:]}

    vst3 = WIN / "Tenebrae_artefacts" / "Release" / "VST3" / "Tenebrae.vst3" / "Contents" / "x86_64-win" / "Tenebrae.vst3"
    standalone = WIN / "Tenebrae_artefacts" / "Release" / "Standalone" / "Tenebrae.exe"
    if not vst3.exists():
        return {"id": "windows_build", "pass": False, "detail": f"missing {vst3}"}
    objdump = run(["x86_64-w64-mingw32-objdump", "-p", vst3])
    dynamic = objdump.stdout
    bad_dlls = [d for d in ["libstdc++-6.dll", "libgcc_s", "libwinpthread-1.dll"] if d in dynamic]
    exports = {name: (name in dynamic) for name in ["GetPluginFactory", "InitDll", "ExitDll"]}
    detail = {
        "vst3": str(vst3.relative_to(ROOT)),
        "vst3_bytes": vst3.stat().st_size,
        "vst3_md5": hashlib.md5(vst3.read_bytes()).hexdigest(),
        "standalone": str(standalone.relative_to(ROOT)) if standalone.exists() else None,
        "standalone_bytes": standalone.stat().st_size if standalone.exists() else 0,
        "bad_mingw_dlls": bad_dlls,
        "exports": exports,
        "deployed": False,
    }
    ok = not bad_dlls and all(exports.values()) and standalone.exists()

    system_dest = Path("/mnt/c/Program Files/Common Files/VST3/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3")
    if system_dest.exists():
        dest_md5 = hashlib.md5(system_dest.read_bytes()).hexdigest()
        detail["system_dest"] = str(system_dest)
        detail["system_dest_md5"] = dest_md5
        detail["deployed"] = dest_md5 == detail["vst3_md5"]
    if deploy and not detail["deployed"]:
        deploy_proc = run(["bash", ROOT / "src" / "scripts" / "deploy_vst3.sh", "--system", "--purge-user"])
        detail["deploy_stdout"] = deploy_proc.stdout[-2000:]
        detail["deploy_rc"] = deploy_proc.returncode
        detail["deployed"] = deploy_proc.returncode == 0
    ok = ok and (detail["deployed"] or not deploy)
    return {"id": "windows_build", "pass": ok, "detail": detail}


def main() -> int:
    parser = argparse.ArgumentParser(description="TENEBRAE 1B validation")
    parser.add_argument("--skip-nam", action="store_true")
    parser.add_argument("--skip-windows", action="store_true")
    parser.add_argument("--deploy", action="store_true")
    parser.add_argument("--out", default=str(PLOTS / "validation_iter_1b.json"))
    args = parser.parse_args()

    PLOTS.mkdir(parents=True, exist_ok=True)
    gates = []
    gates.append(
        {
            "id": "native_build_artifacts",
            "pass": all(p.exists() for p in [CLI, SNAPSHOT, NAMCli]),
            "detail": {
                "tenebrae_cli": CLI.exists(),
                "tenebrae_ui_snapshot": SNAPSHOT.exists(),
                "nam_reamp_cli": NAMCli.exists(),
            },
        }
    )
    gates.append(apvts_gate())
    gates.append(null_gate())
    gates.append(simple_gate("silence_sweep", [CLI, "--silence-test"]))
    gates.append(simple_gate("hiir_phase_comb", [CLI, "--hiir-phase-test"]))
    gates.append(simple_gate("multi_sr_block", [CLI, "--multi-sr-test"]))
    gates.append(simple_gate("hibernation", [CLI, "--hibernation-test"]))
    gates.append(calibration_gate())
    gates.append(snapshot_gate())
    gates.append(utf8_gate())
    gates.append(nam_gate(args.skip_nam))
    if not args.skip_windows:
        gates.append(windows_gate(args.deploy))

    report = {
        "schema": "tenebrae.validation.1b",
        "generated_by": "src/scripts/validate_iter_1b.py",
        "gates": gates,
        "pass": all(g["pass"] for g in gates),
        "gate_count": len(gates),
        "gates_passed": sum(1 for g in gates if g["pass"]),
    }
    out = Path(args.out)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"pass": report["pass"], "gates_passed": report["gates_passed"], "gate_count": report["gate_count"], "out": str(out)}))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
