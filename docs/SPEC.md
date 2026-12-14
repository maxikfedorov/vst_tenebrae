# TENEBRAE — текущая системная спецификация (As-Is)

**Область:** фактическое содержимое репозитория и рабочие контракты. **Ветка:** `main`.

**C++ runtime:** релизный двухполюсный C++20 движок `v1.0.0` в едином HIIR 4x домене: Полюс A (`DI Sculpt`, `CLANK`, `PUSH`, `Amp Interface`) + Полюс B (`BOIL/SUB/FOLD`, `CORE`, статический unity-trim) + `RegisterBrain` + Transient Ducking + Shared Glue + `Mono Sum` fast path. Сборка строго SSE2 (`-mfpmath=sse -msse2`, без AVX2). Боевой UI `v1.0.0`: `AdvancedDrawer` (5 вкладок, `36/36` контролов, 7 полотен Караваджо, `170 ms` buffered slide + последовательный `Spotlight`: открытие `slide → fade 300 ms`, закрытие `fade 240 ms → slide`), feathered `SpotlightOverlay`, подсветка слов `FUZZ MODE`, `AboutOverlay`, RT-safe `MidiCcRouter`, подменю `User` пресетов. Windows x64 VST3/Standalone `v1.0.0`, NSIS `Setup.exe` и `Portable.zip`.

## 1. Назначение и границы системы

TENEBRAE — pre-amp DI Sculptor и synth-fuzz для гитарного DI перед хайгейн-усилителем. Репозиторий содержит SDD-контур, контракты параметров, числовой аудит, детерминированные тестовые входы и боевой C++20: `tenebrae_dsp` с единым HIIR 2x/4x, APVTS ровно на `48` ID, боевой JUCE-редактор `960×720` (`85..150%`), Top System Bar, 2-парная реактивная логика корпуса (`pedal_boil` → `pedal_boil_v2`, `pedal_eclipse` → `pedal_skull`), `Init` + 14 заводских + пользовательские пресеты в подменю `User`, Undo/Redo, A/B, Mix Lock, выдвижная шторка `Advanced`, feathered `SpotlightOverlay`, `AboutOverlay`, MIDI CC Learn, Linux CLI, Windows VST3/Standalone, медиа-витрина, `README.md`, GNU GPLv3 `LICENSE`, NSIS `Setup.exe`, `Portable.zip` и `SHA256SUMS.txt`. Полюс A и Полюс B проверены NAM Amp-in-the-Loop.

## 2. Карта модулей

