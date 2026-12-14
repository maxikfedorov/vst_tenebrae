
# Changelog

All notable changes to **TENEBRAE by FEDOROV** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [Unreleased]

### Added

- Iteration 5A — calibrated 7 Caravaggio codex plates from `user/media/codex/*.jpeg` (PNG RGBA containers sniffed via PIL) to `assets/codex_*.jpg`: central square crop, `LANCZOS` to `384×384`, TrueColor RGB JPEG `q=84`, `subsampling=0`, `optimize=True`; audit `mode=RGB`, `std 26.3–44.9`, edge ring luma `14.2–30.4 < 45`.
- Iteration 5A — calibrated About banner `assets/about_banner.jpg` `930×255` RGB JPEG `q=86` from central vertical strip `3061×839` of `user/media/05_about_banner.jpeg`; aspect `3.647059`, `std 42.65`.
- Iteration 5A — canonical `assets/advanced_layout.json` (`tenebrae.advanced_layout/1`): drawer `[0,304,960,416]`, 5 tabs (`170×36`), `36/36` registry controls (`35 ADV_* + SYS_MIDI_CHANNEL`) + 3 info cells, card grid `157.5×174` (`Ø56` knob), Codex Canvas `248×248` + caption `96 px`, spotlight `0.42`/hole `44`, `AboutOverlay` `640×430` + banner `620×170`, typography floor and 13 contrast pairs.
- Iteration 5A — `src/scripts/calibrate_media_5a.py` (media calibration + layout generator + budget audit) and `src/scripts/validate_iter_5a.py` (`8/8` gates: codex, banner, budget `4.5696 MiB <= 4.65`, `36/36` parity, geometry/air/contrast, contract completeness, mockups, Phase-A scope) with 2 collages `mockup_5a_tabs_1_to_3.png` and `mockup_5a_tabs_4_5_and_about.png` (`1976×1586`).
- Iteration 5A — RFC `docs/iterations/iter_5a/iter_5a_adv_rfc_5b.md`: C++20/JUCE 7 contract for `AdvancedDrawer` (220 ms ease-out, 60 FPS, timer stops at rest, `setVisible` after `addAndMakeVisible`, preset-value double-click), `AboutOverlay`, `MidiCcRouter` (lock-free 128-atomic map, `MIDI_CC_MAP` `ValueTree` outside APVTS), right-click Learn/Clear/Reset and runbook invariants.
- Iteration 5A — report `docs/iterations/iter_5a/iter_5a_report.md`; `docs/SPEC.md` synced to 245 lines / 7 As-Is sections; Phase A changed no C++ or CMake files.
- Iteration 4B-fix3 — Undo/Redo lamps now poll `UndoManager::canUndo/canRedo` on the existing 20 Hz Top Bar meter tick, so the first gesture after load or A/B switch lights them without clicking.
- Iteration 4B-fix3 — immutable `Init` preset inserted first in the preset list (registry defaults, cannot be overwritten); preset count `15`.
- Iteration 4B-fix3 — double-click on the 6 knobs, `FUZZ MODE`, `MIX`/`OUT`, `REGISTER` and footswitches now resets to the value stored in the currently loaded preset (fallback: registry default), through the existing `ParameterAttachment` gesture path.
- Iteration 4B-fix3 — `PresetManager::valueForParameter()` and `tenebrae_ui_snapshot --self-test` checks `init_preset` and `preset_value_reset`.
- Iteration 4B-fix3 — live Ableton Live audition approved by the customer: Undo lamps, `Init`, preset-value double-click, v2 knobs, 3-position REGISTER, underglow, readout and Top Bar accepted.
- Iteration 4B-fix2 — `knob_tenebrae.png` rebuilt from `user/pedal/knob_tenebrae_flat_v2.png` with original bead-blasted texture/knurling preserved (`sector_uniformity 15.667` recorded honestly), alpha cleanup, hole fill `0`, RANSAC centre `0.432 px`, marker `0.029°`.
- Iteration 4B-fix2 — new 3-position `REGISTER` sprites `assets/sw_pos_{up,center,down}.png` `256×256` extracted from `toggle_register_3pos.png`; common nut scale covers the baked nut by `+1.5 px`, centre alignment `0.0 px`, `hole_pixels 0`, `bore_no_black_hole true`; old `sw_lever_*` removed; 55 ms crossfade through centre for RAW↔CHORD.
- Iteration 4B-fix2 — `pedal_underglow.png` `240×180` 8-bit L ambient mask (Gaussian σ `56 px` in 960×720 coordinates, border alpha `0.0`, max canvas step `0.0196`); the eight stepped rectangles are gone.
- Iteration 4B-fix2 — editor-level `KnobReadoutOverlay` above all controls with dynamic width (`text + 18 px`), `[8, 952]` clamp, `bottom = knobTop - 6`; 6 top knobs and MIX/OUT use it, `FUZZ MODE` shows outline only; knobs/toggle bounds padded `+8 px` with visible-circle hit tests.
- Iteration 4B-fix2 — Top Bar brand tightened to `84 px`; divider rolled back to `102` (−22 px), preset reduced to `186 px` (−20%) and the freed space distributed as inter-group air; preset selector has a dark/gold frame, dedicated `[name | 12 px * | 4 px gap | 18 px v | 6 px]` slots, ellipsis text, larger A/B glyphs and a direction-flipping copy arrow.
- Iteration 4B-fix2 — `tenebrae_ui_snapshot` gained `--readout`, `--ab`, `--fuzz-hover` and `--outline-knob/radius/thickness`, reports readout bounds/text; approved default outline `+10% / 1.5 px` and renders with `JUCE_DISPLAY_SPLASH_SCREEN=0` / `JUCE_REPORT_APP_USAGE=0` on every JUCE target.
- Iteration 4B-fix2 — `src/scripts/render_knob_outline_variants.py` renders the 4×3 approval sheet `docs/iterations/iter_4b/plots/knob_outline_variants.png` (`3/5/10/15%` radius × `1.0/1.5/2.0 px`).
- Iteration 4B-fix2 — `validate_iter_4b.py`: `34/34` gates (`snapshot_no_juce_splash`, `underglow_smooth_falloff`, `knob_texture_preserved`, `toggle_3pos_nut_alignment`, `knob_hover_readout_no_clip`, `fuzz_hover_unclipped`, `preset_dirty_star_no_overlap`, `ab_arrow_flips_direction`), `14/14` presets, assets `4.1736 MiB`, refreshed collages.
- Iteration 4B-fix — reactive skull wake-up: the Top Bar 20 Hz meter tick now restarts the editor's 60 FPS artwork timer when fresh audio appears (`getReactiveLevel() > 1e-4`), tested by `tenebrae_ui_snapshot --self-test` (`sleep → wake`, `reactive_level 0.984`).
- Iteration 4B-fix — `assets/pedal_emissive_{boil,eclipse,skull}.png` `527×486` blooms generated from the hot warm armour/lava/eye pixels (Gaussian σ `4` + `14`, posterised for `~84–88 KB` each); the old expanded `1.2%` silhouette is gone and replaced by a soft `8`-layer underglow plus an audio-driven emissive layer over the plate.
- Iteration 4B-fix — clean satin-anodised knob cap (`r < 0.78R` flattened, four-sector uniformity `0.0/255`, outer knurling and white marker preserved) and a more delicate Layer-3 specular.
- Iteration 4B-fix — `REGISTER` lever sprites `+20%` (`80.607 → 96.728 px`) and a dark threaded steel bushing + convex chrome pivot dome that closes the native nut bore for `RAW / SMART / CHORD`.
- Iteration 4B-fix — Top System Bar re-laid out on the exact `vst_glitch_knight` 960 px grid (28 px controls, `153/184/216/289/315/499/525/571/695/729/787/819/925`, 1 px dividers, preset `180 px`); undo/redo icons strictly `16×16`, Mix Lock `14×14`, floppy Save icon, no squeezed text, MIX/OUT hover readouts and an `A > B` copy-flash animation.
- Iteration 4B-fix — `JUCE_REPORT_APP_USAGE=0` added next to `JUCE_DISPLAY_SPLASH_SCREEN=0`.
- Iteration 4B-fix — `validate_iter_4b.py`: `27/27` gates (skull wake, splash off, 3 blooms, cleaned cap, covered bore, reference grid), `14/14` presets, assets `4.0284 MiB`, refreshed 2× Top Bar and 3× knob/REGISTER collages.
- Iteration 4B-fix2 — Windows x64 `v0.4.0` rebuilt; VST3 MD5 `92bbc47a9efda0f470d99742082e7efc`, Standalone `68d9c3a7c5a26fafbd1c561d8f9c5aa9`, `0` MinGW DLL, system deploy OK.
- Iteration 4B-fix — Windows x64 `v0.4.0` rebuilt and redeployed system-wide; VST3 MD5 `7b01ad601d6e3fe29e54d20efc4dc898`, Standalone `a8b6e30aaccadb109b767b5975f9f85e`, `0` MinGW DLL.
- Iteration 4B — build rollback from AVX2 to strict SSE2 (`-O3 -fno-math-errno -ffp-contract=fast -mfpmath=sse -msse2`), project version `0.4.0`; CMake now embeds `assets/*.jpg`, `assets/layout.json` and `presets_4b.json` into `TenebraeAssets`.
- Iteration 4B — live JUCE faceplate: `SpriteMipCache` (synchronous full-plate alpha masks), `LayoutData`, 3-layer knobs, discrete `FUZZ MODE`, `REGISTER` spring lever, variant-A footswitches with momentary/latch, amber/ruby LEDs and full 4-stage crossfade with edge-only glow and audio-reactive skull.
- Iteration 4B — Top System Bar: FEDOROV/TENEBRAE, Undo/Redo, A/B snapshots, 14 factory presets + user presets in `PropertiesFile`, Save, inactive ADVANCED status, MIX + Mix Lock, OUT, IN/OUT meters, UI scale `85/100/115/130/150%`, Tooltips and Reactive Artwork flags.
- Iteration 4B — `tenebrae_ui_snapshot` state/fuzz/register/scale/pressed render flags and `--self-test` for Undo/Redo, A/B and Mix Lock.
- Iteration 4B — `src/scripts/validate_iter_4b.py`: `21/21` gates, `14/14` presets, SSE2 CPU `RTF 0.0287` mono / `0.0537` dual, hibernation `>100x`, two UI collages in `docs/iterations/iter_4b/plots/`.
- Iteration 4B — Windows x64 `v0.4.0` deployed system-wide to `C:\Program Files\Common Files\VST3\Tenebrae.vst3`; MD5 `edfc779f5534c190c57238cc5c54294b`, no per-user duplicate.
- Iteration 4A — reproducible CV pipeline `src/scripts/calibrate_assets.py` (no vision model): cleaned `pedal_body.png` `1054×972`, three **full-plate** variants `pedal_boil/eclipse/skull.jpg` `1054×972` q86 (sub-pixel registration residual `0.046 px`, same crop, clipped by the body alpha) and `assets/layout.json`.
- Iteration 4A — 3-layer black knob: `knob_tenebrae.png` `512×512`, RANSAC-style circle fit, marker angle error `0.2553°`, centre offset `0.5306 px`, soft angular light equalisation (skew `30.334 → 24.667`), static specular Layer 3 contract.
- Iteration 4A — measured hardware fit and `960×720` layout: body `644.951×595.000` with `38.5 px` air above/below, 6 knobs `Ø72.110 px` (min gap `24.321 px`, −5% vs first `4A-fix`), `REGISTER` native nut `Ø46.033 px` + lever, `FUZZ MODE` dots `-34.055/+0.260/+34.175°` (asymmetry `0.12°`), footswitch variant A `Ø56.052 px`, LED `R_bounds=45.543 px`, Top Bar `13.681:1`, Advanced drawer `y=304`.
- Iteration 4A — 14-preset Iteration 4B contract (`src/scripts/iter_4a_presets.py`, `docs/iterations/iter_4a/presets_4b.json`), every snapshot rendered through `tenebrae_cli` with `non_finite=0` and peak `<= -0.09 dBFS`.
- Iteration 4A — `src/scripts/validate_iter_4a.py`: `14/14` gates including `fuzz_mode_3_dot_arc`, `pedal_air_margins`, `knob_visible_diameter_75_78`, `glow_no_art_blur`; three Python mockups and `validation_iter_4a.json`.
- Iteration 4A — `docs/iterations/iter_4a/iter_4a_ui_rfc_4b.md`: 4-state full-plate crossfade `380 ms`, silhouette-edge glow `max_alpha=0.14` (zero alpha inside the knight), skull threshold `-12 dBFS`, Glitch-Knight Top Bar reference, presets and mandatory `4B` rollback `-march=x86-64-v3 → -mfpmath=sse -msse2` with `RTF < 0.032`.
- Iteration 4A — asset budget `4 168 113 B` (`3.975 MiB`, limit `4.2 MiB`): removed cropped `art_*` patches/mask and unused `knob_black.png`, `fs_base.png`, `sw_base.png`; `4A-fix` removed the red disc glow over the knight and corrected `FUZZ MODE` dot detection.
- Iteration 3C — unified single HIIR 2x/4x domain (`src/dsp/hiir_domain.h`): one shared OS mixing buffer and one shared down-sampler for both poles, linear pre-filters kept at the base rate; removed the 2x fast-path from `B1b`/`B4`, all presets now run full 4x.
- Iteration 3C — production `--hiir-phase-test` now measures the real engine at `SYS_MIX 50/50`: A1 `0.0015 dB`, B1 linear `0.056 dB`, B1 50 % `0.000 dB`, B1b stack `0.000 dB`.
- Iteration 3C — `BOIL` first pinch moved to ADAA1 (double, `log(cosh)` antiderivative + 28 Hz DC blocker), feed-forward starve/rail/sputter stage moved to base rate; fuzz-sine tone becomes a 2-stage resonant LPF below 1.2 kHz with a 4.6 kHz ceiling.
- Iteration 3C — `SUB` detector Pre-LPF `370 Hz`, adaptive hysteresis `max(noiseFloor, 0.25·env)`, 2-point PolyBLEP CD4013 divider and 4-pole `ADV_SUB_HPF`.
- Iteration 3C — `FOLD` pre-conditioning 24 dB/oct LPF at `2 kHz`, musical fold depth `k=1.2+2.2·w` and `<=4.6 kHz` smoothing; two-tone ASR `-69.04 dB` (was `-42.99 dB`), Ultra-HF `0.0000066 %` (was `0.355 %`).
- Iteration 3C — Transient Ducking (`-4..-6 dB` on BOIL for 12-18 ms, base-rate envelope) and Shared Glue ADAA1 soft-saturation after the pole sum; stack trims recalibrated to `-0.5 / +2.2 / +0.9 dB` (spread `0.03 dB`).
- Iteration 3C — `tenebrae_cli --duck-glue-test`; `--multi-sr-test` accepts `--preset`; version raised to `0.3.5`; `-march=x86-64-v3` baseline; `B3` recalibrated dark (`CORE_BOIL 60`, `CORE_WEIGHT 40`, `tone 1400`, `fizz 2400`).
- Iteration 3C — `src/scripts/validate_iter_3c.py`: 3B-vs-3C comparison, `104` NAM cases (incl. `Marshall JCM800 2203`), audition WAVs and three PNG dashboards.
- Iteration 3C — Windows x64 `Tenebrae.vst3`/`Tenebrae.exe` rebuilt as `v0.3.5`, stripped, 3 exports verified and deployed to `C:\Program Files\Common Files\VST3\Tenebrae.vst3`.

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
- Iteration 2A — `src/scripts/reamp_bench.py` now applies a fixed `-6.0 dB` post-IR headroom pad and reports separate pre-cab (`wet_di`, `amp_di`) and post-cab metric domains: Ultra-HF/Alias, DC, two-tone ASR, OOD, Sub-Mud, Clank Band `1.0–3.2 kHz`, Post-Cab Fizz `3.8–6.8 kHz`, Presence/Clank ratio, centroid, roughness and SFM.
- Iteration 2A — `src/scripts/proto_clank_2a.py`: deterministic Pole A prototype with Stage 0 (DC/trim/gate/De-Humbucker RLC morph/guard/mud/pick), 4x CLANK LED-like asymmetric clipper with ADAA1 in `double`, dynamic bias, Zero-Point Law, Anti-Fizz LPF, drive compensation, `PUSH` and four ZDF Amp Interface profiles.
- Iteration 2A — corrected RFC 1A clipper antiderivative (`-u - 0.5` for `u < -1`) and ADAA bias handling (bias held constant over the integration interval), removing a unit jump that produced alias spikes.
- Iteration 2A — `src/scripts/validate_iter_2a.py`: 13/13 gates and 64/64 NAM cases; silence `0.0`, 50/50 phase ripple `0.030/0.251 dB`, ASR `-47.47 -> -49.74 dB` (`4x+ADAA`), HF control `7.0/7.3 kHz` `-21.34 -> -43.97 dB`, De-Humbucker peaks `3.55/4.30/2.80 kHz`.
- Iteration 2A — NAM results: 5150 Sub-Mud `31.84 -> 12.15%` and `26.00 -> 6.25%` (A1), Clank Band growth `+15.0/+24.9/+16.1 pp` on 5150/Diezel/Marshall, Presence/Clank ratio `<=0.20`, A3 max OOD `6.85%` (Marshall), Diezel `--override-in-dbu 18` OOD `0`.
- Iteration 2A — Amp Interface convergence: cross-amp centroid CV `0.211` vs `0.230` Flat, Clank Band CV `0.244` vs `0.267`; 18 A/B audition WAVs in gitignored `data/iter_2a/audition/`; plots `clank_fr_and_dehum.png`, `clank_transfer_and_asr.png`, `nam_comparison_2a.png`.

