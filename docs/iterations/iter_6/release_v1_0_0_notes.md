# TENEBRAE v1.0.0 — Pre-Amp DI Sculptor & Synth Fuzz

![TENEBRAE v1.0.0](https://github.com/maxikfedorov/vst_tenebrae/raw/main/docs/images/releases/release_v1_0_0_banner.webp)

**TENEBRAE `v1.0.0`** is the first stable release of FEDOROV's dual-pole
pre-amp DI sculptor and synth fuzz for 64-bit Windows VST3 and Standalone.

Two independent poles — **CLANK** (metallic clank without high-frequency sand)
and **BOIL** (starved synth fuzz with `BOIL / SUB / FOLD` and phase-aligned
`CORE`) — sit before high-gain amplifiers such as the 5150, Diezel, Marshall
and JCM800, guided by a register-aware **RegisterBrain**, four **Amp Interface**
profiles and a five-tab **Advanced** drawer.

## Highlights

- **48** automatable APVTS parameters, **15** presets (`Init` + 14 factory +
  `User` submenu), **36** Advanced controls across 5 tabs and 7 Caravaggio
  codex plates.
- Unified **4x HIIR SSE2** domain with ADAA1 in `double`, PolyBLEP CD4013
  sub-octave, **Zero-Idle Hibernation**, bit-exact hard bypass and a static
  Pole B unity trim (`BOIL −4.5 dB`, `SUB −2.5 dB`, `FOLD −7.5 dB` at 100 %).
- **Sequenced drawer/Spotlight animation:** `170 ms` buffered slide, then a
  `300 ms` smoothstep Spotlight fade-in; closing fades out in `240 ms` before the slide.
  The old 10 px dark band above the drawer was removed — only the 1 px gold
  line remains.
- **Switchable Pole B Unity Trim:** button right of `OUT` (`22×28`, same as
  Mix Lock) toggles `BOIL −4.5 / SUB −2.5 / FOLD −7.5 dB` static trim;
  ON icon `#F0C76E`, OFF `#7A6E5C` raw boost. State lives outside APVTS
  (48 IDs unchanged), persists across presets and plugin state.
- **2-pair reactive enclosure:** `BOIL only → boil / boil_v2`,
  `CLANK + BOIL → eclipse / skull`, with a clean amber `v1` when BOIL is off.
- Windows x64 VST3 + Standalone built with static MinGW-w64 (0 MinGW DLL
  dependencies, 3 VST3 exports, stripped), a 7-layer BGRA DIB `.ico`, 24-bit
  `BI_RGB` NSIS bitmaps and a Modern UI 2 installer with **0 warnings**.
- Full release documentation: museum-grade `README.md`, GNU GPLv3 `LICENSE`,
  live `v1.0.0` UI captures, release banner and DSP measurement chart.

## Verified QA

- Null Test `0.0`, Silence `-1000 dBFS`, HIIR phase ripple `0.056 dB`,
  Dead-Control `48/48`, Multi-SR × Block `25/25`, CPU RTF `0.028` mono,
  Hibernation `> 90×`.
- 14/14 factory presets finite and below `-0.09 dBFS`; stack-order RMS spread
  `0.017 dB`; NAM smoke on 5150 / Diezel / Marshall / JCM800: `0` non-finite,
  `0` out-of-distribution.
- UI self-test `36/36`, MIDI CC Learn round-trip, User preset save/load,
  sequenced Spotlight, `0` broken README images, `0` NSIS warnings,
  `validate_iter_6.py`: **44/44 PASS**.
- Assets `5 128 988 B` = `4.8914 MiB` (`<= 5.0 MiB`), `36` files.

## Installation (Windows x64)

1. Run `Tenebrae_v1.0.0_Windows_x64_Setup.exe`.
   - VST3 → `C:\Program Files\Common Files\VST3\Tenebrae.vst3`
   - Standalone (optional) → `C:\Program Files\FEDOROV\Tenebrae\Tenebrae.exe`
2. Or use `Tenebrae_v1.0.0_Windows_x64_Portable.zip` (same VST3 bundle,
   Standalone, `README.txt`, `LICENSE`).
3. Rescan plug-ins in Ableton Live and insert **TENEBRAE** on the DI track
   **before** the amp sim / cab IR.

Requires 64-bit Windows 10/11. No iLok, no online activation.

## SHA-256

| Artefact | Size (bytes) | SHA-256 |
| :--- | ---: | :--- |
| `Tenebrae_v1.0.0_Windows_x64_Setup.exe` | `9 026 819` | `0e31b9d1892acb373e14c3629f6c2889aafa16fe33858671c2c2f028df62caa7` |
| `Tenebrae_v1.0.0_Windows_x64_Portable.zip` | `16 572 253` | `9b03b301be8fae65f7f69419edaf9ac2bfffc43fd9a9cf21cc9e4406c8c92c11` |

## The Rite in Motion

TENEBRAE is a world before it is a signal chain. These two silent reels —
ritual, unhurried, cut from the same cloth as the enclosure — belong to the
same dusk as the pedal: black metal, candle smoke, field flowers and the ember
that wakes on the peak. Let them play. If a frame holds you, the full
1280×720 MP4 is one click away.

<p align="center">
  <a href="https://github.com/maxikfedorov/vst_tenebrae/releases/download/v1.0.0/vid_pedal.mp4">
    <img src="https://github.com/maxikfedorov/vst_tenebrae/raw/main/docs/images/vid_pedal_preview.webp" alt="TENEBRAE — The Altar (pedal showcase)" width="49%">
  </a>
  <a href="https://github.com/maxikfedorov/vst_tenebrae/releases/download/v1.0.0/vid_knight.mp4">
    <img src="https://github.com/maxikfedorov/vst_tenebrae/raw/main/docs/images/vid_knight_preview.webp" alt="TENEBRAE — The Vigil (visual reel)" width="49%">
  </a>
</p>

<p align="center"><sub><em><strong>I · The Altar</strong> — <code>vid_pedal.mp4</code> · the pedal in its reliquary &nbsp;&nbsp;|&nbsp;&nbsp; <strong>II · The Vigil</strong> — <code>vid_knight.mp4</code> · the knight and the waking ember</em></sub></p>

## Licence

GNU General Public License v3.0 — Copyright (C) 2026 Maxim Fedorov.
