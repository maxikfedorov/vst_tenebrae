# TENEBRAE — текущая системная спецификация (As-Is)

**Область:** фактическое содержимое репозитория и рабочие контракты.

**Ветка:** `main`.

**C++ runtime:** боевой двухполюсный C++20 движок `v0.3.0`: Полюс A (`DI Sculpt`, `CLANK`, `PUSH`, `Amp Interface`) + Полюс B (`BOIL/SUB/FOLD`, `CORE`) + `RegisterBrain` + `Mono Sum` fast path. Python-прототипы 2A/3A остаются калибровочными эталонами.

## 1. Назначение и границы системы

TENEBRAE — pre-amp DI Sculptor и synth-fuzz для гитарного DI перед хайгейн-усилителем. Репозиторий содержит SDD-контур, контракты параметров, числовой аудит, детерминированные тестовые входы и боевой C++20-каркас: `tenebrae_dsp` с HIIR 2x/4x, APVTS ровно на `48` ID, минимальный JUCE-редактор `960×720`, Linux CLI и Windows VST3/Standalone. Полюс A и Полюс B реализованы в C++20 и проверены NAM Amp-in-the-Loop; `RegisterBrain` управляет `guard`, `clip_scale`, `starve_scale`, `core_boost` и lead-сглаживанием.

## 2. Карта модулей

