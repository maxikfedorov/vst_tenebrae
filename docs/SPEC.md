# TENEBRAE — текущая системная спецификация (As-Is)

**Область:** фактическое содержимое репозитория и рабочие контракты. **Ветка:** `main`.

**C++ runtime:** боевой двухполюсный C++20 движок `v0.4.0` в едином HIIR 4x домене: Полюс A (`DI Sculpt`, `CLANK`, `PUSH`, `Amp Interface`) + Полюс B (`BOIL/SUB/FOLD`, `CORE`) + `RegisterBrain` + Transient Ducking + Shared Glue + `Mono Sum` fast path. Сборка строго SSE2 (`-mfpmath=sse -msse2`, без AVX2). Python-прототипы 2A/3A остаются калибровочными эталонами. 5A: 7 codex-полотен и About-баннер откалиброваны, `assets/advanced_layout.json` и RFC 5B зафиксированы; боевые C++ `AdvancedDrawer`/`AboutOverlay`/`MidiCcRouter` — Не реализовано (5B).

## 1. Назначение и границы системы

TENEBRAE — pre-amp DI Sculptor и synth-fuzz для гитарного DI перед хайгейн-усилителем. Репозиторий содержит SDD-контур, контракты параметров, числовой аудит, детерминированные тестовые входы и боевой C++20: `tenebrae_dsp` с единым HIIR 2x/4x, APVTS ровно на `48` ID, боевой JUCE-редактор `960×720` (`85..150%`), Top System Bar, 4-стадийный аудио-реактивный корпус, `Init` + 14 заводских пресетов, Undo/Redo, A/B, Mix Lock, Linux CLI и Windows VST3/Standalone. `Advanced`-шторка, `AboutOverlay` и MIDI CC Learn в C++ — **Не реализовано (5B)**; 5A поставила медиа, геометрию и RFC. Полюс A и Полюс B проверены NAM Amp-in-the-Loop.

## 2. Карта модулей