| Путь | Ответственность |
| :--- | :--- |
| `AGENTS.md`, `docs/MANIFEST.md`, `docs/SPEC.md` | Регламент, целевой продукт/UX, текущее состояние (As-Is). |
| `README.md`, `LICENSE` | Витрина GitHub (`v1.0.0`, живые скриншоты, DSP-график, управление, установка) и GNU GPLv3. |
| `docs/PARAMETER_REGISTRY.md` | Контракт `48` APVTS ID. |
| `docs/images/` | Showcase (`hero_banner.webp`, `social_preview.jpg`, `brand_crest.png`, плиты, `promo_poster.webp`), 3 живых UI-скриншота, `dsp_benchmarks_v1.webp`, `releases/release_v1_0_0_banner.webp`. |
| `docs/iterations/` | Отчёты `iter_<ID>_report.md`, plots, RFC и материалы 1B–6. |
| `docs/runbooks/` | Toolchain, DSP/NAM и JUCE UI инварианты. |
| `CMakeLists.txt`, `cmake/` | Граф целей Linux/Windows, SSE2, MinGW toolchain, вшивка ассетов, `.rc` ресурс Standalone. |
| `src/dsp/parameter_registry.h` | Единый реестр `48` параметров, типы, диапазоны, defaults, `ParameterSnapshot`. |
| `src/dsp/tenebrae_engine.*` | Два полюса в одном HIIR-домене, `RegisterBrain`, stack routing (`-0.5/+2.2/+0.9 dB`), Transient Ducking, Shared Glue, hard-bypass, hibernation, `Mono Sum`/`Dual Mono`, `SYS_MIX`, SafetyLimiter. |
| `src/dsp/hiir_domain.h`, `zdf_svf.h` | HIIR 2x/4x домен (`dry/CLANK/BOIL` + down-sampler); TPT/ZDF SVF, RBJ bell/shelf, `BiquadPoleZero`. |
| `src/dsp/di_sculpt_stage.h` | Stage 0: DC20, Input Trim, Gate, De-Humbucker morph, Guard LPF, Mud Cut, Pick Attack. |
| `src/dsp/clank_stage.h` | Base-rate Pre-HPF/Mid-Clank, OS ADAA1 clipper, dynamic bias (hold 8), Anti-Fizz. |
| `src/dsp/boil_stage.h` | Base-rate Pre-HPF/LR4 `CORE`; OS `BOIL` ADAA1 pinch, `SUB` Pre-LPF+adaptive Schmitt+PolyBLEP CD4013, `FOLD` 2 kHz conditioning + sine `k=1.2..3.4` ADAA1; статический trim `BOIL 0..-4.5 dB`, `SUB 0..-2.5 dB`, `FOLD 0..-7.5 dB` × `CORE_BOIL`. |
| `src/dsp/register_brain.h` | 4 полосы, Tilt/SFM, onset-rate, decimated YIN, октавная коррекция, веса и lock-free телеметрия. |
| `src/dsp/amp_interface.h`, `pole_a_presets.h` | Четыре линейных профиля Amp Interface (`20 ms` xfade); заводские пресеты `A1..A3`, `B1..B4`. |
| `src/processor/parameter_layout.*` | Регистрация `48` APVTS ID из общего реестра. |
| `src/processor/plugin_processor.*` | `AudioProcessor` (`acceptsMidi=true`), APVTS, снимок раз в блок, `MidiCcRouter`, state `MIDI_CC_MAP`. |
| `src/processor/midi_cc_router.*` | RT-safe `CC(0..127) -> paramIndex(0..47)`, lock-free atomics, `Learn`, `ValueTree MIDI_CC_MAP`, канал `Omni/1..16`. |
| `src/processor/plugin_editor.*`, `preset_manager.*` | Редактор `960×720`: 2-парная логика, подсветка слов `FUZZ MODE`, последовательный drawer/Spotlight, About, readout, MIDI-меню, `Init` + 14 factory + `User`, double-click reset. |
| `src/ui/tenebrae_look_and_feel.*`, `layout_loader.*`, `sprite_mip_cache.*` | Палитра, вшитые шрифты; парсер `layout.json`; кэш/мипы, full-plate маски (`boil_v2` + bloom), 7 codex + About. |
| `src/ui/sprite_mip_cache.*` (доп.) | Вшивает `icon_trim.png` из `user/pedal/icon_trim.png` (256² RGBA, glyph 14 px). |
| `src/ui/rotary_knob.*`, `toggle_switch_3way.*`, `footswitch_button.*`, `glow_led.*` | v2-крутилки/`FUZZ`, 3-поз. `REGISTER`, футсвичи, LED, MIDI-контекст и индикаторы. |
| `src/ui/top_system_bar.*` | Top Bar 960 px: бренд (About), Undo/Redo, A/B, пресеты (`Init`/14 factory/`User` submenu, ширина `158 px`), Save, `ADVANCED`, MIX/OUT + `mix_lock`/`out_trim` (`22×28`), метры, меню; `icon_trim.png` тонируется `#F0C76E`/`#7A6E5C`. |
| `src/ui/advanced_layout.*`, `advanced_drawer.*`, `adv_controls.*` | 5 вкладок, 36 контролов, `170 ms` slide только `setTopLeftPosition`, buffered-to-image, Codex Canvas, info-ячейки; `onSlideFinished`/`onActiveTabChanged`; `top_shadow` отсутствует. |
| `src/ui/spotlight_overlay.*`, `about_overlay.*` | Feathered quarter-res `240×64` маска (`3×` box blur, `r=5`), кольца `1.5 px` `#D8B878` alpha `0.85`, fade `0→1` `300 ms` / `1→0` `240 ms` smoothstep, `onFadeFinished`; About `640×404` `v1.0.0`. |
| `src/cli/tenebrae_cli.cpp`, `tenebrae_ui_snapshot.cpp`, `nam_reamp_cli.cpp`, `wav_io.*` | Registry/пробы/CPU-аудит; offscreen PNG+JSON и self-test (включая последовательность drawer/Spotlight); Linux NAM re-amp; RIFF/WAVE I/O. |
| `src/scripts/` | Bootstrap, EDA, synth, NAM bench, Python-эталоны, калибровки, `prepare_release_media.py`, валидаторы 1B–6, `build_release_artifacts.sh`, deploy. |
| `installer/tenebrae.nsi`, `tenebrae.rc`, `assets/tenebrae.ico`, `assets/nsis_*.bmp` | NSIS MUI2 установщик (`0` warnings), 7-слойный BGRA DIB `.ico`, 24-bit `BI_RGB` BMP, иконка Standalone. |
| `assets/` | `4` шрифта, `15` PNG, `13` JPEG, `layout.json` + `advanced_layout.json` (`29 548 B`); вшито с `presets_4b.json`. |
| `external/`, `data/test_inputs/`, `user/` | Pinned JUCE/HIIR/NAM (gitignored); синтетические WAV и DI/IR (WAV gitignored); read-only исходники Заказчика. |

