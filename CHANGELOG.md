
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
- Iteration 0 — numerical CV audit `src/scripts/eda_pedal_assets.py` (no vision model) producing `docs/reports/iter_0_plots/iter_0_eda.json`, `docs/reports/iter_0_plots/assets_inspection_sheet.png` and `docs/reports/iter_0_plots/iter_0_env.json`.
- Iteration 0 — NAM recon: shallow clone of `NeuralAmpModelerCore` v0.7.0 (`external/`, gitignored) and an integration plan for `nam_reamp_cli`.
- Iteration 0 — migrated reference DI inputs (`di_chug_dropE`, `di_clean_arpeggio`, `di_lead_plus24`, `di_scrapes_dead`) and `ir_4x12_synthetic.wav` into `data/test_inputs/` (gitignored, reproducible).
- Iteration 0 — formal report `docs/reports/iter_0_report.md`.

### Known Issues

- `user/pedal/pedal_frame_v1.png` carries matte residue (`alpha <= 9` on ~37.6k px outside the silhouette) and 1 px antialiasing in `alpha = 250..254` (incl. the `alpha = 253` trap) — the battle asset must be cleaned before use in the UI.
- `user/pedal/pedal_reference.jpeg` and `user/pedal/background_v1.jpeg` are really PNG containers (extension mismatch).
- `background_v1.jpeg` top band vs Top System Bar `#171512` gives only `1.42:1` contrast — a separator/shadow under the bar is required.
- The migrated DI set does not cover the ultra-low register (`D1–F#1`) or dissonant mid chords, and is `44.1 kHz` while NAM models are typically `48 kHz`.
- `EBGaramond12-Bold.ttf` subset lacks `—`, `×`, `→`, `≤`, `≥`, `≠`, `≈`, `−`, `∞`; `EBGaramond12-Regular.ttf` lacks `≈` (display font only, readouts must use `UISans`).