| Путь | Ответственность |
| :--- | :--- |
| `AGENTS.md`, `docs/MANIFEST.md`, `docs/SPEC.md` | Регламент, целевой продукт/UX, текущее состояние (As-Is). |
| `docs/PARAMETER_REGISTRY.md` | Контракт `48` APVTS ID. |
| `docs/iterations/` | Подкаталоги итераций: отчёт `iter_<ID>_report.md`, `plots`, RFC (`iter_5a_adv_rfc_5b.md`). |
| `docs/runbooks/` | Toolchain, DSP/NAM и JUCE UI инварианты. |
| `CMakeLists.txt`, `cmake/` | Граф целей Linux/Windows, флаги сборки, MinGW toolchain/`Windows.h` case-shim. |
| `src/dsp/parameter_registry.h` | Единый реестр `48` параметров, типы, диапазоны, defaults, `ParameterSnapshot`. |
| `src/dsp/tenebrae_engine.*` | Два полюса в одном HIIR-домене, `RegisterBrain`, stack routing, Transient Ducking, Shared Glue, hard-bypass, hibernation, `Mono Sum`/`Dual Mono`, `SYS_MIX`, SafetyLimiter. |
| `src/dsp/hiir_domain.h`, `zdf_svf.h` | HIIR 2x/4x домен (`dry/CLANK/BOIL` + down-sampler); TPT/ZDF SVF, RBJ bell/shelf, `BiquadPoleZero`. |
| `src/dsp/di_sculpt_stage.h` | Stage 0: DC20, Input Trim, Gate, De-Humbucker morph, Guard LPF, Mud Cut, Pick Attack. |
| `src/dsp/clank_stage.h` | Base-rate Pre-HPF/Mid-Clank, OS ADAA1 clipper, dynamic bias (hold 8), Anti-Fizz. |
| `src/dsp/boil_stage.h` | Base-rate Pre-HPF/LR4 `CORE`; OS `BOIL` ADAA1 pinch, `SUB` Pre-LPF+adaptive Schmitt+PolyBLEP CD4013, `FOLD` 2 kHz conditioning + sine `k=1.2..3.4` ADAA1; base-rate starve/sputter/tone. |
| `src/dsp/register_brain.h` | 4 полосы, Tilt/SFM, onset-rate, decimated YIN, октавная коррекция, веса и lock-free телеметрия. |
| `src/dsp/amp_interface.h` | Четыре линейных профиля Amp Interface и `20 ms` кроссфейд. |
| `src/dsp/pole_a_presets.h` | Заводские пресеты `A1..A3`, `B1`, `B1b`, `B2`, `B3`, `B4`. |
| `src/dsp/fast_math.h`, `param_smoother.h` | Padé `fastTanh`/`log(cosh)` для real-time ADAA; one-pole smoother. |
| `src/processor/parameter_layout.*` | Регистрация `48` APVTS ID из общего реестра. |
| `src/processor/plugin_processor.*` | `AudioProcessor`, APVTS, снимок параметров раз в блок. |
| `src/processor/plugin_editor.*`, `preset_manager.*` | Редактор `960×720` (кроссфейд, underglow, bloom, череп, readout) + `Init` + 14 заводских и пользовательские пресеты; double-click = значение текущего пресета. |
| `src/ui/tenebrae_look_and_feel.*` | Палитра, контрастные цвета, вшитые `EBGaramond12`/`UISans` Regular/Bold. |
| `src/ui/layout_loader.*`, `sprite_mip_cache.*` | Парсер `layout.json` + синхронный кэш/мипы, full-plate маски по альфе корпуса. |
| `src/ui/rotary_knob.*`, `toggle_switch_3way.*`, `footswitch_button.*`, `glow_led.*` | v2-крутилки/`FUZZ`, 3-поз. `REGISTER`, футсвичи, LED. |
| `src/ui/top_system_bar.*` | Top Bar 960 px: бренд, Undo/Redo, A/B flip, слоты пресета `*`/`v`, Save, MIX/OUT, метры, меню. |
| `src/cli/tenebrae_cli.cpp`, `tenebrae_ui_snapshot.cpp`, `nam_reamp_cli.cpp`, `wav_io.*` | Registry/пробы/CPU-аудит; offscreen PNG+JSON; Linux NAM re-amp; RIFF/WAVE I/O. |
| `src/scripts/` | Bootstrap, EDA, synth, NAM bench, Python-прототипы, валидация, deploy. |
| `src/scripts/proto_clank_2a.py`, `proto_boil_register_3a.py` | Python-эталоны Полюса A и Полюса B (`BOIL/SUB/FOLD`, `CORE`, `RegisterBrain`, `B1..B4`). |
| `src/scripts/validate_iter_2a/2b/3a/3b/3c.py` | Матрицы 2A–3C: Python-эталоны, C++, NAM, audition, PNG. |
| `src/scripts/calibrate_assets.py`, `iter_4a_presets.py` | 4A/4B: корпус, стадии, v2-крутилка, `sw_pos_*`, underglow, `layout.json`, 14 пресетов. |
| `src/scripts/validate_iter_4a.py`, `validate_iter_4b.py` | 4A CV/мокапы и 4B SSE2/UI/пресеты; JSON + 5 PNG. |
| `src/scripts/calibrate_media_5a.py`, `validate_iter_5a.py` | 5A: калибровка 7 codex + About, генерация `advanced_layout.json`, 8 гейтов и 2 мокапа. |
| `src/ui/advanced_drawer.*`, `about_overlay.*`, `spotlight_overlay.*`, `src/processor/midi_cc_router.*` | Не реализовано (5B); контракт — `iter_5a_adv_rfc_5b.md`. |
| `src/scripts/reamp_bench.py` | NAM baseline, pre-cab/post-cab метрики, `post_ir_trim_db=-6.0`. |
| `assets/` | `4` шрифта, `14` PNG, `12` JPEG (4 плиты + 7 codex + About), `layout.json` + `advanced_layout.json`; вшито с `presets_4b.json`. |
| `external/` | Pinned JUCE 7.0.12, HIIR v1.50, NAM v0.7.0; Git игнорирует каталог. |
| `data/test_inputs/` | Шесть синтетических WAV и мигрированные DI/IR; WAV игнорируются Git. |
| `user/` | Read-only исходники Заказчика; аудио и NAM игнорируются Git. |

