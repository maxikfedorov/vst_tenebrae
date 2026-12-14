# TENEBRAE — текущая системная спецификация (As-Is)

**Область:** фактическое содержимое репозитория и рабочие контракты. **Ветка:** `main`.

**C++ runtime:** боевой двухполюсный C++20 движок `v0.5.5` в едином HIIR 4x домене: Полюс A (`DI Sculpt`, `CLANK`, `PUSH`, `Amp Interface`) + Полюс B (`BOIL/SUB/FOLD`, `CORE`) + `RegisterBrain` + Transient Ducking + Shared Glue + `Mono Sum` fast path. Сборка строго SSE2 (`-mfpmath=sse -msse2`, без AVX2). Python-прототипы 2A/3A остаются калибровочными эталонами. Боевой UI `v0.5.5`: `AdvancedDrawer` (5 вкладок, `36/36` контролов, 7 полотен Караваджо, `170 ms` buffered slide), мягкий feathered `SpotlightOverlay`, подсветка слов `FUZZ MODE`, `AboutOverlay`, RT-safe `MidiCcRouter`, подменю `User` пресетов.

## 1. Назначение и границы системы

TENEBRAE — pre-amp DI Sculptor и synth-fuzz для гитарного DI перед хайгейн-усилителем. Репозиторий содержит SDD-контур, контракты параметров, числовой аудит, детерминированные тестовые входы и боевой C++20: `tenebrae_dsp` с единым HIIR 2x/4x, APVTS ровно на `48` ID, боевой JUCE-редактор `960×720` (`85..150%`), Top System Bar, 2-парная реактивная логика корпуса (`pedal_boil` → `pedal_boil_v2`, `pedal_eclipse` → `pedal_skull`), `Init` + 14 заводских + пользовательские пресеты в подменю `User`, Undo/Redo, A/B, Mix Lock, выдвижная шторка `Advanced` (`170 ms`, `setBufferedToImage`), feathered `SpotlightOverlay`, `AboutOverlay`, MIDI CC Learn, Linux CLI и Windows VST3/Standalone `v0.5.5`. Полюс A и Полюс B проверены NAM Amp-in-the-Loop.

## 2. Карта модулей