## 3. Внешние контракты и точки входа

| Точка | Вход | Выход |
| :--- | :--- | :--- |
| `src/scripts/bootstrap_deps.sh` / `bootstrap_env.sh` | Pins JUCE/HIIR/NAM/Eigen/AudioDSPTools; `.venv` | Проверенные `external/` и Python-окружение. |
| `src/scripts/validate_iter_1b..6.py` | Собранные CLI/UI/Windows-артефакты | `validation_iter_*.json`, PNG-коллажи, PASS/FAIL. |
| `src/scripts/calibrate_assets.py` | `user/pedal/*` | `pedal_*`, `pedal_boil_v2.jpg`, `pedal_boil_v2_bloom.png`, спрайты, `layout.json` с `fuzz_mode_word_rects`/`dot_centers`. |
| `src/scripts/calibrate_media_5a.py` | `user/media/codex/*`, `05_about_banner.jpeg` | 7 `codex_*.jpg`, `about_banner.jpg`, `advanced_layout.json` (`v1.0.0`), `calibration_iter_5a.json`. |
| `src/scripts/prepare_release_media.py` | `user/media/*` (read-only), CLI, NAM, UI snapshot | `installer/assets/tenebrae.ico`, BMP, `docs/images/*`, `release_v1_0_0_banner.webp`, `prepare_release_media.json`. |
| `src/scripts/build_release_artifacts.sh` | `build_win/*`, `installer/*`, `LICENSE` | `dist/Tenebrae_v1.0.0_Windows_x64_Setup.exe`, `Portable.zip`, `SHA256SUMS.txt`, `.temp/release_nsis.log`. |
| `tenebrae_cli` + `--in`/`--out`/`--preset`/`--param` | WAV и значения | Обработанный float32 WAV + JSON (`peak_db`, `non_finite`). |
| `tenebrae_cli --null-test` / `--silence-test` / `--hiir-phase-test` / `--zdf-parity-test` / `--tight-sweep-test` | WAV / — | `max_abs_diff`, `worst_peak_db`, ripple, кривые АЧХ. |
| `tenebrae_cli --dead-control-all` / `--multi-sr-test` / `--hibernation-test` / `--stack-order-test` | WAV / — | `48/48`, `25/25` + RTF, speedup, RMS spread. |
| `tenebrae_cli --boil-sub-fold-test` / `--register-classify` / `--aliasing-test` | WAV / — | SUB/FOLD метрики, `w_*`/`f0`, ASR. |
| `tenebrae_ui_snapshot` | `--state`, `--preset-index`, `--boil-on`, `--clank-on`, `--drawer-tab`, `--scale`, `--brain-mock`, `--midi-mock`, `--about`, `--self-test`, `--midi-self-test` | PNG + JSON; self-test `36/36`, MIDI round-trip, User, буфер, двухфазный Spotlight. |
| `nam_reamp_cli` | `.nam`, WAV, флаги калибровки | Mono float32 WAV + телеметрия JSON. |
| `Tenebrae_VST3` / `Tenebrae_Standalone` | — | Windows x64 MinGW `v1.0.0` артефакты; `.exe` с `.rsrc` иконкой. |
| `deploy_vst3.sh --system` | `build_win/.../Tenebrae.vst3` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, сверка MD5, проверка отсутствия per-user дубля. |