## 3. Внешние контракты и точки входа

| Точка | Вход | Выход |
| :--- | :--- | :--- |
| `src/scripts/bootstrap_deps.sh` | Pins JUCE/HIIR/NAM/Eigen/AudioDSPTools | Проверенные `external/` checkout. |
| `src/scripts/validate_iter_1b.py` | Собранные CLI | `validation_iter_1b.json`. |
| `src/scripts/validate_iter_2a.py` | Python-прототип + NAM CLI | `validation_iter_2a.json`, 3 PNG, audition WAV. |
| `src/scripts/validate_iter_2b.py` | `tenebrae_cli` + `nam_reamp_cli` | `validation_iter_2b.json`, 3 PNG, 18 audition WAV. |
| `src/scripts/validate_iter_3a.py` | `proto_boil_register_3a.py` + `nam_reamp_cli` | `validation_iter_3a.json`, 3 PNG, audition WAV Полюса B. |
| `src/scripts/validate_iter_3b.py` | `tenebrae_cli` + `nam_reamp_cli` | `validation_iter_3b.json`, 3 PNG, 34 audition WAV. |
| `src/scripts/calibrate_assets.py` | `user/pedal/*` | `pedal_body.png`, 3 `pedal_*.jpg`, `knob_tenebrae.png`, `sw_pos_*.png`, `pedal_underglow.png`, `layout.json`. |
| `src/scripts/validate_iter_4a.py` | `assets/*`, `tenebrae_cli` | `validation_iter_4a.json`, 3 PNG-мокапа, `presets_4b.json`. |
| `src/scripts/validate_iter_4b.py` | `tenebrae_cli`, `tenebrae_ui_snapshot`, `assets/*` | `validation_iter_4b.json`, `ui_4b_states_and_topbar.png`, `ui_4b_controls_and_scales.png`. |
| `src/scripts/calibrate_media_5a.py` | `user/media/codex/*`, `05_about_banner.jpeg` | `assets/codex_*.jpg` (7), `assets/about_banner.jpg`, `assets/advanced_layout.json`, `calibration_iter_5a.json`. |
| `src/scripts/validate_iter_5a.py` | `assets/*`, `PARAMETER_REGISTRY.md` | `validation_iter_5a.json`, `mockup_5a_tabs_1_to_3.png`, `mockup_5a_tabs_4_5_and_about.png`. |
| `src/scripts/reamp_bench.py` | 4 DI × 3 Amp-only NAM + Mesa 4x12 IR | Pre-cab/post-cab JSON и рендеры. |
| `tenebrae_cli --dump-params` | Реестр C++ | JSON `48` параметров. |
| `tenebrae_cli` + `--in`/`--out`/`--preset`/`--param` | WAV и значения | Обработанный float32 WAV + JSON. |
| `tenebrae_cli --null-test` | WAV | `max_abs_diff`, `pass`, `non_finite`. |
| `tenebrae_cli --silence-test` | — | `worst_peak_db`, `pass`. |
| `tenebrae_cli --hiir-phase-test` | — | Production `SYS_MIX 50/50` ripple для A1/B1/B1b. |
| `tenebrae_cli --zdf-parity-test` | — | АЧХ `dc20`, De-Humbucker, Pre-HPF, bell, Amp profiles. |
| `tenebrae_cli --tight-sweep-test` | — | Измеренные `-3 dB` углы `TIGHT 0..100%`. |
| `tenebrae_cli --dead-control-pole-a` | — | `24` параметра и `max_abs_diff`. |
| `tenebrae_cli --dead-control-all` | — | `46` аудио-параметров + MIDI + latch = `48/48`. |
| `tenebrae_cli --boil-sub-fold-test` | ultra-low WAV + two-tone WAV | silence, `SUB <35 Hz`, FOLD ASR/Ultra-HF. |
| `tenebrae_cli --register-classify` | WAV | `w_sub/riff/chord/lead`, `f0`, aperiodicity, onset-rate. |
| `tenebrae_cli --stack-order-test` | WAV | RMS трёх топологий, `max_abs_diff`, spread. |
| `tenebrae_cli --pick-blanking-test` | — | Веса до/после щелчка медиатора. |
| `tenebrae_cli --duck-glue-test` | — | Ранний/поздний RMS, `early_dip_db`, `glue_max_abs_diff`. |
| `tenebrae_cli --aliasing-test` | WAV + `--out-dir` | Пять ASR-вариантов и HF-control WAV. |
| `tenebrae_cli --multi-sr-test` | `--preset` | Матрица SR × block и `rtf_96k_4x_block512`. |
| `tenebrae_cli --hibernation-test` | — | `sleep_transitions`, `wake_transitions`. |
| `tenebrae_ui_snapshot` | `--state`, `--reactive`, `--fuzz`, `--register`, `--scale`, `--readout`, `--outline-*`, `--ab`, `--fuzz-hover`, `--pressed`, `--self-test` | PNG + JSON; self-test Undo/Redo, A/B, Mix Lock, skull wake, Init/preset reset. |
| `nam_reamp_cli` | `.nam`, WAV, флаги калибровки | Mono float32 WAV + телеметрия JSON. |
| `Tenebrae_VST3` / `Tenebrae_Standalone` | — | Windows x64 артефакты MinGW. |