- Iteration 2B — production C++20 Pole A: `src/dsp/zdf_svf.h` (Cytomic TPT/ZDF SVF + RBJ bell/shelf + `BiquadPoleZero`), `di_sculpt_stage.h` (DC20, trim, hysteresis gate, De-Humbucker morph, guard, dynamic Mud/Pick), `clank_stage.h` (Pre-HPF `50+500·(TIGHT/100)^1.42`, Mid-Clank, HIIR 2x/4x, ADAA1, dynamic bias, Anti-Fizz, DC, drive compensation, PUSH), `amp_interface.h` (four profiles, `20 ms` crossfade), `fast_math.h` (Padé `fastTanh`, tabulated `log cosh`) and `pole_a_presets.h`.
- Iteration 2B — `tenebrae_engine` now runs `DI Sculpt -> CLANK -> PUSH -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter`, keeps bit-exact hard-bypass, `Mono Sum`/`Dual Mono`, hibernation and zero allocations in `processBlock`; HIIR include path is public for the offline probes.
- Iteration 2B — `tenebrae_cli` gained `--preset A1|A2|A3`, `--zdf-parity-test`, `--tight-sweep-test`, `--dead-control-pole-a` and `--aliasing-test`; `--hiir-phase-test` now measures the production ClankStage at 2x and 4x.
- Iteration 2B — calibrated `TIGHT` curve `50+500·(TIGHT/100)^1.42` (A1 `321.2 Hz`, A2 `447 Hz`, 100% `550 Hz`) plus a `-2 dB @ 250 Hz` dip only above 65%; `DEHUM_MIX` is now the sole De-Humbucker morph control.
- Iteration 2B — recalibrated `A2 Modern Tight Boost` against the NAM bench: `TIGHT 85`, `CLANK 30`, `PUSH +14`, `DEHUM Single 50%`, `MUD 65`, `PICK 45`, `FIZZ 5.7 kHz`; this brings Diezel `Presence/Clank` below `0.20` while keeping 5150 Sub-Mud `<16.5%`.
- Iteration 2B — `src/scripts/validate_iter_2b.py`: production-C++ gates for null/silence/phase/ASR/tight/De-Humbucker/ZDF parity/A1 parity/`24/24` Dead-Control/Multi-SR/CPU plus the 60-case NAM matrix, 18 audition WAVs and three PNG dashboards.

