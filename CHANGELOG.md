
# Changelog

All notable changes to **TENEBRAE by FEDOROV** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [Unreleased]

### Added

- Initialized project governance and SDD documentation structure (`AGENTS.md`, `docs/MANIFEST.md`, `docs/SPEC.md`, `TODO.md`, `CHANGELOG.md`, `docs/runbooks/`).
- Locked core visual aesthetic and dual-channel `3+3` Hammond 1590DD control concept (`user/pedal/pedal_reference.jpeg`, `user/pedal/background_v1.jpeg`).
- Iteration 0 — repository bootstrap: strict `.gitignore`, full directory map from `AGENTS.md`, Git repository on branch `main`.
- Iteration 0 — migrated reusable base from `vst_glitch_knight`: MinGW-w64 toolchain + `Windows.h` case-shim, `requirements.txt` (with `fonttools`), `src/scripts/bootstrap_env.sh`, `src/scripts/make_font_subsets.py`, 4 font subsets and 11 hardware/UI sprites (`fs_base`, `fs_button`, `sw_base`, `sw_lever_up/center/down`, `knob_black`, `icon_undo/redo/lock_closed/lock_open`) into `assets/`.
- Iteration 0 — isolated `.venv` (Python 3.10.12; numpy 2.0.2, scipy 1.14.1, matplotlib 3.9.4, soundfile 0.13.1, Pillow 11.3.0, fontTools 4.65.0).
- Iteration 0 — adapted `src/scripts/deploy_vst3.sh` for `Tenebrae.vst3` with the canonical system target `C:\Program Files\Common Files\VST3\Tenebrae.vst3` and a per-user duplicate guard.
- Iteration 0 — numerical CV audit `src/scripts/eda_pedal_assets.py` (no vision model) producing `docs/iterations/iter_0/plots/iter_0_eda.json`, `docs/iterations/iter_0/plots/assets_inspection_sheet.png` and `docs/iterations/iter_0/plots/iter_0_env.json`.
- Iteration 0 — NAM recon: shallow clone of `NeuralAmpModelerCore` v0.7.0 (`external/`, gitignored) and an integration plan for `nam_reamp_cli`.
- Iteration 0 — migrated reference DI inputs (`di_chug_dropE`, `di_clean_arpeggio`, `di_lead_plus24`, `di_scrapes_dead`) and `ir_4x12_synthetic.wav` into `data/test_inputs/` (gitignored, reproducible).
- Iteration 0 — formal report `docs/iterations/iter_0/iter_0_report.md`.
- Iteration 1A — strict As-Is SDD standard added to `AGENTS.md`; `docs/SPEC.md` normalized to exactly seven sections and 127 lines.
- Iteration 1A — final APVTS contract `docs/PARAMETER_REGISTRY.md`: 48 unique IDs (`10 CORE_*`, `3 SYS_*`, `35 ADV_*`), five Advanced tabs, non-APVTS UI state and bit-exact hard-bypass semantics.
- Iteration 1A — mathematical DSP RFC `docs/iterations/iter_1a/iter_1a_dsp_rfc.md` covering HIIR, ADAA1, Cytomic SVF, De-Humbucker morph, CLANK, BOIL/SUB/FOLD, Lockhart/Wright-Omega, CORE, YIN RegisterBrain, Amp Interface, safety and CPU budget.
- Iteration 1A — 1B/NAM specification `docs/iterations/iter_1a/iter_1a_skeleton_and_nam_spec.md` with pinned dependencies, isolated CMake target graph, calibrated `nam_reamp_cli`, strict/fallback behavior and OOD telemetry.
- Iteration 1A — deterministic `src/scripts/make_test_inputs.py`; six 48 kHz mono float32 synthetic WAV contracts and `iter_1a_synth_inputs.json` pass 58/58 gates with stable SHA256.
- Iteration 1A — resolved Iteration 0 decisions: `main`; plate `702.5×648.0 px`; reference knob `Ø168 px`; gold Top Bar separator/shadow; additive LED glow.
- Iteration 1A — added `src/scripts/eda_user_inputs.py` and recorded Customer inputs: 8 DI WAV verified at byte level as RIFF/PCM 48 kHz / 24-bit / stereo / 25 s, 527 NAM profiles (169 active: Peavey 5150/6505, Diezel, Marshall, Friedman; all v0.7.0 / 48 kHz) and 10 mono cab IRs (44.1/48 kHz). JSON: `docs/iterations/iter_1a/plots/iter_1a_user_inputs.json`.
- Iteration 1A — `.gitignore` now excludes the Customer's `user/gtr audio/` and `user/nam profiles/` folders plus all `user/**/*.wav|.nam|.aif*|.flac`; `user/pedal/` and `user/pinterest/` remain tracked.
- Iteration 1B — pinned `external/JUCE` 7.0.12 (`4f43011b`), header-only HIIR v1.50 (`51ec3c01`) SSE2-only, and `NeuralAmpModelerCore` v0.7.0 (`a17870c`) with Eigen (`bc3b398`) / AudioDSPTools (`0827c6c`) initialized; added `src/scripts/bootstrap_deps.sh` with commit verification.
- Iteration 1B — `CMakeLists.txt` target graph: `tenebrae_dsp`, `tenebrae_wavio`, `TenebraeAssets`, `tenebrae_ui`, `TenebraePlugin`, `Tenebrae_VST3`, `Tenebrae_Standalone`, `tenebrae_cli`, `tenebrae_ui_snapshot`, Linux-only `nam_reamp_cli`.
- Iteration 1B — pure C++20 `tenebrae_dsp`: single HIIR SSE2 2x/4x domain, bit-exact hard-bypass with 8 ms complementary crossfade, `SYS_MIX` inside the OS domain, `CORE_PUSH`, `SYS_OUTPUT`, SafetyLimiter, non-finite reset and zero-idle hibernation counters.
- Iteration 1B — `ParameterSnapshot` and the C++ registry define exactly 48 unique APVTS IDs; `parameter_layout.cpp` registers them all from the same table.
- Iteration 1B — JUCE processor/editor skeleton: `960×720` fixed window, dark palette, embedded `EBGaramond12`/`UISans`, APVTS state save/restore, `Tenebrae v0.1.0` status.
- Iteration 1B — `tenebrae_cli` modes: `--dump-params`, file processing, `--null-test`, `--silence-test`, `--hiir-phase-test`, `--multi-sr-test`, `--hibernation-test`, `--bench`.
- Iteration 1B — `tenebrae_ui_snapshot` offscreen `960×720` PNG renderer with numeric luminance/font JSON.
- Iteration 1B — Linux-only `nam_reamp_cli`: stereo→mono, Lanczos A12 resampling, `validate_nam_file`, `Reset()`/single `prewarm()`, corrected calibration sign `G_in = G_user + (L_DI − L_in,model)`, strict/fallback modes and strict OOD telemetry.
- Iteration 1B — `src/scripts/reamp_bench.py`: smart Amp-only selection per family, Mesa Oversized 4x12 V30 IR resampling/energy normalization, 4x waveshaper proxy, Vassilakis roughness/SFM/Sub-Mud/Fizz/crest metrics, `nam_baseline_1b.json`.
- Iteration 1B — `src/scripts/validate_iter_1b.py` orchestration; current result: all gates `PASS` (APVTS parity 48/48, null `0.0`, phase ripple `1.17e-6 dB`, RTF `0.0067` at 96 kHz, hibernation 3/3, NAM 16/16, Windows build/deploy).
- Iteration 1B — Windows x64 `Tenebrae.vst3` and `Tenebrae.exe` built with MinGW-w64 posix, statically linked (0 MinGW DLLs), stripped, 3 VST3 exports verified and deployed to `C:\Program Files\Common Files\VST3\Tenebrae.vst3` with matching MD5.