- `tenebrae_cli` и `tenebrae_dsp` не зависят от JUCE/APVTS/NAM.
- `nam_reamp_cli` линкует NAM только на Linux; plugin-цели NAM не видят.
- Все CLI печатают строгий JSON в stdout; ошибки идут в stderr и ненулевой код.

## 4. Ключевые сущности и схемы данных

| Сущность | Схема |
| :--- | :--- |
| `ParamSpec` | `id`, `type`, `minValue`, `maxValue`, `defaultValue`, `logarithmic`, `choiceLabels`. |
| `ParameterSnapshot` | Плоский POD: `std::array<float,48>`; индексируется enum `Param`. |
| APVTS contract | `10 CORE_*` + `3 SYS_*` + `35 ADV_*`; ровно `48`, без дублей. |
| `EngineDiagnostics` | `bypassLatched`, `sleeping`, `sleepTransitions`, `wakeTransitions`, `nonFiniteCount`. |
| Pole A preset | `A1`/`A2`/`A3` задают `CORE_*`, `ADV_DEHUM_*`, `ADV_MUD/PICK/FIZZ/ASYM/KNEE/SAG`, `ADV_AMP_PROFILE`. |
| Stage 0 state | На канал: DC20, De-Humbucker biquad, Guard, Mud/Pick bells, gate detector и огибающие. |
| CLANK state | Base-rate Pre-HPF/dip/bell, OS ADAA1 `xPrev`/`biasPrev`, bias hold, Anti-Fizz. |
| Amp Interface state | Два банка ZDF-секций на канал и `20 ms` линейный кроссфейд. |
| Validation JSON | `schema`, `gates[]`, `pass`, `gate_count`, `gates_passed`. |
| 2B validation JSON | `gates[]`, `cases[]`, `a1_parity`, `alias`, `cpu`, `twotone_probe`, `audition`, `plots`. |
| Boil state | На канал: base `preHpf`/LR4/CORE; OS ADAA pinch, Schmidt phase, Pre-LPF detector, fold conditioning; base rail/env/sputter/tone/DC. |
| `RegisterControls` | `guard`, `clipScale`, `starveScale`, `coreBoost`, `leadBellCut`, `riffDrive`, `railBoost`, `leadTrim`, `f0Hz`. |
| 3A validation JSON | `gates[]`, `register`, `musical_effect`, `cases[]`, `audition`, `plots`; `phase: "A"`. |
| 3C validation JSON | `gates[]`, `comparison_3b_vs_3c`, `cpu`, `cases[]`, `audition`, `plots`. |
| 4A calibration JSON | `gates`, `body`, `art` (full plates), `knob`, `hardware`, `layout_summary`, `assets`. |
| `assets/layout.json` | `canvas 960×720`: Top Bar, body, full-plate states, 6 knobs, REGISTER, FUZZ MODE, footswitches, LEDs, Advanced/drawer contract. |
| `assets/advanced_layout.json` | `drawer [0,304,960,416]`, 5 tabs, 36 controls + 3 info cells, codex `[694,350,248,248]` + caption, spotlight, About `[160,145,640,430]`, typography, contrast pairs. |
| 5A validation JSON | `gates[]` (8), `metrics{codex, banner, budget, registry_36, geometry, contract, mockups, phase_a}`, `pass`. |
| UI state + A/B | `PropertiesFile` (`uiScale`, tooltips, reactive, mixLocked) + два полных `ValueTree`-снимка; Mix Lock сохраняет `SYS_MIX`. |
| 4B validation JSON | `gates[]`, `dsp`, `presets`, `ui`, `collages`, `pass`. |
| Metric domains | `pre_cab.wet_di`, `pre_cab.amp_di`, `post_cab`. |
| NAM baseline JSON | `selector`, `ir`, `di_files[]`, `cases[]`, `all_complete`. |
| Snapshot JSON | `width`, `height`, `resizable`, `pixel_mean`, `pixel_std`, `title`, `status_utf8`, `fonts`. |
| WAV contract | RIFF/WAVE; вход PCM16/24/32 или float32; выход float32. |