- `tenebrae_cli` и `tenebrae_dsp` не зависят от JUCE/APVTS/NAM; `nam_reamp_cli` линкует NAM только на Linux.
- Все CLI печатают строгий JSON в stdout; ошибки идут в stderr и ненулевой код.

## 4. Ключевые сущности и схемы данных

| Сущность | Схема |
| :--- | :--- |
| `ParamSpec` / `ParameterSnapshot` | `id`, `type`, `minValue`, `maxValue`, `defaultValue`, `logarithmic`, `choiceLabels`; плоский POD `std::array<float,48>`. |
| APVTS contract | `10 CORE_*` + `3 SYS_*` + `35 ADV_*`; ровно `48`, без дублей. |
| `EngineDiagnostics` | `bypassLatched`, `sleeping`, `sleepTransitions`, `wakeTransitions`, `nonFiniteCount`. |
| Pole A/B state | Stage 0, CLANK (Pre-HPF, ADAA1, bias, Fizz), BOIL/SUB/FOLD (`CORE` LR4, pinch/Schmitt/PolyBLEP/folder, static trim), `RegisterControls`, Amp Interface. |
| `RegisterTelemetry` | `alignas(64)` атомики `wSub/wRiff/wChord/wLead/f0Hz/aperiodicity/onsetRate/rSub/rLow/rMid/rHigh/sfm`. |
| `assets/layout.json` | `canvas 960×720`: Top Bar, body, 5 full-plate states (`boil_v2`), 6 knobs, REGISTER, FUZZ MODE + `fuzz_mode_word_rects[3]` / `fuzz_mode_dot_centers[3]`, footswitches, LEDs, drawer contract. |
| `assets/advanced_layout.json` | Компактный JSON `29 548 B` (`v1.0.0`): `drawer` (без `top_shadow`), `spotlight`, `typography`, `tabs[5]` (36 controls + 3 info), `about` `v1.0.0`, `contrast_pairs`, `param_display_names`. |
| UI state + A/B | `PropertiesFile` (`uiScale`, tooltips, reactive, mixLocked) + два полных `ValueTree`-снимка; Mix Lock сохраняет `SYS_MIX`. |
| `MIDI_CC_MAP` | Non-APVTS `ValueTree` (`<MIDI_CC_MAP><CC number="20" param="CORE_TIGHT"/></MIDI_CC_MAP>`) в state плагина. |
| `MidiCcRouter` atomics | `array<atomic<int>,128> ccToParam`, `atomic<int> learnTarget/lastLearnedCc`, `array<atomic<float>,48> pendingCcNorm`, `array<atomic<bool>,48> pendingCcDirty`, `revision`. |
| UI-анимация `Advanced` | `DrawerPhase {Idle, OpeningSlide, OpeningFade, ClosingFade, ClosingSlide}`; открытие `slide 170 ms → fade 300 ms`; закрытие `fade 240 ms → slide 170 ms`; `stopTimer()` в покое. |
| `poleBUnityTrim` | `std::atomic<bool>` в `TenebraeEngine` (default `true`), `ValueTree` свойства `uiScale/tooltips/reactiveArtwork/mixLocked/poleBUnityTrim` вне APVTS; не сбрасывается пресетами/A-B. |
| Release media | 7-слойный ICO (DIB 32-bit, без PNG), BMP 24-bit `BI_RGB`, WebP `RGB` method=6 (витрина `<450 KB`, UI `<380 KB`), баннер `1600×800`, `dsp_benchmarks_v1.webp`. |
| Release packages | `Setup.exe` (`9 026 819 B`), `Portable.zip` (`16 572 253 B`), `SHA256SUMS.txt`; видео `user/media/video/*.mp4` не коммитятся. |