| Путь | Ответственность |
| :--- | :--- |
| `AGENTS.md`, `docs/MANIFEST.md`, `docs/SPEC.md` | Регламент, целевой продукт/UX, текущее состояние (As-Is). |
| `docs/PARAMETER_REGISTRY.md` | Контракт `48` APVTS ID. |
| `docs/iterations/` | Отчёты `iter_<ID>_report.md`, `plots`, RFC (`iter_5a_adv_rfc_5b.md`), материалы 5B/5C. |
| `docs/runbooks/` | Toolchain, DSP/NAM и JUCE UI инварианты. |
| `CMakeLists.txt`, `cmake/` | Граф целей Linux/Windows, SSE2-флаги, MinGW toolchain, вшивка ассетов. |
| `src/dsp/parameter_registry.h` | Единый реестр `48` параметров, типы, диапазоны, defaults, `ParameterSnapshot`. |
| `src/dsp/tenebrae_engine.*` | Два полюса в одном HIIR-домене, `RegisterBrain`, stack routing, Transient Ducking, Shared Glue, hard-bypass, hibernation, `Mono Sum`/`Dual Mono`, `SYS_MIX`, SafetyLimiter. |
| `src/dsp/hiir_domain.h`, `zdf_svf.h` | HIIR 2x/4x домен (`dry/CLANK/BOIL` + down-sampler); TPT/ZDF SVF, RBJ bell/shelf, `BiquadPoleZero`. |
| `src/dsp/di_sculpt_stage.h` | Stage 0: DC20, Input Trim, Gate, De-Humbucker morph, Guard LPF, Mud Cut, Pick Attack. |
| `src/dsp/clank_stage.h` | Base-rate Pre-HPF/Mid-Clank, OS ADAA1 clipper, dynamic bias (hold 8), Anti-Fizz. |
| `src/dsp/boil_stage.h` | Base-rate Pre-HPF/LR4 `CORE`; OS `BOIL` ADAA1 pinch, `SUB` Pre-LPF+adaptive Schmitt+PolyBLEP CD4013, `FOLD` 2 kHz conditioning + sine `k=1.2..3.4` ADAA1; base-rate starve/sputter/tone. |
| `src/dsp/register_brain.h` | 4 полосы, Tilt/SFM, onset-rate, decimated YIN, октавная коррекция, веса и lock-free телеметрия. |
| `src/dsp/amp_interface.h`, `pole_a_presets.h` | Четыре линейных профиля Amp Interface (`20 ms` xfade); заводские пресеты `A1..A3`, `B1..B4`. |
| `src/dsp/fast_math.h`, `param_smoother.h` | Padé `fastTanh`/`log(cosh)` для real-time ADAA; one-pole smoother. |
| `src/processor/parameter_layout.*` | Регистрация `48` APVTS ID из общего реестра. |
| `src/processor/plugin_processor.*` | `AudioProcessor` (`acceptsMidi=true`), APVTS, снимок раз в блок, `MidiCcRouter`, state `MIDI_CC_MAP`. |
| `src/processor/midi_cc_router.*` | RT-safe `CC(0..127) -> paramIndex(0..47)`, lock-free atomics, `Learn`, `ValueTree MIDI_CC_MAP`, канал `Omni/1..16`. |
| `src/processor/plugin_editor.*`, `preset_manager.*` | Редактор `960×720`: 2-парная реактивная логика, подсветка слов `FUZZ MODE`, шторка, feathered spotlight, About, readout, MIDI-меню, `Init` + 14 factory + `User` пресеты, double-click reset. |
| `src/ui/tenebrae_look_and_feel.*` | Палитра, контраст, вшитые `EBGaramond12`/`UISans` Regular/Bold. |
| `src/ui/layout_loader.*`, `sprite_mip_cache.*` | Парсер `layout.json` (включая `fuzz_mode_word_rects`/`dot_centers`), синхронный кэш/мипы, full-plate маски (`boil_v2` + bloom), 7 codex + About-баннер. |
| `src/ui/rotary_knob.*`, `toggle_switch_3way.*`, `footswitch_button.*`, `glow_led.*` | v2-крутилки/`FUZZ`, 3-поз. `REGISTER`, футсвичи, LED, MIDI-контекст и индикаторы. |
| `src/ui/top_system_bar.*` | Top Bar 960 px: кликабельный бренд (About), Undo/Redo, A/B, пресеты `*`/`v` с `PopupMenu` (`Init` / `14 factory` / `User` submenu), Save, `ADVANCED` (toggle шторки), MIX/OUT, метры, меню. |
| `src/ui/advanced_layout.*` | Парсер `BinaryData::advanced_layout_json` в типизированные структуры 5B. |
| `src/ui/advanced_drawer.*`, `adv_controls.*` | 5 вкладок, 36 контролов, `170 ms` ease-out скольжение только `setTopLeftPosition` (без `resized()`), buffered-to-image на время хода, Codex Canvas, 3 info-ячейки; `STACK ORDER` в 3 строки (`22 px`, gap `4`), `Momentary/Latch`. |
| `src/ui/spotlight_overlay.*`, `about_overlay.*` | Мягкая quarter-res (`240×64`) альфа-маска `3×` box blur, вертикально-овальные виньетки по активным ручкам и подписям, без `label_band_cutout`; тонкие кольца `1.5 px` `#D8B878` alpha `0.85`; About `640×404` `v0.5.5`. |
| `src/cli/tenebrae_cli.cpp`, `tenebrae_ui_snapshot.cpp`, `nam_reamp_cli.cpp`, `wav_io.*` | Registry/пробы/CPU-аудит; offscreen PNG+JSON и self-test 5B; Linux NAM re-amp; RIFF/WAVE I/O. |
| `src/scripts/` | Bootstrap, EDA, synth, NAM bench, Python-прототипы, калибровки, валидаторы, deploy. |
| `src/scripts/proto_clank_2a.py`, `proto_boil_register_3a.py` | Python-эталоны Полюса A и Полюса B (`BOIL/SUB/FOLD`, `CORE`, `RegisterBrain`, `B1..B4`). |
| `src/scripts/validate_iter_2a/2b/3a/3b/3c.py` | Матрицы 2A–3C: Python-эталоны, C++, NAM, audition, PNG. |
| `src/scripts/calibrate_assets.py`, `iter_4a_presets.py`, `validate_iter_4a.py`, `validate_iter_4b.py` | 4A/4B/5C: корпус, `boil_v2` + bloom, координаты слов `FUZZ MODE`, крутилка, спрайты, underglow, `layout.json`, 14 пресетов, CV/UI-аудит. |
| `src/scripts/calibrate_media_5a.py`, `validate_iter_5a.py` | 5A: калибровка 7 codex + About, компактный `advanced_layout.json` (`29 440 B`), мокапы 5A. |
| `src/scripts/validate_iter_5b.py` | 5B: `27` гейтов (DSP, self-test, MIDI, геометрия, реальные рендеры, 2 коллажа). |
| `src/scripts/reamp_bench.py` | NAM baseline, pre-cab/post-cab метрики, `post_ir_trim_db=-6.0`. |
| `assets/` | `4` шрифта, `15` PNG (добавлен `pedal_boil_v2_bloom.png`), `13` JPEG (5 плит + 7 codex + About), `layout.json` + `advanced_layout.json`; вшито с `presets_4b.json`. |
| `external/` | Pinned JUCE 7.0.12, HIIR v1.50, NAM v0.7.0; Git игнорирует каталог. |
| `data/test_inputs/` | Шесть синтетических WAV и мигрированные DI/IR; WAV игнорируются Git. |
| `user/` | Read-only исходники Заказчика; аудио, NAM и медиа игнорируются Git. |