- Калибровка NAM: `G_in,dB = G_user + (L_DI − L_in,model)`; calibrated output `L_out − L_out,user`; normalized `−18 − loudness`.
- `CORE_CLANK_ON=false && CORE_BOIL_ON=false` включает `8 ms` complementary crossfade и затем побитовый bypass.
- `SYS_MIX` смешивает dry и wet внутри единого HIIR-домена до downsampling; dry проходит `k`-кратную 2-tap ADAA-компенсацию по числу последовательных ADAA1.
- `SafetyLimiter`: колено `0.80`, потолок `−0.1 dBFS`, memoryless; в bypass не работает.

## 5. Конфигурация и внешние интеграции

| Компонент | Фактическое состояние |
| :--- | :--- |
| Host toolchain | cmake `3.22.1`, ninja `1.10.1`, g++ `11.4.0`, MinGW-w64 posix GCC `10`, binutils `2.38`. |
| Python | `.venv`, Python `3.10.12`; numpy, scipy, matplotlib, soundfile, Pillow, fontTools. |
| JUCE | tag `7.0.12`, commit `4f43011b96eb0636104cb3e433894cda98243626`, `external/JUCE`. |
| HIIR | v1.50 mirror, commit `51ec3c01a1762a42f37539f60d95f5ef515b0f4d`; только SSE2, `alignas(16)`. |
| NAM | v0.7.0, commit `a17870c3b0dfc0a3a49dc053d6f34d6bd2e7a018`, MIT; Linux-only. |
| Eigen / AudioDSPTools | `bc3b39870ecb690a623a3f49149a358b95c5781d` / `0827c6c2fc0deced568536142ea86f189e0b98a1`. |
| Linux build | `build_linux/`, Ninja, цели `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli`, `Tenebrae_VST3`; строго SSE2. |
| Windows build | `build_win/`, toolchain MinGW, SSE2, static link, strip, `VST3_AUTO_MANIFEST FALSE`; `v0.4.0`. |
| NAM profiles | `527` `.nam`; активных `169`; `input_level_dbu` у `147` из `527`. |
| Cab IR | `10` mono WAV; Mesa Oversized 4x12 V30; ресемплинг и unit-energy нормализация в bench. |
| Customer DI | `8` WAV в `user/gtr audio/`; 48 kHz / 24 bit / stereo. |
| TIGHT curve | `fc = 50 + 500·(TIGHT/100)^1.42` (`50..550 Hz`), плюс `-2 dB @250 Hz` только при `TIGHT > 65`. |
| De-Humbucker | Source `2100 Hz Q1.05`, `fz 20 kHz Q0.707`; P90 `3900/1.80`, Single `4800/2.40`, Bass VI `3300/1.40`. |
| CLANK | `g=1+9c`, `gp=g(1+a)`, `gn=max(1e-4,g(1-a))`; bias `0.25a(1-r)level`; `driveComp=(1+9c)^-1`. |
| Fast math | Padé `[7/6]` `fastTanh` (|err| `< 1e-4` до `5`), табличный `log cosh` `4096` точек + Taylor до `0.25`. |
| A1 preset | `TIGHT 65`, `CLANK 55`, `PUSH +6`, `Bass VI 100%`, `MUD 45`, `PICK 45`, `FIZZ 5.8k`, `35/45/50`. |
| A2 preset | `TIGHT 85`, `CLANK 30`, `PUSH +14`, `Single 50%`, `MUD 65`, `PICK 45`, `FIZZ 5.7k`, `30/50/45`. |
| A3 preset | `TIGHT 75`, `CLANK 80`, `PUSH +18`, `P90 100%`, `MUD 50`, `PICK 45`, `FIZZ 6.0k`, `60/70/70`. |
| Amp Interface | Modern `HPF130 + shelf -1.5@110 + bell +1.8@2.2k`; Dark `HPF60 + shelf +2@90 + bell +2.2@3.2k + LPF8.2k`; Crunch `HPF85 + bell +3@1.2k + LPF6.2k +4 dB`; Flat unity. |
| Pole B C++ | `BOIL` ADAA1 pinch g_pre `4..55` + base starve/sputter; `SUB` detector LPF `370 Hz`, adaptive Schmitt, PolyBLEP CD4013, 4-pole `ADV_SUB_HPF`; `FOLD` pre-LPF `2 kHz`, `k=1.2+2.2w`, tone ceiling `4.6 kHz`. |
| RegisterBrain | 4 полосы `20–65/65–180/180–650/650–4000 Hz`, Tilt `350 Hz`, decimated YIN, hop `8 ms`, YIN каждые `32 ms`; октавная коррекция при `f0 60..160` и `r_sub < 0.12`. |
| B presets | `B1` pure BOIL `85/80/25`; `B1b` Parallel `85/75/45`; `B2` SUB `85/85/35`; `B3` FOLD `60/40/45`; `B4` CHORD `65/55/55`; все на `4x`. |
| Stack trim | `Clank->Boil -0.5 dB`, `Boil->Clank +2.2 dB`, `Parallel +0.9 dB`; pure BOIL `0 dB`. |
| Transient Ducking | `BOIL` проседает на `-4..-6 dB` на `12–18 ms` по разнице fast/slow огибающих DI. |
| Shared Glue | Общий ADAA1 soft-sat `+2.5 dB` с level compensation после суммирования полюсов. |
| UI assets 4A/4B/5A | Body `1054×972`; 3 plates `1054×972` q86; 3 bloom `527×486`; underglow `240×180 L`; bg `1440×1080`; v2 knob `512×512`; 7 codex `384×384` q84 (`273 790 B`); about `930×255` q86 (`83 657 B`); бюджет `4.5696 MiB` (`<=4.65`). |
| Hardware fit 4A/4B | Body `644.951×595`, воздух `38.5 px`; крутилки `Ø72.110` + readout padding `8 px`; `REGISTER` 3 спрайта `256×256`, nut alignment `0.0 px`; `FUZZ` `-34.06/+0.26/+34.18°`; drawer `y=304` (5B). |
| Presets 4B | `Init` (registry defaults, immutable, first) + `14` полных 48-параметрических снимков вшиты; пользовательские — `PropertiesFile`. |
| Advanced 5A contract | `top_y=304` (air `10.352 px`), tabs `5×170×36` (gap `2`), cards `157.5×174` (`Ø56` knob), codex `248×248` + caption `96`, About `640×430` + banner `620×170`, spotlight `0.42`/hole `44`, `36/36` registry parity. |