- Iteration 3A — phase-A Python prototype `src/scripts/proto_boil_register_3a.py`: `BOIL` starved voltage-sag/sputter with Zero-Point Law, `SUB` register-safe sub-octave with 4-pole `ADV_SUB_HPF` guard and harmonic weight, `FOLD` Lockhart and bounded-sine comparison, LR4 `CORE`, three `ADV_STACK_ORDER` topologies and `RegisterBrain` two-contour sidechain.
- Iteration 3A — `RegisterBrain` calibration: 4-band energies, SFM/Tilt, decimated YIN CMNDF, pick-transient blanking and continuous weights; an octave-root correction plus slow rolling minimum recovers the weak fundamentals of live Customer DI (`Fast Riff dop F` ~43.7 Hz, `Riff C#` ~34.5 Hz).
- Iteration 3A — `src/scripts/validate_iter_3a.py`: 14/14 gates including silence/Zero-Point, CORE/BOIL phase, `SUB < 35 Hz` guard, Lockhart-vs-sine head-to-head, stack-order balance, register classification, pick blanking, musical-effect proof and the 60-case NAM matrix with 12 audition WAVs and three PNG dashboards.
- Iteration 3A — calibrated production choices for 3B: bounded-sine `FOLD` (ASR `-80.93 dB` vs Lockhart `-53.97 dB`, `9` vs `28` ops/sample), fixed stack trims `{-2.5, +7.5, +4.3} dB`, per-preset trims and full CPU budget plan in `docs/iterations/iter_3a/iter_3a_rfc_3b.md`.