## 3. Внешние контракты и точки входа

| Точка | Вход | Выход |
| :--- | :--- | :--- |
| `src/scripts/bootstrap_deps.sh` / `bootstrap_env.sh` | Pins JUCE/HIIR/NAM/Eigen/AudioDSPTools; `.venv` | Проверенные `external/` и Python-окружение. |
| `src/scripts/validate_iter_1b/2a/2b/3a/3b/3c.py` | Собранные CLI + Python-эталоны | `validation_iter_*.json`, PNG, audition WAV. |
| `src/scripts/calibrate_assets.py` | `user/pedal/*` (включая `pedal_frame_boil_v2.png`) | `pedal_*`, `pedal_boil_v2.jpg`, `pedal_boil_v2_bloom.png`, `knob_tenebrae.png`, `sw_pos_*.png`, `layout.json` с `fuzz_mode_word_rects`/`fuzz_mode_dot_centers`. |
| `src/scripts/validate_iter_4a.py`, `validate_iter_4b.py` | `assets/*`, CLI, snapshot | `validation_iter_4a/4b.json`, UI/мокап PNG, `presets_4b.json`. |
| `src/scripts/calibrate_media_5a.py` | `user/media/codex/*`, `05_about_banner.jpeg` | 7 `assets/codex_*.jpg`, `about_banner.jpg`, компактный `advanced_layout.json`, `calibration_iter_5a.json`. |
| `src/scripts/validate_iter_5a.py` | `assets/*`, `PARAMETER_REGISTRY.md` | `validation_iter_5a.json`, 2 мокапа 5A. |
| `src/scripts/validate_iter_5c.py` | CLI, `tenebrae_ui_snapshot`, `assets/*`, исходники | `validation_iter_5c.json` (`29` гейтов), `ui_5c_2pair_and_fuzz_words.png`, `ui_5c_spotlight_and_tab5.png`. |
| `src/scripts/reamp_bench.py` | 4 DI × 3 Amp-only NAM + Mesa 4x12 IR | Pre-cab/post-cab JSON и рендеры. |
| `tenebrae_cli --dump-params` | Реестр C++ | JSON `48` параметров. |
| `tenebrae_cli` + `--in`/`--out`/`--preset`/`--param` | WAV и значения | Обработанный float32 WAV + JSON. |
| `tenebrae_cli --null-test` / `--silence-test` / `--hiir-phase-test` | WAV / — | `max_abs_diff`, `worst_peak_db`, ripple. |
| `tenebrae_cli --zdf-parity-test` / `--tight-sweep-test` | — | АЧХ и углы `-3 dB` `TIGHT`. |
| `tenebrae_cli --dead-control-pole-a` / `--dead-control-all` | — | `24` / `48/48` параметров и `max_abs_diff`. |
| `tenebrae_cli --boil-sub-fold-test` / `--register-classify` / `--stack-order-test` | WAV | SUB/FOLD, `w_*`/`f0`, RMS топологий. |
| `tenebrae_cli --pick-blanking-test` / `--duck-glue-test` / `--aliasing-test` | — / WAV | Веса blanking, duck/glue, ASR/HF-control. |
| `tenebrae_cli --multi-sr-test` / `--hibernation-test` | `--preset` / — | SR × block/RTF, sleep/wake transitions. |
| `tenebrae_ui_snapshot` | `--state`, `--reactive`, `--fuzz`, `--register`, `--scale`, `--readout`, `--outline-*`, `--ab`, `--drawer-tab 0..4`, `--drawer-fuzz-mode 0..2`, `--boil-on 0|1`, `--clank-on 0|1`, `--about`, `--brain-mock`, `--midi-mock`, `--midi-self-test`, `--self-test` | PNG + JSON; self-test 36 контролов, MIDI, User пресет, буфер скольжения, таймеры. |
| `tenebrae_ui_snapshot --midi-self-test` | Виртуальные CC | JSON learn/snapshot/APVTS/state/channel/48 params. |
| `nam_reamp_cli` | `.nam`, WAV, флаги калибровки | Mono float32 WAV + телеметрия JSON. |
| `Tenebrae_VST3` / `Tenebrae_Standalone` | — | Windows x64 MinGW `v0.5.5` артефакты. |

