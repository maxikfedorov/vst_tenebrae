<div align="center">

<img src="docs/images/brand_crest.png" alt="House FEDOROV crest" width="112">

# TENEBRAE

**by FEDOROV**

*Pre-Amp DI Sculptor & Synth Fuzz before High-Gain Amps: 5150 · Diezel · Marshall*

[![Version](https://img.shields.io/badge/version-v1.0.0-D8B878?style=flat-square)](https://github.com/maxikfedorov/vst_tenebrae/releases)
[![Status](https://img.shields.io/badge/status-v1.0.0%20%C2%B7%20released-E0662A?style=flat-square)](#project-status)
[![Format](https://img.shields.io/badge/format-VST3%20%2F%20Standalone-E0662A?style=flat-square)](#installation--building-from-source)
[![Platform](https://img.shields.io/badge/platform-Windows%20x64-14110D?style=flat-square)](#installation--building-from-source)
[![C++20 / JUCE 7](https://img.shields.io/badge/C%2B%2B20-JUCE%207.0.12-D8B878?style=flat-square)](#engineering--dsp-architecture)
[![License: GPLv3](https://img.shields.io/badge/license-GPLv3-E8DCC8?style=flat-square)](LICENSE)
[![Parameters](https://img.shields.io/badge/parameters-48-D8B878?style=flat-square)](#controls)
[![Presets](https://img.shields.io/badge/presets-15%20(Init%20%2B%2014%20factory%20%2B%20User)-14110D?style=flat-square)](#presets)
[![Hibernation](https://img.shields.io/badge/idle-hibernation%20%C2%B7%2099.8%C3%97-E0662A?style=flat-square)](#engineering--dsp-architecture)

<img src="docs/images/hero_banner.webp" alt="TENEBRAE — dark medieval pre-amp DI sculptor and synth fuzz" width="100%">

**Philosophy** · [Signature Scenarios](#signature-scenarios) · [The Instrument](#live-interface) · [Controls](#controls) · [Architecture](#engineering--dsp-architecture) · [Presets](#presets) · [Build &amp; Install](#installation--building-from-source)

</div>

---

<a id="project-status"></a>

## Project status

> **TENEBRAE `v1.0.0` — released (2026-12-14).**
> Two independent pre-amp poles in one dark medieval instrument: **CLANK**
> (nervous metallic clank without sand) and **BOIL** (readable synthesised
> fuzz), welded by a register-aware brain and a five-tab **Advanced** drawer.
>
> - **48** automatable APVTS parameters, **15** presets (`Init` + 14 factory +
>   `User` submenu), **36** Advanced controls across 5 tabs, 7 Caravaggio
>   codex plates.
> - Unified **4x HIIR SSE2** domain with ADAA1 in `double`, PolyBLEP CD4013
>   sub-octave, 2-pair reactive artwork and a live YIN-based `RegisterBrain`.
> - **Zero-Idle Hibernation** (`99.8×` speed-up on silent blocks), bit-exact
>   hard bypass, Null Test `0.0`, Silence `< −120 dBFS`, Dead-Control `48/48`,
>   `25/25` multi-SR cases.
> - **104** NAM Amp-in-the-Loop cases across 5150, Diezel, Marshall and
>   JCM800 profiles with a Mesa Oversized 4x12 V30 reference IR.
> - Static MinGW build with **0** `libstdc++` / `libgcc` /
>   `libwinpthread` DLL dependencies and an NSIS installer with a 7-layer
>   DIB `.ico` and 24-bit `BI_RGB` bitmaps (`0` warnings).

---

<a id="philosophy"></a>

## Philosophy

Most guitar distortions live at one of two poles: sterile tighten-ups or
unreadable fuzzes that turn low-tuned riffs into grey mud. Classical pedals
are also deaf to the register being played — a Drop-E palm-mute setting makes
high notes thin and complex chords collapse into intermodulation noise.

**TENEBRAE** joins both worlds *before* the amplifier:

- **Pole A — CLANK.** A De-Humbucker RLC sculptor shifts the guitar toward a
  Single/P90 resonance and removes boxy low-mids; asymmetric ADAA1 clipping
  with fast bias recovery and an Anti-Fizz LPF creates metallic bite without
  high-frequency sand; a clean `PUSH` drives the first stage up to `+20 dB`.
- **Pole B — BOIL.** A starved-rail synth fuzz (`BOIL`), an adaptive Schmitt
  + PolyBLEP CD4013 sub-octave (`SUB`) and a bounded sine wavefolder (`FOLD`)
  sit in parallel with a phase-aligned `CORE` path that preserves note edges.
- **RegisterBrain.** A lightweight four-band detector with decimated YIN f0
  tracking continuously adapts ultra-low guard, chord clarity and lead
  smoothing across `D1–F#1`, `G1–D2`, chords `E2–E4` and leads above `E4`.
- **Amp Interface.** Four linear impedance/voicing profiles — Modern (5150),
  Dark (Diezel), Crunch (Marshall) and Flat (Direct) — keep the character
  predictable across real high-gain amplifiers.

<img src="docs/images/plate_dual_pole.webp" alt="TENEBRAE dual-pole plate: CLANK and BOIL" width="100%">

<p align="center"><sub><em>The Dual Pole — CLANK and BOIL, sculpted from a raw guitar DI.</em></sub></p>

> **Signal position.** `Guitar DI (Drop E / F / Bass VI / Standard)` →
> `[TENEBRAE]` → `High-Gain Amp (5150 / Diezel / Marshall) & Cab IR`.
> Intermodulation happens inside the amplifier, so the pedal shapes the DI
> *before* the gain stage ever sees it.

---

<a id="signature-scenarios"></a>

## Signature Scenarios

Every scenario is reachable from the front panel, without opening `Advanced`.
Values are starting points, not presets set in stone.

| # | Scenario | Switches / Mode | Starting point | What the amp hears |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Loathe Clank** | `CLANK` ON only | `TIGHT 65%`, `CLANK 55%`, `PUSH +6 dB`, `REGISTER SMART` | Nervous metallic clank with clear chords and no high-end sand |
| 2 | **Modern Tight Boost** | `CLANK` ON only | `TIGHT 80%`, `CLANK 30%`, `PUSH +12 dB`, `REGISTER RAW` | Surgical palm-mute focus on ultra-low tunings |
| 3 | **Bubbling Synth-Fuzz** | `CLANK + BOIL` ON, `FUZZ MODE = BOIL` | `BOIL 75%`, `CORE 45%`, `REGISTER SMART` | Boiling synth wall with readable note outlines |
| 4 | **Sub-Weight Doom / Thall** | `BOIL` ON, `FUZZ MODE = SUB` | `WEIGHT 70%`, `CORE 50%` | Monolithic sub-octave weight without Drop E mud |
| 5 | **Metallic Wavefold Lead** | `CLANK + BOIL`, `FUZZ MODE = FOLD` | `WEIGHT 60%`, `REGISTER SMART` | Controlled harmonic scrape that smooths on high notes |
| 6 | **Complex Shoegaze Chords** | `CLANK` (+ light `BOIL`), `REGISTER = CHORD` | `REGISTER CHORD`, `CORE 65%` | Separated intervals in wide minor/add9 chords |

---

<a id="live-interface"></a>

## The instrument

Three unretouched captures from the `v1.0.0` build at `150 %` (`1440 × 1080`):

<img src="docs/images/ui_front_clank.webp" alt="TENEBRAE v1.0.0 front panel, clean CLANK with Loathe Clank preset" width="100%">

<p align="center"><sub><em>Clean CLANK — preset <code>Loathe Clank</code>, amber underglow, live IN/OUT meters.</em></sub></p>

<img src="docs/images/ui_front_eclipse.webp" alt="TENEBRAE v1.0.0 full CLANK + BOIL stack with burning knight-skeleton eclipse artwork" width="100%">

<p align="center"><sub><em>Full <code>CLANK + BOIL</code> stack — eclipse body with the burning knight-skeleton peak plate.</em></sub></p>

<img src="docs/images/ui_advanced_register.webp" alt="TENEBRAE v1.0.0 Advanced drawer, Tab IV Register with live brain monitor and Caravaggio codex" width="100%">

<p align="center"><sub><em>Advanced · IV. REGISTER — live brain monitor, Caravaggio codex and feathered Spotlight.</em></sub></p>

The enclosure reacts to the two switches: `!BOIL → v1`, `BOIL only → boil`
(peaking into `boil_v2`), `CLANK + BOIL → eclipse` (peaking into the skull).
The `Advanced` drawer slides over `170 ms` with a buffered surface, then the
feathered Spotlight (`0.0 → 1.0`, `300 ms` smoothstep) fades in; closing reverses the
sequence (`240 ms` fade-out, then the drawer drops). The drawer holds five tabs
(`I. DI SCULPT`, `II. CLANK`, `III. BOIL & FUZZ`, `IV. REGISTER`,
`V. AMP & MIDI`) with a painterly codex miniature on each.

<img src="docs/images/pedal_showcase.webp" alt="TENEBRAE pedal enclosure with medieval relief artwork" width="100%">

<p align="center"><sub><em>The enclosure — matte black metal, antique gold filigree and a dark knight fresco.</em></sub></p>

---

<a id="controls"></a>

## Controls

| Control | Function |
| :--- | :--- |
| **TIGHT** | Pre-HPF linked to `CORE_TIGHT` (`50–550 Hz`, `-2 dB @ 250 Hz` at 65 %). |
| **CLANK** | Asymmetric clipper drive + bias recovery, `900 Hz–2.8 kHz` metallic grain. |
| **PUSH** | Clean output boost `0…+20 dB` into the first amp stage. |
| **BOIL** | Pole B drive / starve intensity for `BOIL`, `SUB` and `FOLD`. |
| **WEIGHT** | Fuzz low-end density and sub-octave / folder weight. |
| **CORE** | Parallel phase-aligned Clank Core blend for note readability. |
| **REGISTER** | 3-position switch: `RAW` (bypass brain), `SMART` (adaptive), `CHORD` (chord clarity). |
| **FUZZ MODE** | Discrete rotary switch: `BOIL` / `SUB` / `FOLD`; active word and dot glow. |
| **CLANK / BOIL** | Independent footswitches with amber / ruby LEDs; `BOIL` is Latch or Momentary in Advanced. |
| **Top System Bar** | Brand crest → About, Undo/Redo, A/B slots, preset selector, `Save`, `ADVANCED`, `MIX` + Mix Lock, `OUT` + **Pole B Unity Trim** toggle (22×28, gold `#F0C76E` ON / muted `#7A6E5C` OFF), IN/OUT meters, scale `85–150 %`, tooltips. |
| **MIDI CC Learn** | Right-click any of the 48 controls to learn/clear a CC; RT-safe lock-free mapping saved in plugin state. |

### Advanced Drawer

| Tab | Contents |
| :--- | :--- |
| **I. DI SCULPT & GATE** | Input trim, gate threshold/release, De-Humbucker RLC (`Mid-Mud Cut`, `Single-Coil Resonance Freq/Q`), transient Pick Attack |
| **II. CLANK CIRCUIT** | Clipping asymmetry, knee hardness, bias recovery, Clank Focus `900–2800 Hz`, Post-Clip Fizz LPF `3.5–10 kHz` |
| **III. BOIL & FUZZ** | Starve Voltage Sag, Sputter Gate, Core/Fuzz crossover, Sub HPF + `+1 Oct`, Wavefolder Symmetry, Fuzz Post-Tone, Boil Gain |
| **IV. REGISTER BRAIN** | Brain sensitivity, Ultra-Low Guard, Mid-Chord Clarity Assist, High-Lead Smooth, detector attack/release/blanking, live Brain Monitor |
| **V. AMP & MIDI** | Amp Profile (`5150 / Diezel / Marshall / Flat`), Stack Routing (`Clank → Boil` / `Boil → Clank` / `Parallel`), Boil Latch, Oversampling `2x / 4x`, Stereo Mode, MIDI channel & CC map |

<img src="docs/images/plate_anatomy_macro.webp" alt="TENEBRAE anatomy macro plate" width="100%">

<p align="center"><sub><em>Anatomy of the instrument — every control mapped to a circuit stage.</em></sub></p>

---

<a id="engineering--dsp-architecture"></a>

## Engineering & DSP architecture

TENEBRAE is a dependency-free `tenebrae_dsp` C++20 core wrapped by a JUCE 7
editor (`tenebrae_ui` / `TenebraePlugin`). The DSP core never includes JUCE,
APVTS, NAM or file I/O; a flat POD `ParameterSnapshot` crosses the boundary
once per block with zero allocations, mutexes or `juce::String` in
`processBlock`.

- **Signal path:** `DI Sculpt → RegisterBrain → CLANK / BOIL / CORE → Stack
  Routing → PUSH → Amp Interface → SYS_OUTPUT → SafetyLimiter`.
- **One shared HIIR domain:** `2x` or `4x`, `dry/CLANK/BOIL` up/down-sampled
  through the same domain; `SYS_MIX` blended inside with 2-tap ADAA
  compensation (`ripple 0.056 dB`).
- **Non-linear cores:** Padé `fastTanh`/`log(cosh)`, ADAA1 in `double` for
  BOIL pinch and FOLD, adaptive Schmitt + PolyBLEP CD4013 for SUB, all
  strictly SSE2 (`-mfpmath=sse -msse2`, no AVX2).
- **Pole B unity trim (switchable):** static parametric compensation
  `BOIL 0…-4.5 dB`, `SUB 0…-2.5 dB`, `FOLD 0…-7.5 dB` scaled by
  `CORE_BOIL`; the Top Bar button right of `OUT` bypasses it (raw boost into
  the amp), state stored outside APVTS and preserved across presets. Stack
  trims keep the three routing topologies within `< 0.1 dB` (`0.017 dB`).
- **Zero-Idle Hibernation:** silent blocks cost a few microseconds; wake is
  instantaneous with zero added latency (`99.76×` speed-up measured).
- **Hard bypass:** `8 ms` complementary crossfade to bit-exact `out = in`
  (`max_abs_diff = 0.0`).
- **Measured QA:** Null Test `0.0`, Silence `-1000 dBFS`, HIIR phase ripple
  `0.056242 dB`, Dead-Control `48/48`, Multi-SR × Block `25/25`
  (`44.1–192 kHz × 16–4096`), CPU `RTF @ 96 kHz` = `0.027916` mono /
  `0.053899` dual.

<img src="docs/images/dsp_benchmarks_v1.webp" alt="TENEBRAE v1.0.0 DSP measurements: De-Humbucker and TIGHT curves, Two-Tone ASR and SUB guard, NAM Amp-in-the-Loop centroids" width="100%">

<p align="center"><sub><em>Real v1.0.0 measurements — De-Humbucker / TIGHT response, Two-Tone ASR and SUB &lt; 35 Hz guard, NAM Amp-in-the-Loop centroids. Raw numbers in <code>docs/iterations/iter_6/plots/prepare_release_media.json</code>.</em></sub></p>

<details>
<summary><strong>Deep Dive Plate: The Martyr Close-up &amp; Release Art</strong></summary>

<br>

<img src="docs/images/plate_martyr_closeup.webp" alt="TENEBRAE Martyr close-up plate — the knight in field flowers" width="100%">

<p align="center"><sub><em>Plate II — The Martyr close-up: the burning knight that appears on the loud peak of <code>CLANK + BOIL</code>.</em></sub></p>

The artwork is not decoration: the two reactive pairs mirror the two audio
poles. `BOIL only` peaks into the cracked helmet (`boil_v2`); `CLANK + BOIL`
peaks into the skull on eclipse. The live UI render, the banner and the
enclosure all draw from the same obsidian-and-gold palette (`#14110D`,
`#D8B878`, `#E0662A`, `#C8241C`, `#E8DCC8`).

<img src="docs/images/promo_poster.webp" alt="TENEBRAE vertical promotional poster" width="46%">

</details>

<img src="docs/images/studio_rig.webp" alt="TENEBRAE in a studio rig between guitar DI and high-gain amplifier" width="100%">

<p align="center"><sub><em>Where it lives: on the DI track, before the high-gain amplifier and cab IR.</em></sub></p>

> **Audio demos.** All 14 factory presets and the DSP probes are reproducible
> offline without a DAW from deterministic test inputs:
>
> ```bash
> # Render a preset through the CLI (wet DI WAV + JSON peak telemetry)
> ./build_linux/tenebrae_cli --in data/test_inputs/synth_riff_A1_48k.wav \
>   --out data/iter_local/loathe_clank.wav --preset A1 \
>   --param CORE_TIGHT=65 --param CORE_CLANK=55 --param CORE_PUSH=6
>
> # Full v1.0.0 release QA (DSP, UI, media, installer, Windows deploy)
> .venv/bin/python src/scripts/validate_iter_6.py
> ```
>
> The repository intentionally keeps no heavy `.wav` files; every demo is one
> command away and regenerated deterministically from `data/test_inputs/`.
>
### The Rite in Motion

TENEBRAE is not only heard — it is witnessed. These two silent reels are
painted from the same obsidian-and-gold palette as the instrument: candle-lit
metal, a knight in field flowers, and the slow breath of a pedal forged in the
dark. Let them play; when a frame stays with you, step closer and open the full
1280×720 reel from the `v1.0.0` Release.

<p align="center">
  <a href="https://github.com/maxikfedorov/vst_tenebrae/releases/download/v1.0.0/vid_pedal.mp4">
    <img src="docs/images/vid_pedal_preview.webp" alt="TENEBRAE — The Altar: pedal reliquary in motion" width="78%">
  </a>
</p>

<p align="center"><sub><em><strong>I · The Altar</strong> — the pedal resting in its storm-lit reliquary, gold filigree breathing against black metal.<br>Click the frame to open <code>vid_pedal.mp4</code>.</em></sub></p>

<p align="center">
  <a href="https://github.com/maxikfedorov/vst_tenebrae/releases/download/v1.0.0/vid_knight.mp4">
    <img src="docs/images/vid_knight_preview.webp" alt="TENEBRAE — The Vigil: knight and ember in motion" width="78%">
  </a>
</p>

<p align="center"><sub><em><strong>II · The Vigil</strong> — the knight keeps his oath in field flowers while the eclipse ember wakes behind the strings.<br>Click the frame to open <code>vid_knight.mp4</code>.</em></sub></p>

---

<a id="presets"></a>

## Presets

`Init` (immutable registry defaults) is followed by **14 factory presets**,
and every user save lands in the `User` submenu (stored per user in the JUCE
properties file):

| # | Preset | Focus |
| :-: | :--- | :--- |
| 1 | **Loathe Clank** | Drop E / Bass VI clank with chord clarity |
| 2 | **Loathe Clank Bright** | Brighter P90 response, `PUSH +12 dB` |
| 3 | **Fortin Tight** | Surgical palm-mute boost on ultra-lows |
| 4 | **Fortin Tight Extreme** | `TIGHT 95 %`, `PUSH +16 dB`, aggressive mud cut |
| 5 | **Bubbling Synth-Fuzz** | Parallel `CLANK + BOIL` bubbling wall |
| 6 | **Bubbling Breakdown** | Deep BOIL starve with high sputter gate |
| 7 | **Sub-Weight Wall** | `SUB` analog sub-octave weight |
| 8 | **Sub-Weight Doom** | Extended sub + `+1 oct` blend, darker tone |
| 9 | **Metallic Wavefold** | `FOLD` conditioned metallic harmonics |
| 10 | **Metallic Wavefold Lead** | Lead-smoothed wavefold with `PUSH +6 dB` |
| 11 | **Shoegaze Chords** | `REGISTER = CHORD`, open add9 clarity |
| 12 | **Shoegaze Cathedral** | Higher CORE blend and chord assist |
| 13 | **Singing Lead** | Smooth lead register, tamed fizz |
| 14 | **JCM800 Crusher** | Mid-focused crunch profile into Marshall |

Preset selector: `Init → separator → 14 factory → separator → User` submenu;
the `<` / `>` arrows cycle the whole list.

---

<a id="installation--building-from-source"></a>

## Installation & building from source

### For musicians (Windows x64)

1. Download the latest **Windows x64 Setup** or **Portable ZIP** from
   **[GitHub Releases](https://github.com/maxikfedorov/vst_tenebrae/releases)**.
2. Run `Tenebrae_v1.0.0_Windows_x64_Setup.exe`. The NSIS installer copies the
   VST3 bundle to `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, optionally
   installs `Tenebrae.exe` to `C:\Program Files\FEDOROV\Tenebrae\` with a Start
   Menu shortcut, and registers a clean uninstaller.
3. In Ableton Live, rescan plugins and insert **TENEBRAE** on the DI track
   **before** the amp sim or cab IR.
4. Prefer a portable install? The ZIP contains the same VST3 bundle,
   `Tenebrae.exe`, `README.txt` and `LICENSE`; copy them manually.

> Requires a 64-bit Windows 10/11 host and a VST3-capable DAW. No iLok, no
> online activation.

### For developers (WSL2 → Windows x64)

**Prerequisites:** WSL2 Ubuntu, CMake ≥ 3.22, Ninja or Make, GCC/Clang for the
Linux stands, MinGW-w64 with the POSIX thread model, NSIS, Python 3.10+.

```bash
# 1. Clone with the pinned JUCE 7.0.12 dependency
git clone https://github.com/maxikfedorov/vst_tenebrae.git
cd vst_tenebrae

# 2. Pinned external dependencies (JUCE 7.0.12, HIIR v1.50, NAM v0.7.0) + .venv
bash src/scripts/bootstrap_deps.sh
bash src/scripts/bootstrap_env.sh

# 3. Native Linux tools (headless CLI + offscreen UI snapshot)
cmake -S . -B build_linux -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build_linux -j"$(nproc)"

# 4. Windows x64 VST3 + Standalone (cross-compiled, statically linked, stripped)
cmake -S . -B build_win -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=cmake/toolchain-mingw-w64-x86_64.cmake \
  -DCMAKE_BUILD_TYPE=Release
cmake --build build_win -j"$(nproc)" --target Tenebrae_VST3 Tenebrae_Standalone
```

**Release stand**

```bash
# Regenerate media, banner, .ico and installer bitmaps from user/media/
.venv/bin/python src/scripts/prepare_release_media.py

# Full numerical QA (44/44 release gates)
.venv/bin/python src/scripts/validate_iter_6.py

# Package Setup.exe, Portable.zip and SHA256SUMS.txt, then deploy
bash src/scripts/build_release_artifacts.sh
bash src/scripts/deploy_vst3.sh --system
```

Architecture, DSP mathematics and parameter contracts live in
[`docs/SPEC.md`](docs/SPEC.md), [`docs/MANIFEST.md`](docs/MANIFEST.md) and
[`docs/PARAMETER_REGISTRY.md`](docs/PARAMETER_REGISTRY.md); iteration evidence
is under [`docs/iterations/`](docs/iterations/) and engine/UI rules under
[`docs/runbooks/`](docs/runbooks/).

---

<a id="license--credits"></a>

## License & credits

TENEBRAE is free software released under the
**[GNU General Public License v3.0](LICENSE)**. You may use, study, share and
modify it; derivative works must remain under the same license.

Built with **[JUCE 7.0.12](https://juce.com/)** (GPLv3 option), **HIIR** and
**NeuralAmpModelerCore**. Product concept, DSP architecture, sound design,
art direction and code: **Maxim Fedorov (FEDOROV)**.

<div align="center">
  <img src="docs/images/brand_crest.png" alt="House FEDOROV crest" width="88">
  <br>
  <sub>TENEBRAE · PRE-AMP DI SCULPTOR &amp; SYNTH FUZZ · v1.0.0 RELEASED</sub>
</div>