- Калибровка NAM: `G_in,dB = G_user + (L_DI − L_in,model)`; calibrated output `L_out − L_out,user`; normalized `−18 − loudness`.
- Hard-bypass: `CORE_CLANK_ON=false && CORE_BOIL_ON=false` → `8 ms` xfade → побитовый `out=in`; `SafetyLimiter` колено `0.80`, потолок `−0.1 dBFS`.
- `SYS_MIX` смешивает dry/wet внутри единого HIIR-домена до downsampling с `k`-кратной 2-tap ADAA-компенсацией.

## 5. Конфигурация и внешние интеграции

| Компонент | Фактическое состояние |
| :--- | :--- |
| Host toolchain | cmake `3.22.1`, ninja `1.10.1`, g++ `11.4.0`, MinGW-w64 posix GCC `10`, binutils `2.38`, NSIS, windres. |
| Python | `.venv`, Python `3.10.12`; numpy, scipy, matplotlib, soundfile, Pillow, fontTools. |
| JUCE / HIIR / NAM | JUCE `7.0.12`; HIIR v1.50 (SSE2); NAM v0.7.0 (Linux-only). |
| Linux build | `build_linux/`, Ninja, цели `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli`, `Tenebrae_VST3`; строго SSE2. |
| Windows build | `build_win/`, MinGW, SSE2, `-static`, strip, `VST3_AUTO_MANIFEST FALSE`, `NEEDS_MIDI_INPUT TRUE`; **`v1.0.0`**, `0` MinGW DLL, `3` экспорта (`ExitDll`, `GetPluginFactory`, `InitDll`), `.rsrc` в `Tenebrae.exe`; `JUCE_MODAL_LOOPS_PERMITTED=1` только у `tenebrae_ui_snapshot`. |
| Windows deploy | VST3 `12 053 482 B` MD5 `105fabe644e9c763f0149ab927ef237d`; Standalone `13 630 552 B` MD5 `63bf53b569b29ec99a5bb7e9014a8e4e`; system deploy MD5 совпал, per-user дубль отсутствует. |
| NAM profiles / Cab IR | `527` `.nam`; эталонный Mesa Oversized 4x12 V30; `4` семейства (`5150_6505`, `Diezel`, `Marshall`, `JCM800`). |
| Customer DI | `8` WAV в `user/gtr audio/`; 48 kHz / 24 bit / stereo; `user/media/` read-only и в `.gitignore`. |
| TIGHT / De-Humbucker | `fc=50+500·(TIGHT/100)^1.42`; Source `2100/1.05`, P90 `3900/1.80`, Single `4800/2.40`, Bass VI `3300/1.40`. |
| Amp Interface | Modern `HPF130 + shelf -1.5@110 + bell +1.8@2.2k`; Dark `HPF60 + shelf +2@90 + bell +2.2@3.2k + LPF8.2k`; Crunch `HPF85 + bell +3@1.2k + LPF6.2k +4 dB`; Flat unity. |
| Pole B trim | Static parametric output trim: `BOIL 0..-4.5 dB`, `SUB 0..-2.5 dB`, `FOLD 0..-7.5 dB` × `CORE_BOIL`; отключается кнопкой `out_trim` (`poleBUnityTrim=false` → `poleBTrimDb=0`); stack trims `-0.5/+2.2/+0.9 dB`; stack spread `0.017 dB`. |
| Presets A/B | `Init` + `14` factory (A1–A3, B1–B4 + product overrides) + `User` в `PropertiesFile`; выбор в popup `Init / factory / User` submenu. |
| UI assets 4A/4B/5A/5C/6 | `assets/`: `36` файлов, `5 128 988 B` = **`4.8914 MiB`** (`<=5.0`); `icon_trim.png` `3 347 B`; `pedal_boil_v2.jpg` q86 `268 289 B`, `pedal_boil_v2_bloom.png` `93 304 B`, 7 codex `273 790 B`, About `83 657 B`. |
| Hardware fit 4A/4B | Body `644.951×595`; крутилки `Ø72.110`; `REGISTER` 3 спрайта `256×256`; `FUZZ` `-34.06/+0.26/+34.18°`; drawer `y=304` (1 px линия `#8A6D3B`, без верхней тени). |
| Advanced 5B/5C/6 | `top_y=304`; вкладки `5×170×36`; сетка `4×2` `157.5×162`; Codex `[692,358,252,334]`; About `640×404` + баннер `620×170`; `36/36` registry parity; `STACK ORDER` 3 строки `22 px`, `BOIL LATCH` `Momentary/Latch`. |
| Spotlight 5C/6 | Quarter-res `240×64`, `3` box blur (`r=5`), эллипсы `rx 46/ry 66`, offset `12 px`, кольца `1.5 px` `#D8B878` alpha `0.85`; veil `#0D0B09` alpha `0.42`; `5/5` разных паттернов; band error `1.42`. |
| MIDI CC 5B | `SYS_MIDI_CHANNEL` `0=Omni, 1..16`; right-click у `48` контролов; `MIDI_CC_MAP` вне APVTS; `0` аллокаций/мьютексов в `processBlock`. |
| Release media 6 | `tenebrae.ico` `372 526 B`; `nsis_wizard.bmp` `154 542 B`; `nsis_header.bmp` `25 818 B`; UI screenshots `1440×1080`; banner `1600×800`; `dsp_benchmarks_v1.webp` `111 906 B`. |