- `tenebrae_cli` и `tenebrae_dsp` не зависят от JUCE/APVTS/NAM; `nam_reamp_cli` линкует NAM только на Linux.
- Все CLI печатают строгий JSON в stdout; ошибки идут в stderr и ненулевой код.

## 4. Ключевые сущности и схемы данных

| Сущность | Схема |
| :--- | :--- |
| `ParamSpec` / `ParameterSnapshot` | `id`, `type`, `minValue`, `maxValue`, `defaultValue`, `logarithmic`, `choiceLabels`; плоский POD `std::array<float,48>`. |
| APVTS contract | `10 CORE_*` + `3 SYS_*` + `35 ADV_*`; ровно `48`, без дублей. |
| `EngineDiagnostics` | `bypassLatched`, `sleeping`, `sleepTransitions`, `wakeTransitions`, `nonFiniteCount`. |
| Pole A/B state | Stage 0 (DC20, De-Humbucker, Gate, Mud/Pick), CLANK (Pre-HPF, ADAA1, bias, Fizz), BOIL/SUB/FOLD (`CORE` LR4, pinch/Schmitt/PolyBLEP/folder), `RegisterControls`, Amp Interface. |
| `RegisterTelemetry` | `alignas(64)` атомики `wSub/wRiff/wChord/wLead/f0Hz/aperiodicity/onsetRate/rSub/rLow/rMid/rHigh/sfm`. |
| `assets/layout.json` | `canvas 960×720`: Top Bar, body, 5 full-plate states (`boil_v2`), 6 knobs, REGISTER, FUZZ MODE + `fuzz_mode_word_rects[3]` / `fuzz_mode_dot_centers[3]`, footswitches, LEDs, drawer contract. |
| `assets/advanced_layout.json` | Компактный JSON `29 641 B` (`v0.5.5`): `drawer`, `spotlight` (feather `240×64`, 3 box passes r=5, кольцо `1.5 px` alpha `0.85`, без `label_band_cutout`), `typography`, `tabs[5]` (36 controls + 3 info, `STACK ORDER` 74 px stack, `Momentary/Latch`), `about`, `contrast_pairs`, `param_display_names`. |
| UI state + A/B | `PropertiesFile` (`uiScale`, tooltips, reactive, mixLocked) + два полных `ValueTree`-снимка; Mix Lock сохраняет `SYS_MIX`. |
| `MIDI_CC_MAP` | Non-APVTS `ValueTree` (`<MIDI_CC_MAP><CC number="20" param="CORE_TIGHT"/></MIDI_CC_MAP>`) в state плагина; глобальна для инстанса. |
| `MidiCcRouter` atomics | `array<atomic<int>,128> ccToParam`, `atomic<int> learnTarget/lastLearnedCc`, `array<atomic<float>,48> pendingCcNorm`, `array<atomic<bool>,48> pendingCcDirty`, `revision`. |
| 5C validation JSON | `gates[]` (`29`), `metrics{dsp, source, assets, geometry, renders_gate}`, `pass`; 2 коллажа `ui_5c_*`. |
| Snapshot JSON | `width`, `height`, `scale`, `pixel_*`, `status_utf8`, `fonts`, `readout`, `drawer_tab/open/controls/animation_active`, `brain_monitor_active`, `about_visible`, `midi_mapped`. |
| Metric domains | `pre_cab.wet_di`, `pre_cab.amp_di`, `post_cab`; NAM baseline `selector`, `ir`, `di_files[]`, `cases[]`. |
| WAV contract | RIFF/WAVE; вход PCM16/24/32 или float32; выход float32. |