| Путь | Ответственность |
| :--- | :--- |
| `AGENTS.md` | Операционный регламент, SDD-правила, запреты, формат итераций. |
| `docs/MANIFEST.md` | Целевой продукт и UX. |
| `docs/SPEC.md` | Текущее состояние репозитория. |
| `docs/PARAMETER_REGISTRY.md` | Контракт `48` APVTS ID. |
| `docs/iterations/` | Подкаталоги итераций: отчёт `iter_<ID>_report.md`, `plots`, RFC/спецификации. |
| `docs/runbooks/` | Toolchain, DSP/NAM и JUCE UI инварианты. |
| `CMakeLists.txt` | Граф целей Linux/Windows и флаги сборки. |
| `cmake/` | MinGW toolchain и `Windows.h` case-shim. |
| `src/dsp/parameter_registry.h` | Единый реестр `48` параметров, типы, диапазоны, defaults, `ParameterSnapshot`. |
| `src/dsp/tenebrae_engine.*` | Два полюса, `RegisterBrain`, stack routing, hard-bypass, hibernation, `Mono Sum` fast path/`Dual Mono`, `SYS_MIX`, `SYS_OUTPUT`, SafetyLimiter. |
| `src/dsp/zdf_svf.h` | Cytomic TPT/ZDF SVF (LP/HP/BP), RBJ bell/shelf, one-pole TPT, `BiquadPoleZero` для De-Humbucker. |
| `src/dsp/di_sculpt_stage.h` | Stage 0: DC20, Input Trim, Gate, De-Humbucker morph, Guard LPF, Mud Cut, Pick Attack. |
| `src/dsp/clank_stage.h` | Pre-HPF, Mid-Clank, HIIR 2x/4x, ADAA1, dynamic bias, Anti-Fizz, DC, DriveComp, PUSH. |
| `src/dsp/boil_stage.h` | `BOIL` двухкаскадный pinch/starve, `SUB` Schmitt+CD4013, `FOLD` bounded sine k `1.2..4.2` + ADAA1, LR4 `CORE`. |
| `src/dsp/register_brain.h` | 4 полосы, Tilt/SFM, onset-rate, decimated YIN, октавная коррекция, веса и lock-free телеметрия. |
| `src/dsp/amp_interface.h` | Четыре линейных профиля Amp Interface и `20 ms` кроссфейд. |
| `src/dsp/fast_math.h` | Padé `fastTanh` и табличный `log(cosh)` для real-time ADAA. |
| `src/dsp/pole_a_presets.h` | Заводские пресеты `A1..A3`, `B1`, `B1b`, `B2`, `B3`, `B4`. |
| `src/dsp/param_smoother.h` | По-сэмпловый one-pole smoother. |
| `src/processor/parameter_layout.*` | Регистрация `48` APVTS ID из общего реестра. |
| `src/processor/plugin_processor.*` | `AudioProcessor`, APVTS, снимок параметров раз в блок. |
| `src/processor/plugin_editor.*` | Скелет редактора `960×720`, фиксированный размер. |
| `src/ui/tenebrae_look_and_feel.*` | Палитра и вшитые шрифты `EBGaramond12`/`UISans`. |
| `src/cli/tenebrae_cli.cpp` | Registry dump, WAV-обработка, 2B/3B-пробы и CPU/Dead-Control аудит. |
| `src/cli/tenebrae_ui_snapshot.cpp` | Offscreen-рендер редактора в PNG + числовой JSON. |
| `src/cli/nam_reamp_cli.cpp` | Linux NAM re-amp с калибровкой и OOD-телеметрией. |
| `src/cli/wav_io.*` | RIFF/WAVE reader/writer PCM 16/24/32 и float32. |
| `src/scripts/` | Bootstrap, EDA, synth, NAM bench, Python-прототип, валидация, deploy. |
| `src/scripts/proto_clank_2a.py` | Python-эталон Полюса A и метрик 2A. |
| `src/scripts/proto_boil_register_3a.py` | Python-эталон Полюса B (`BOIL/SUB/FOLD`), `CORE`, `RegisterBrain`, пресеты `B1..B4`. |
| `src/scripts/validate_iter_2a.py` | Матрица 2A (Python + NAM). |
| `src/scripts/validate_iter_2b.py` | Матрица 2B: боевой C++ + NAM + audition + PNG. |
| `src/scripts/validate_iter_3a.py` | Матрица 3A: Python-прототип Полюса B + `RegisterBrain` + NAM + audition + PNG. |
| `src/scripts/validate_iter_3b.py` | Матрица 3B: боевой C++ Полюса B + `RegisterBrain` + 84 NAM-кейса + audition + PNG. |
| `src/scripts/reamp_bench.py` | NAM baseline, pre-cab/post-cab метрики, `post_ir_trim_db=-6.0`. |
| `assets/` | `4` шрифта и `11` PNG-спрайтов, вшиваются в `TenebraeAssets`. |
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
| `src/scripts/reamp_bench.py` | 4 DI × 3 Amp-only NAM + Mesa 4x12 IR | Pre-cab/post-cab JSON и рендеры. |
| `tenebrae_cli --dump-params` | Реестр C++ | JSON `48` параметров. |
| `tenebrae_cli` + `--in`/`--out`/`--preset`/`--param` | WAV и значения | Обработанный float32 WAV + JSON. |
| `tenebrae_cli --null-test` | WAV | `max_abs_diff`, `pass`, `non_finite`. |
| `tenebrae_cli --silence-test` | — | `worst_peak_db`, `pass`. |
| `tenebrae_cli --hiir-phase-test` | — | Ripple 2x/4x при `CLANK 0/50`. |
| `tenebrae_cli --zdf-parity-test` | — | АЧХ `dc20`, De-Humbucker, Pre-HPF, bell, Amp profiles. |
| `tenebrae_cli --tight-sweep-test` | — | Измеренные `-3 dB` углы `TIGHT 0..100%`. |
| `tenebrae_cli --dead-control-pole-a` | — | `24` параметра и `max_abs_diff`. |
| `tenebrae_cli --dead-control-all` | — | `46` аудио-параметров + MIDI + latch = `48/48`. |
| `tenebrae_cli --boil-sub-fold-test` | ultra-low WAV + two-tone WAV | silence, `SUB <35 Hz`, FOLD ASR/Ultra-HF. |
| `tenebrae_cli --register-classify` | WAV | `w_sub/riff/chord/lead`, `f0`, aperiodicity, onset-rate. |
| `tenebrae_cli --stack-order-test` | WAV | RMS трёх топологий, `max_abs_diff`, spread. |
| `tenebrae_cli --pick-blanking-test` | — | Веса до/после щелчка медиатора. |
| `tenebrae_cli --aliasing-test` | WAV + `--out-dir` | Пять ASR-вариантов и HF-control WAV. |
| `tenebrae_cli --multi-sr-test` | — | Матрица SR × block и `rtf_96k_4x_block512`. |
| `tenebrae_cli --hibernation-test` | — | `sleep_transitions`, `wake_transitions`. |
| `tenebrae_ui_snapshot` | — | PNG `960×720`, `pixel_std`, `title`, `fonts`. |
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
| CLANK state | Pre-HPF/dip/bell, per-channel HIIR 2x/4x, ADAA1 `xPrev`/`biasPrev`, bias envelope, Anti-Fizz, DC. |
| Amp Interface state | Два банка ZDF-секций на канал и `20 ms` линейный кроссфейд. |
| Validation JSON | `schema`, `gates[]`, `pass`, `gate_count`, `gates_passed`. |
| 2B validation JSON | `gates[]`, `cases[]`, `a1_parity`, `alias`, `cpu`, `twotone_probe`, `audition`, `plots`. |
| Boil state | На канал: `preHpf`, LR4 split, CORE, tone, DC, rail/env, sputter gate, Schmitt/flip-flop, fold ADAA. |
| `RegisterControls` | `guard`, `clipScale`, `starveScale`, `coreBoost`, `leadBellCut`, `riffDrive`, `railBoost`, `leadTrim`, `f0Hz`. |
| 3A validation JSON | `gates[]`, `register`, `musical_effect`, `cases[]`, `audition`, `plots`; `phase: "A"`. |
| Metric domains | `pre_cab.wet_di`, `pre_cab.amp_di`, `post_cab`. |
| NAM baseline JSON | `selector`, `ir`, `di_files[]`, `cases[]`, `all_complete`. |
| Snapshot JSON | `width`, `height`, `resizable`, `pixel_mean`, `pixel_std`, `title`, `status_utf8`, `fonts`. |
| WAV contract | RIFF/WAVE; вход PCM16/24/32 или float32; выход float32. |