- `.gitignore` исключает `external/`, `build_*`, `dist/`, `.venv/`, `.temp/`, `data/iter_*/` и `user/media/`, WAV/NAM/AIFF/FLAC внутри `user/`.
- `user/` read-only: ни один скрипт не изменяет его содержимое.

## 6. Инварианты и жёсткие ограничения

- Vision-анализ изображений запрещён; инспекция только численная (`PIL`/`numpy` JSON `PASS/FAIL`).
- `tenebrae_dsp` не включает JUCE/APVTS/NAM/I/O; `processBlock` без аллокаций, мьютексов и `juce::String`.
- Hard-bypass: после `8 ms` `out[n]=in[n]` побитово, `max_abs_diff == 0.0`.
- Тракт: `DI Sculpt -> RegisterBrain -> CLANK/BOIL/CORE -> Stack Routing -> PUSH -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter`; состояния `double`, аудио `float`.
- Единый HIIR-домен `2x`/`4x`; `SYS_MIX 50/50` ripple `<0.5 dB`; `Silence Sweep < −120 dBFS`; Multi-SR × Block `25/25`.
- CPU SSE2: `RTF @ 96 kHz Mono Sum < 0.032` (факт `0.0279`); `Dual Mono < 0.07` (факт `0.0539`); hibernation `>= 3x` (факт `99.76x`).
- Все не-ASCII строки C++ проходят через `juce::String::fromUTF8`; `utf8_source_audit == 0`.
- `Dead-Control 48/48`: `46` аудио-параметров + `SYS_MIDI_CHANNEL` + `ADV_BOIL_LATCH`.
- `A1` C++ vs Python: корреляция `>0.95`; 2B NAM `60` кейсов, `Sub-Mud 5150 <16.5%`, `Presence/Clank <= 0.20`; 3C `SUB <0.5% <35 Hz`, FOLD ASR `<= -55 dB`, Ultra-HF `<0.08%`, NAM `104` кейса, `B3 Presence/Clank <= 0.22`.
- 2-парная логика: `BOIL_ON && !CLANK_ON` → `boil` в `BOIL/SUB/FOLD`, `CLANK+BOIL` → `eclipse`, пик `boil` → `boil_v2`, пик `eclipse` → `skull`; подсветка слов `FUZZ MODE` активна/inactive.
- `Advanced`: `36/36` set+undo+redo+preset reset; `timerCallback()` без `resized()`/`setBounds()`; `setBufferedToImage(true)` во время slide и `false` в покое; последовательность открытия `slide→fade`, закрытия `fade→slide`; верхняя тень `y=294..304` удалена (проверка ошибки предсказанной вуали `1.42 < 3.0`).
- `User` submenu (`Init`/14 factory/User) self-test save/load/cleanup; trim toggle default ON, survives preset/state round-trip, OFF removes attenuation (`B1 +3.62 dB`, `B2 +1.53 dB`, `B3 +3.53 dB` RMS; `0` non-finite); `0` JUCE splash; `assets <= 5.0 MiB` (`4.8914 MiB`).
- Windows VST3 `v1.0.0`: `0` MinGW DLL, экспорты `ExitDll`/`GetPluginFactory`/`InitDll`, stripped; Standalone `.rsrc` с иконкой; `JUCE_MODAL_LOOPS_PERMITTED=1` только у `tenebrae_ui_snapshot`.
- Релиз: итог `validate_iter_6.py` **`44/44 PASS`**; 14 пресетов finite и peak `<= -0.100 dBFS`; NAM smoke 4 усилителя `0` non-finite / `0` OOD; NSIS `0` warnings; `sha256sum -c` PASS; `README.md` без битых ссылок; `LICENSE` GNU GPLv3.
- Python только через `.venv`; `docs/SPEC.md <= 235` строк, ровно `7` разделов; `docs/iterations/iter_6/iter_6_report.md` — 5 секций.