- Калибровка NAM: `G_in,dB = G_user + (L_DI − L_in,model)`; calibrated output `L_out − L_out,user`; normalized `−18 − loudness`.
- Hard-bypass: `CORE_CLANK_ON=false && CORE_BOIL_ON=false` → `8 ms` complementary xfade → побитовый `out=in`; `SafetyLimiter` колено `0.80`, потолок `−0.1 dBFS`.
- `SYS_MIX` смешивает dry/wet внутри единого HIIR-домена до downsampling с `k`-кратной 2-tap ADAA-компенсацией.

## 5. Конфигурация и внешние интеграции

| Компонент | Фактическое состояние |
| :--- | :--- |
| Host toolchain | cmake `3.22.1`, ninja `1.10.1`, g++ `11.4.0`, MinGW-w64 posix GCC `10`, binutils `2.38`. |
| Python | `.venv`, Python `3.10.12`; numpy, scipy, matplotlib, soundfile, Pillow, fontTools. |
| JUCE / HIIR / NAM | JUCE `7.0.12` (`4f43011b`); HIIR v1.50 (`51ec3c01`), SSE2; NAM v0.7.0 (`a17870c3`), Linux-only. |
| Eigen / AudioDSPTools | `bc3b3987` / `0827c6c2`. |
| Linux build | `build_linux/`, Ninja, цели `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli`, `Tenebrae_VST3`; строго SSE2. |
| Windows build | `build_win/`, MinGW, SSE2, static link, strip, `VST3_AUTO_MANIFEST FALSE`, `NEEDS_MIDI_INPUT TRUE`; **`v0.5.5`**, `0` MinGW DLL, `3` экспорта; `JUCE_MODAL_LOOPS_PERMITTED=1` только у `tenebrae_ui_snapshot`. |
| NAM profiles / Cab IR | `527` `.nam` (активных `169`, `input_level_dbu` у `147`); `10` mono WAV, Mesa Oversized 4x12 V30. |
| Customer DI | `8` WAV в `user/gtr audio/`; 48 kHz / 24 bit / stereo. |
| TIGHT / De-Humbucker | `fc=50+500·(TIGHT/100)^1.42` (`-2 dB @250 Hz` при `TIGHT>65`); Source `2100/1.05`, P90 `3900/1.80`, Single `4800/2.40`, Bass VI `3300/1.40`. |
| CLANK / Fast math | `g=1+9c`, `gp=g(1+a)`, `gn=max(1e-4,g(1-a))`, bias `0.25a(1-r)level`; Padé `fastTanh`, `log cosh` `4096` точек. |
| Amp Interface | Modern `HPF130 + shelf -1.5@110 + bell +1.8@2.2k`; Dark `HPF60 + shelf +2@90 + bell +2.2@3.2k + LPF8.2k`; Crunch `HPF85 + bell +3@1.2k + LPF6.2k +4 dB`; Flat unity. |
| Pole B C++ | `BOIL` ADAA1 pinch `g_pre 4..55`; `SUB` LPF `370 Hz` + adaptive Schmitt + PolyBLEP CD4013 + 4-pole HPF; `FOLD` pre-LPF `2 kHz`, `k=1.2+2.2w`, tone ceiling `4.6 kHz`. |
| RegisterBrain | 4 полосы `20–65/65–180/180–650/650–4000 Hz`, Tilt `350 Hz`, YIN hop `8 ms`/каждые `32 ms`; октавная коррекция `f0 60..160`, `r_sub<0.12`. |
| Presets A/B | `A1` `65/55/+6/BI100/45/45/5.8k/35/45/50`; `A2` `85/30/+14/Single50/65/45/5.7k/30/50/45`; `A3` `75/80/+18/P90/50/45/6.0k/60/70/70`; `B1` `85/80/25`, `B1b` Parallel `85/75/45`, `B2` SUB `85/85/35`, `B3` FOLD `60/40/45`, `B4` CHORD `65/55/55`. |
| Stack / Ducking / Glue | Тримы `-0.5/+2.2/+0.9 dB`; ducking `-4..-6 dB` на `12–18 ms`; shared glue ADAA1 `+2.5 dB`. |
| UI assets 4A/4B/5A/5C | Body/plates `1054×972` (включая `pedal_boil_v2.jpg` q86 `268 289 B`); 4 bloom `527×486` (включая `pedal_boil_v2_bloom.png` `93 304 B`); underglow `240×180 L`; bg `1440×1080`; v2 knob `512×512`; 7 codex `384×384` q84 (`273 790 B`); About `930×255` q86 (`83 657 B`); **бюджет `4.8881 MiB`** (`<=5.0`, `5 125 504 B`). |
| Hardware fit 4A/4B | Body `644.951×595`, воздух `38.5 px`; крутилки `Ø72.110` + readout padding `8 px`; `REGISTER` 3 спрайта `256×256`, nut alignment `0.0 px`; `FUZZ` `-34.06/+0.26/+34.18°`; drawer `y=304`. |
| Presets 4B | `Init` (registry defaults, immutable, first) + `14` полных 48-параметрических снимков вшиты; пользовательские — `PropertiesFile`. |
| Advanced 5B/5C | `top_y=304` (air `10.352 px`); вкладки `5×170×36`; сетка `4×2` `157.5×162` (`y=358..692`, air `17/28 px`); Codex `[692,358,252,334]` (`236×236` inset `8`, caption `[700,606,236,80]`); About `640×404` + баннер `620×170`; скольжение `170 ms` (`setTopLeftPosition`, `setBufferedToImage` во время хода, `resized()` в timer нет); `STACK ORDER` 3 строки `22 px` (`gap 4`, padding `>=10 px`), `BOIL LATCH` `Momentary/Latch` (`padding >=6 px`); `36/36` registry parity. |
| MIDI CC 5B | `SYS_MIDI_CHANNEL` `0=Omni, 1..16`; right-click у всех `48` контролов (`Learn MIDI CC…`, `Clear CC#XX`, `Reset to Preset Value`); `MIDI_CC_MAP` вне APVTS; `0` аллокаций/мьютексов в `processBlock`; APVTS-нотификация только в `handleAsyncUpdate()`. |
| 5C validation | `29/29` гейтов; DSP: Null `0.0`, Silence `-1000 dBFS`, HIIR `0.056242 dB`, Dead-Control `48/48`, Multi-SR `25/25`, RTF `0.028209` mono / `0.054029` dual, hibernation `99.87x`; self-test `36/36`, MIDI `6/6`, User пресет round-trip, буфер скольжения, таймеры спят; Spotlight 5/5 разных паттернов (`min 1.512`), band error `1.42`; слова `FUZZ MODE` active/inactive diff `>=48.6`; `boil_v2` residual `0.0891 px`; коллажи `1976×1961` и `1976×802`. |