- Калибровка NAM: `G_in,dB = G_user + (L_DI − L_in,model)`; calibrated output `L_out − L_out,user`; normalized `−18 − loudness`.
- `CORE_CLANK_ON=false && CORE_BOIL_ON=false` включает `8 ms` complementary crossfade и затем побитовый bypass.
- `SYS_MIX` смешивает dry и wet строго внутри одного HIIR-домена CLANK до downsampling; dry проходит 2-tap ADAA-компенсацию.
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
| Linux build | `build_linux/`, Ninja, цели `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli`, `Tenebrae_VST3`. |
| Windows build | `build_win/`, toolchain MinGW, static link, strip, `VST3_AUTO_MANIFEST FALSE`. |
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
| Pole B C++ | `BOIL` g_pre `4..55`, rail `>=0.06`, 2-каскад pinch+starve; `SUB` Schmitt/CD4013 + resonant LPF; `FOLD` `sin(kπ·tanh(g·x+sym))`, `k=1.2+3w`, `g=1.5+10.5b`. |
| RegisterBrain | 4 полосы `20–65/65–180/180–650/650–4000 Hz`, Tilt `350 Hz`, decimated YIN, hop `8 ms`, YIN каждые `32 ms`; октавная коррекция при `f0 60..160` и `r_sub < 0.12`. |
| B presets | `B1` pure BOIL `85/80/25`; `B1b` Parallel `85/75/45` 2x; `B2` SUB `85/85/35`; `B3` FOLD `85/80/40`; `B4` CHORD `65/55/55` 2x. |
| Stack trim | `Clank->Boil -0.5 dB`, `Boil->Clank +1.2 dB`, `Parallel +3.9 dB`; pure BOIL `0 dB`. |

- `.gitignore` исключает `external/`, `build_*`, `dist`, `.venv/`, `.temp/`, `data/iter_*/` и все WAV/NAM/AIFF/FLAC внутри `user/`.
- `user/` read-only: ни один скрипт не изменяет его содержимое.
- NAM-профили рекомендуется выбирать с непустым `input_level_dbu >= 12`; при отсутствии bench фиксирует явный fallback.

## 6. Инварианты и жёсткие ограничения

- Vision-анализ изображений запрещён; инспекция только численная.
- `tenebrae_dsp` не включает JUCE, APVTS, NAM, файловый I/O и аллокации в `processBlock`.
- `processBlock` заполняет `ParameterSnapshot` один раз на блок и не создаёт `juce::String`.
- Hard-bypass: после `8 ms` `out[n]=in[n]` побитово, `max_abs_diff == 0.0`, стерео-изоляция сохраняется.
- Тракт: `DI Sculpt -> RegisterBrain -> CLANK/BOIL/CORE -> Stack Routing -> PUSH -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter`; все состояния `double`, аудио `float`.
- HIIR-домен CLANK: `2x` или `4x`; 50/50 dry/wet даёт ripple `0.23 dB` (4x) и `0.95 dB` (2x) в `100 Hz–14 kHz`.
- `Silence Sweep`: пик `< −120 dBFS` при свипе всех `48` параметров; `Zero-Point Law` на цифровом нуле.
- `Multi-SR × Block`: `44.1`, `48`, `88.2`, `96`, `192 kHz` × `16`, `64`, `512`, `2048`, `4096` сэмплов, `0` NaN/Inf.
- CPU: `RTF @ 96 kHz, Mono Sum < 0.025` (факт `0.0239`); `Dual Mono < 0.06`; hibernation `3/3`, speedup `>3x`.
- Все не-ASCII строки C++ проходят через `juce::String::fromUTF8`.
- `Dead-Control 48/48`: `46` аудио-параметров дают `max_abs_diff > 1e-4`, плюс `SYS_MIDI_CHANNEL` и `ADV_BOIL_LATCH`.
- `A1` C++ vs Python: корреляция `> 0.95`, полосы `63 Hz–8 kHz` в пределах `1 dB`; ZDF АЧХ `< 0.05 dB`.
- 2B NAM: `60` кейсов; Sub-Mud 5150 `<16.5%`; `Presence/Clank <= 0.20` на A1 и A2 (включая Diezel).
- 3B C++: `SUB` даёт `<1%` энергии `<35 Hz`; FOLD ASR `< -35 dB`; `BOIL/SUB/FOLD` на нуле дают `0.0`; `STACK_ORDER` spread `<3 dB`; NAM `84` кейса, `0` non-finite.
- Windows VST3: `0` MinGW DLL, экспорты `GetPluginFactory`, `InitDll`, `ExitDll`.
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
- `docs/SPEC.md`: не более `250` строк и ровно семь разделов.
- `git status --short`: пусто после коммита.