## 7. Команды запуска и проверки

```bash
bash src/scripts/bootstrap_deps.sh
bash src/scripts/bootstrap_env.sh
cmake -S . -B build_linux -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build_linux -j4
./build_linux/tenebrae_cli --dump-params
./build_linux/tenebrae_cli --null-test --in data/test_inputs/synth_riff_A1_48k.wav
./build_linux/tenebrae_cli --silence-test
./build_linux/tenebrae_cli --hiir-phase-test
./build_linux/tenebrae_cli --dead-control-all
./build_linux/tenebrae_cli --multi-sr-test
./build_linux/tenebrae_cli --hibernation-test
./build_linux/tenebrae_cli --stack-order-test --in data/test_inputs/synth_riff_A1_48k.wav
./build_linux/tenebrae_ui_snapshot --self-test
./build_linux/tenebrae_ui_snapshot --midi-self-test
./build_linux/tenebrae_ui_snapshot --drawer-tab 3 --brain-mock --scale 150 --out /tmp/t4.png
.venv/bin/python src/scripts/prepare_release_media.py
.venv/bin/python src/scripts/validate_iter_6.py
cmake -S . -B build_win -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/toolchain-mingw-w64-x86_64.cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build_win -j4 --target Tenebrae_VST3 Tenebrae_Standalone
bash src/scripts/build_release_artifacts.sh
bash src/scripts/deploy_vst3.sh --system
wc -l docs/SPEC.md
git status --short
```

Ожидаемые проверки:

- `tenebrae_cli --dump-params`: ровно `48` уникальных ID; DSP-пробы: Null `0.0`, Silence `-1000 dBFS`, HIIR `0.056242 dB`, Dead-Control `48/48`, Multi-SR `25/25`, stack spread `0.017 dB`.
- `tenebrae_ui_snapshot --self-test`: `pass=true`, `36/36` Advanced, MIDI end-to-end, `User` пресет, буфер скольжения, `drawer_sequence_open_slide_then_fade=true`, `drawer_sequence_close_fade_then_slide=true`, таймеры спят.
- `prepare_release_media.py`: все гейты `true`; `docs/iterations/iter_6/plots/prepare_release_media.json`.
- `validate_iter_6.py`: **`44/44 PASS`**, `docs/iterations/iter_6/plots/validation_iter_6.json`, контактный лист `release_v1_0_0_visual_check.png` (`2232×1436`).
- `validate_iter_5c.py`: **`29/29 PASS`**; `validate_iter_4a.py`: `14/14`; `validate_iter_4b.py`: `36/36`; `validate_iter_5b.py`: `27/27`.
- `build_release_artifacts.sh`: `Setup.exe` `9 026 819 B`, `Portable.zip` `16 572 253 B`, `sha256sum -c` PASS, `.temp/release_nsis.log` без warnings.
- `docs/SPEC.md`: не более `235` строк и ровно семь разделов; `git status --short`: пусто после коммита.