- `.gitignore` исключает `external/`, `build_*`, `dist`, `.venv/`, `.temp/`, `data/iter_*/` и WAV/NAM/AIFF/FLAC внутри `user/`.
- `user/` read-only: ни один скрипт не изменяет его содержимое; NAM-профили с `input_level_dbu >= 12` предпочтительны, fallback фиксируется явно.

## 6. Инварианты и жёсткие ограничения

- Vision-анализ изображений запрещён; инспекция только численная (`PIL`/`numpy` JSON `PASS/FAIL`).
- `tenebrae_dsp` не включает JUCE/APVTS/NAM/I/O; `processBlock` заполняет `ParameterSnapshot` один раз на блок, без аллокаций, мьютексов и `juce::String`.
- Hard-bypass: после `8 ms` `out[n]=in[n]` побитово, `max_abs_diff == 0.0`, стерео-изоляция сохраняется.
- Тракт: `DI Sculpt -> RegisterBrain -> CLANK/BOIL/CORE -> Stack Routing -> PUSH -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter`; состояния `double`, аудио `float`.
- Единый HIIR-домен `2x`/`4x`: production `SYS_MIX 50/50` ripple `<0.5 dB` в `100 Hz–14 kHz` на A1/B1/B1b.
- `Silence Sweep < −120 dBFS`; `Multi-SR × Block`: `44.1/48/88.2/96/192 kHz × 16/64/512/2048/4096`, `0` NaN/Inf.
- CPU SSE2: `RTF @ 96 kHz, 4x, Mono Sum < 0.032` (факт `0.028257`); `Dual Mono < 0.07` (факт `0.053842`); hibernation `>100x` (`105.61x`).
- Все не-ASCII строки C++ проходят через `juce::String::fromUTF8`; `utf8_source_audit == 0`.
- `Dead-Control 48/48`: `46` аудио-параметров `max_abs_diff > 1e-4` + `SYS_MIDI_CHANNEL` + `ADV_BOIL_LATCH`.
- `A1` C++ vs Python: корреляция `>0.95`, полосы `63 Hz–8 kHz` в пределах `1 dB`; ZDF АЧХ `<0.05 dB`; 2B NAM `60` кейсов, Sub-Mud 5150 `<16.5%`, `Presence/Clank <= 0.20`; 3C `SUB <0.5% <35 Hz`, FOLD ASR `<= -55 dB`, Ultra-HF `<0.08%`, spread `<3 dB`, NAM `104` кейса, B3 `Presence/Clank <= 0.22`.
- 4B UI: v2-текстура (`sector_uniformity 15.667`), outline `+10%/1.5 px`, `REGISTER` (`nut_alignment 0.0`), Gaussian underglow (`max_step 0.0196`), readout, слоты `*`/`v`, `Init`, preset reset, Undo/Redo poll; `36/36`.
- 5B/5C UI: `36/36` контролов Advanced проходят set + `1` шаг Undo + redo + preset reset; `drawer_timer_sleep` и `brain_timer_sleep` в покое/тишине; `MIDI_CC_MAP` round-trip; right-click меню на всех `48`; `MIDI_CC_MAP` не расширяет APVTS (`48` ID); 2-парная логика: `BOIL_ON && !CLANK_ON` → `boil` в `BOIL/SUB/FOLD`, `CLANK+BOIL` → `eclipse`, пик `boil` → `boil_v2`, пик `eclipse` → `skull`; `SpotlightOverlay` 5/5 разных паттернов, мягкая маска `240×64`, `label_band_cutout` отсутствует; слова `BOIL/SUB/FOLD` подсвечены активным glow/затемнены неактивные; `STACK ORDER` и `Momentary/Latch` без обрезки; `AdvancedDrawer::timerCallback()` без `resized()`, `setBufferedToImage(true)` во время скольжения и `false` в покое; `User` submenu (`Init`/14 factory/User) и self-test save/load; `0` JUCE splash; `assets <= 5.0 MiB`.
- Windows VST3 `v0.5.5`: `0` MinGW DLL, экспорты `ExitDll`, `GetPluginFactory`, `InitDll`, stripped; `JUCE_MODAL_LOOPS_PERMITTED=1` не попадает в `Tenebrae_VST3`; `src/dsp/` математика не менялась.
- Python только через `.venv`; `docs/SPEC.md <= 235` строк, ровно `7` разделов.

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
./build_linux/tenebrae_cli --zdf-parity-test
./build_linux/tenebrae_cli --tight-sweep-test
./build_linux/tenebrae_cli --dead-control-all
./build_linux/tenebrae_cli --boil-sub-fold-test --in data/test_inputs/synth_ultralow_E1_48k.wav --in2 data/test_inputs/synth_twotone_asr_48k.wav
./build_linux/tenebrae_cli --register-classify --in data/test_inputs/synth_chord_add9_48k.wav
./build_linux/tenebrae_cli --stack-order-test --in data/test_inputs/synth_riff_A1_48k.wav
./build_linux/tenebrae_cli --multi-sr-test
./build_linux/tenebrae_cli --hibernation-test
./build_linux/tenebrae_ui_snapshot --self-test
./build_linux/tenebrae_ui_snapshot --midi-self-test
./build_linux/tenebrae_ui_snapshot --drawer-tab 2 --drawer-fuzz-mode 2 --scale 150 --out /tmp/t5c.png
./build_linux/tenebrae_ui_snapshot --boil-on 1 --clank-on 0 --fuzz 1 --out /tmp/boil_only_sub.png
./build_linux/tenebrae_ui_snapshot --state boil --reactive 1 --out /tmp/boil_peak.png
./build_linux/tenebrae_ui_snapshot --drawer-tab 3 --brain-mock --out /tmp/t4.png
./build_linux/tenebrae_ui_snapshot --drawer-tab 4 --midi-mock --out /tmp/t5.png
./build_linux/tenebrae_ui_snapshot --about --out /tmp/about.png
.venv/bin/python src/scripts/validate_iter_1b.py
.venv/bin/python src/scripts/validate_iter_2a.py
.venv/bin/python src/scripts/validate_iter_2b.py
.venv/bin/python src/scripts/validate_iter_3a.py
.venv/bin/python src/scripts/validate_iter_3b.py
.venv/bin/python src/scripts/validate_iter_3c.py
.venv/bin/python src/scripts/calibrate_assets.py
.venv/bin/python src/scripts/validate_iter_4a.py
.venv/bin/python src/scripts/validate_iter_4b.py
.venv/bin/python src/scripts/calibrate_media_5a.py
.venv/bin/python src/scripts/validate_iter_5c.py
cmake -S . -B build_win -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/toolchain-mingw-w64-x86_64.cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build_win -j4 --target Tenebrae_VST3 Tenebrae_Standalone
x86_64-w64-mingw32-objdump -p build_win/Tenebrae_artefacts/Release/VST3/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3
bash src/scripts/deploy_vst3.sh --system
wc -l docs/SPEC.md
git status --short
```

Ожидаемые проверки:

- `tenebrae_cli --dump-params`: ровно `48` уникальных ID; DSP-пробы и `--self-test` печатают `max_abs_diff 0.0`, `worst_peak_db -1000`, ripple `0.056242 dB`.
- `validate_iter_5c.py`: **`29/29`** гейтов, assets `4.8881 MiB` (`<=5.0`), 2 коллажа `1976×1961` и `1976×802` в `docs/iterations/iter_5c/plots/`; `--self-test` 36/36, MIDI end-to-end, User пресет, буфер скольжения, таймеры спят; `--boil-on/--clank-on` дают `boil`/`v1`/`eclipse`.
- `validate_iter_2a/2b/3a/3b/3c.py`: исторические гейты 2A–3C (`13/13`, `60`, `16/16`, `18/18`, `104` NAM-кейса); 4A (`12/12` + `14/14`), 4B (`36/36`, `14/14`); бюджет 4A/4B обновлён до `<=5.0 MiB`.
- `calibrate_media_5a.py`: `9/9` калибровочных гейтов, `7` codex + About, `assets/advanced_layout.json` компактный.
- `docs/SPEC.md`: не более `235` строк и ровно семь разделов; `git status --short`: пусто после коммита.