- `.gitignore` исключает `external/`, `build_*`, `dist`, `.venv/`, `.temp/`, `data/iter_*/` и все WAV/NAM/AIFF/FLAC внутри `user/`.
- `user/` read-only: ни один скрипт не изменяет его содержимое.
- NAM-профили рекомендуется выбирать с непустым `input_level_dbu >= 12`; при отсутствии bench фиксирует явный fallback.

## 6. Инварианты и жёсткие ограничения

- Vision-анализ изображений запрещён; инспекция только численная.
- `tenebrae_dsp` не включает JUCE, APVTS, NAM, файловый I/O и аллокации в `processBlock`.
- `processBlock` заполняет `ParameterSnapshot` один раз на блок и не создаёт `juce::String`.
- Hard-bypass: после `8 ms` `out[n]=in[n]` побитово, `max_abs_diff == 0.0`, стерео-изоляция сохраняется.
- Тракт: `DI Sculpt -> RegisterBrain -> CLANK/BOIL/CORE -> Stack Routing -> PUSH -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter`; все состояния `double`, аудио `float`.
- Единый HIIR-домен: `2x`/`4x`; production `SYS_MIX 50/50` ripple `< 0.5 dB` в `100 Hz–14 kHz` на A1, B1, B1b.
- `Silence Sweep`: пик `< −120 dBFS` при свипе всех `48` параметров; `Zero-Point Law` на цифровом нуле.
- `Multi-SR × Block`: `44.1`, `48`, `88.2`, `96`, `192 kHz` × `16`, `64`, `512`, `2048`, `4096` сэмплов, `0` NaN/Inf.
- CPU SSE2: `RTF @ 96 kHz, full 4x, Mono Sum < 0.032` (факт `0.0287`); `Dual Mono < 0.07` (факт `0.0537`); hibernation `3/3`, speedup `>100x`.
- Все не-ASCII строки C++ проходят через `juce::String::fromUTF8`.
- `Dead-Control 48/48`: `46` аудио-параметров дают `max_abs_diff > 1e-4`, плюс `SYS_MIDI_CHANNEL` и `ADV_BOIL_LATCH`.
- `A1` C++ vs Python: корреляция `> 0.95`, полосы `63 Hz–8 kHz` в пределах `1 dB`; ZDF АЧХ `< 0.05 dB`.
- 2B NAM: `60` кейсов; Sub-Mud 5150 `<16.5%`; `Presence/Clank <= 0.20` на A1 и A2 (включая Diezel).
- 3C C++: `SUB <0.5%` энергии `<35 Hz`; FOLD ASR `<= -55 dB`, Ultra-HF `<0.08%`; `STACK_ORDER` spread `<3 dB`; Dead-Control `48/48`; NAM `104` кейса, `0` non-finite; B3 post-cab `Presence/Clank <= 0.22`, centroid `1000–1850 Hz`.
- 4B-fix2/3 UI: v2-текстура крутилки (`sector_uniformity 15.667`), hover outline `+10% / 1.5 px`, 3-поз. `REGISTER` (`nut_alignment 0.0`), Gaussian underglow `240×180 L` (`max_step 0.0196`), Editor readout без обрезки, dirty `*`/`v` слоты, `Init` + preset reset, Undo/Redo poll; `36/36`; бюджет `4.1736 MiB`.
- 5A Phase A: 7 codex `384×384 RGB` (edge luma `<45`), About `930×255` (aspect `3.647`), `36/36` parity (`0` дублей/пропусков), `0` overlaps, air `12/10/7/16 px`, Font Floor `>=10/11.5`, contrast active `>=9.64:1` / dim `>=5.63:1`; C++/CMake не менялись; `8/8`.
- Windows VST3 `v0.4.0`: `0` MinGW DLL, экспорты `GetPluginFactory`, `InitDll`, `ExitDll`, strip.
- UI: 1 жест = 1 шаг Undo, 20 Hz tick обновляет Undo/Redo и будит 60 FPS анимацию, A/B round-trip, Mix Lock, double-click → значение пресета; `0` не-ASCII raw literal.
- Python используется только через `.venv`.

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
./build_linux/tenebrae_cli --dead-control-pole-a
./build_linux/tenebrae_cli --dead-control-all
./build_linux/tenebrae_cli --boil-sub-fold-test --in data/test_inputs/synth_ultralow_E1_48k.wav --in2 data/test_inputs/synth_twotone_asr_48k.wav
./build_linux/tenebrae_cli --register-classify --in data/test_inputs/synth_chord_add9_48k.wav
./build_linux/tenebrae_cli --stack-order-test --in data/test_inputs/synth_riff_A1_48k.wav
./build_linux/tenebrae_cli --pick-blanking-test
./build_linux/tenebrae_cli --duck-glue-test
./build_linux/tenebrae_cli --multi-sr-test
./build_linux/tenebrae_cli --hibernation-test
./build_linux/tenebrae_cli --in data/test_inputs/synth_riff_A1_48k.wav --out data/iter_2b/a1.wav --preset A1
./build_linux/nam_reamp_cli --calibration-selftest
.venv/bin/python src/scripts/reamp_bench.py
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
.venv/bin/python src/scripts/validate_iter_5a.py
./build_linux/tenebrae_ui_snapshot --self-test
./build_linux/tenebrae_ui_snapshot --state skull_peak --reactive 1 --out /tmp/tenebrae_ui.png
cmake -S . -B build_win -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/toolchain-mingw-w64-x86_64.cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build_win -j4 --target Tenebrae_VST3 Tenebrae_Standalone
x86_64-w64-mingw32-objdump -p build_win/Tenebrae_artefacts/Release/VST3/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3
bash src/scripts/deploy_vst3.sh --system
wc -l docs/SPEC.md
git status --short
```

Ожидаемые проверки:

- `tenebrae_cli --dump-params`: ровно `48` уникальных ID.
- `validate_iter_1b.py`: все гейты `PASS`.
- `validate_iter_2a.py`: `13` из `13` гейтов, `64` из `64` NAM-кейсов.
- `validate_iter_2b.py`: все гейты `PASS`, `60` NAM-кейсов, JSON и 3 PNG в `docs/iterations/iter_2b/plots/`.
- `validate_iter_3a.py`: все гейты `PASS`, `60` NAM-кейсов, JSON и 3 PNG в `docs/iterations/iter_3a/plots/`.
- `validate_iter_3b.py`: `16/16` гейтов, `84` NAM-кейса, JSON и 3 PNG в `docs/iterations/iter_3b/plots/`.
- `validate_iter_3c.py`: `18/18` гейтов, `104` NAM-кейса, JSON и 3 PNG в `docs/iterations/iter_3c/plots/`.
- `calibrate_assets.py` + `validate_iter_4a.py`: `12/12` калибровочных и `14/14` валидационных гейтов, `14/14` пресетов, 3 PNG-мокапа в `docs/iterations/iter_4a/plots/`.
- `validate_iter_4b.py`: `36/36` гейтов, `14/14` пресетов, 2 сводных UI-листа в `docs/iterations/iter_4b/plots/`.
- `calibrate_media_5a.py` + `validate_iter_5a.py`: `8/8` гейтов, `36/36` parity, `4.5696 MiB`, 2 мокап-листа в `docs/iterations/iter_5a/plots/`.
- `docs/SPEC.md`: не более `245` строк и ровно семь разделов.
- `git status --short`: пусто после коммита.