- Iteration 3B — production C++20 Pole B: `src/dsp/boil_stage.h` (`BOIL` two-stage pinch + starved rail + sputter gate, `SUB` Schmitt/CD4013 sub-octave with resonant LPF and +1 oct rectifier, `FOLD` bounded sine `k=1.2+3w` with ADAA1, LR4 `CORE`) and `src/dsp/register_brain.h` (4 bands, Tilt/SFM, onset-rate, decimated YIN, octave-root correction, pick blanking, lock-free telemetry).
- Iteration 3B — `tenebrae_engine` now runs both poles in all three `ADV_STACK_ORDER` topologies, applies global `SYS_MIX` for the BOIL path, keeps bit-exact hard-bypass/hibernation and uses the `Mono Sum` single-channel fast path; dual-pole BOIL presets run a calibrated 2x fast path, pure modes and FOLD keep 4x.
- Iteration 3B — factory presets `B1_pure_boil`, `B1b_boil_stack`, `B2_sub_wall`, `B3_fold_perc`, `B4_shogaze_chord`; `ADV_BOIL_GAIN` recalibrated for a crushing, dominant synth-fuzz body.
- Iteration 3B — `tenebrae_cli` gained `--boil-sub-fold-test`, `--register-classify`, `--stack-order-test`, `--pick-blanking-test` and `--dead-control-all`; `--multi-sr-test` now covers `44.1/48/88.2/96/192 kHz × 16..4096` with both poles + brain.
- Iteration 3B — `src/scripts/validate_iter_3b.py`: `16/16` gates, `84/84` NAM cases, `48/48` Dead-Control, `RTF 0.0239 @ 96 kHz Mono Sum`, `34` audition WAVs and three PNG dashboards.
- Iteration 3B — Windows x64 `Tenebrae.vst3`/`Tenebrae.exe` rebuilt as `v0.3.0`, statically linked, 3 exports verified and deployed to `C:\Program Files\Common Files\VST3\Tenebrae.vst3`.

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
- Pole A 2B deliberately deviates from the Architect's A2 draft (`DEHUM_MIX 50%`, `CLANK 30%`, `MUD 65%`) because `Single 100% @ 4.8 kHz` pushed the Diezel post-cab `Presence/Clank` above `0.20`; the rest of A2 (`TIGHT 85`, `PUSH +14`, `FIZZ 5.7 kHz`) is preserved.
- The `2x` phase path reuses the same 2-tap ADAA compensation and measures `~0.95 dB` ripple at `14 kHz`; the production/default `4x` domain is `~0.23 dB`, below the `0.5 dB` gate.
- Windows x64 VST3/Standalone rebuild and system deploy are deferred to the next pass by the Customer's instruction; Linux DSP, CLI and NAM validation are complete.
- Pole A 2B keeps the 2A calibration deviations from RFC 1A: De-Humbucker source `2100 Hz`, Bass VI `3300 Hz`, drive compensation `1/(1+9c)`; the Pre-HPF taper is superseded by the 2B `50+500·(TIGHT/100)^1.42` curve.
- The physical Lemme pickup model is second-order all-pole; the RFC's finite zero at `20 kHz` is an explicit minimum-phase engineering extension, not a literal Lemme circuit element.
- The recommended `5150`, `Diezel` and `Marshall` NAM profiles are present but lack `input_level_dbu`; the root `_t.nam` duplicates the Diezel `(Ch 2-) EOB bal` file.
- Cab IRs mix `44.1 kHz` and `48 kHz`, so the bench must resample them.
- `EBGaramond12-Bold.ttf` subset lacks `—`, `×`, `→`, `≤`, `≥`, `≠`, `≈`, `−`, `∞`; `EBGaramond12-Regular.ttf` lacks `≈` (display font only, readouts must use `UISans`).