### Changed

- `docs/SPEC.md` now contains only current repository state, existing contracts and working commands; history, plans and code internals were removed.
- Synthetic register coverage now includes ultra-low, riff, dissonant chord, lead, two-tone and impulse/sweep probes; live Customer DI remains a separate input requirement.

### Known Issues

- `user/pedal/pedal_frame_v1.png` carries matte residue (`alpha <= 9` on ~37.6k px outside the silhouette) and 1 px antialiasing in `alpha = 250..254` (incl. the `alpha = 253` trap) — the battle asset must be cleaned before use in the UI.
- `user/pedal/pedal_reference.jpeg` and `user/pedal/background_v1.jpeg` are really PNG containers (extension mismatch).
- `background_v1.jpeg` top band vs Top System Bar `#171512` gives only `1.42:1` contrast — a separator/shadow under the bar is required.
- Live Customer DI for the ultra-low register (`D1–F#1`) and dissonant mid chords is still absent; the deterministic synthetic set covers CI registers but does not replace live material.
- The migrated live-style DI set is `44.1 kHz` while NAM models are typically `48 kHz`; `nam_reamp_cli` must resample.
- `JUCE 7.0.12`, HIIR, NAM and their submodules are present only in gitignored `external/` and must be re-created via `src/scripts/bootstrap_deps.sh` on a fresh checkout.
- The 1B wet branch is a linear passthrough; `CLANK`, `BOIL`, `SUB`, `FOLD`, `CORE`, `RegisterBrain` and the Amp Interface remain unimplemented.
- The physical Lemme pickup model is second-order all-pole; the RFC's finite zero at `20 kHz` is an explicit minimum-phase engineering extension, not a literal Lemme circuit element.
- The recommended `5150`, `Diezel` and `Marshall` NAM profiles are present but lack `input_level_dbu`; the root `_t.nam` duplicates the Diezel `(Ch 2-) EOB bal` file.
- Cab IRs mix `44.1 kHz` and `48 kHz`, so the bench must resample them.
- `EBGaramond12-Bold.ttf` subset lacks `—`, `×`, `→`, `≤`, `≥`, `≠`, `≈`, `−`, `∞`; `EBGaramond12-Regular.ttf` lacks `≈` (display font only, readouts must use `UISans`).
