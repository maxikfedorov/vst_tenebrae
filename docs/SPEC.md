# TENEBRAE — текущая системная спецификация (As-Is)

**Область:** фактическое содержимое репозитория и рабочие контракты.

**Ветка:** `main`.

**C++ runtime:** реализован каркас 1B: чистый DSP, APVTS-слой, JUCE plugin/standalone и три CLI. Полюс A откалиброван в Python-прототипе 2A; боевой C++ DSP пока остаётся линейным.

## 1. Назначение и границы системы

TENEBRAE — pre-amp DI Sculptor и synth-fuzz для гитарного DI перед хайгейн-усилителем. Репозиторий содержит SDD-контур, контракты параметров, числовой аудит, детерминированные тестовые входы и боевой C++20-каркас: `tenebrae_dsp` с HIIR 2x/4x и hard-bypass, APVTS ровно на `48` ID, минимальный JUCE-редактор `960×720`, Linux CLI и Windows VST3/Standalone. Полюс A (`DI Sculpt`, `CLANK`, `PUSH`, `Amp Interface`) реализован и откалиброван как Python-прототип с NAM Amp-in-the-Loop; боевые нелинейные DSP-узлы ещё не перенесены в C++.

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
| `src/dsp/tenebrae_engine.*` | HIIR SSE2 2x/4x домен, hard-bypass, `SYS_MIX`/`PUSH`/`SYS_OUTPUT`/SafetyLimiter, гибернация. |
| `src/processor/parameter_layout.*` | Регистрация `48` APVTS ID из общего реестра. |
| `src/processor/plugin_processor.*` | `AudioProcessor`, APVTS, снимок параметров раз в блок. |
| `src/processor/plugin_editor.*` | Скелет редактора `960×720`, фиксированный размер. |
| `src/ui/tenebrae_look_and_feel.*` | Палитра и вшитые шрифты `EBGaramond12`/`UISans`. |
| `src/cli/tenebrae_cli.cpp` | Registry dump, обработка WAV и DSP-инварианты. |
| `src/cli/tenebrae_ui_snapshot.cpp` | Offscreen-рендер редактора в PNG + числовой JSON. |
| `src/cli/nam_reamp_cli.cpp` | Linux NAM re-amp с калибровкой и OOD-телеметрией. |
| `src/cli/wav_io.*` | RIFF/WAVE reader/writer PCM 16/24/32 и float32. |
| `src/scripts/` | Bootstrap, EDA, synth-генератор, NAM bench, Pole A prototype, валидация, deploy. |
| `src/scripts/proto_clank_2a.py` | Python-прототип Полюса A: Stage 0, CLANK, PUSH, Amp Interface, ASR/phase/FR-тесты. |
| `src/scripts/validate_iter_2a.py` | Матрица 2A: мат-гейты, NAM Amp-in-the-Loop, audition WAV, графики. |
| `src/scripts/reamp_bench.py` | NAM baseline, pre-cab/post-cab метрики, `post_ir_trim_db=-6.0`. |
| `assets/` | `4` шрифта и `11` PNG-спрайтов, вшиваются в `TenebraeAssets`. |
| `external/` | Pinned JUCE 7.0.12, HIIR v1.50, NAM v0.7.0; Git игнорирует каталог. |
| `data/test_inputs/` | Шесть синтетических WAV и мигрированные DI/IR; WAV игнорируются Git. |
| `user/` | Read-only исходники Заказчика; аудио и NAM игнорируются Git. |

## 3. Внешние контракты и точки входа

| Точка | Вход | Выход |
| :--- | :--- | :--- |
| `src/scripts/bootstrap_deps.sh` | Pins JUCE/HIIR/NAM/Eigen/AudioDSPTools | Проверенные `external/` checkout. |
| `src/scripts/validate_iter_1b.py` | Собранные CLI | `validation_iter_1b.json` со всеми гейтами. |
| `src/scripts/reamp_bench.py` | 4 DI × 3 Amp-only NAM + Mesa 4x12 IR | `nam_baseline_1b.json`; pre-cab/post-cab метрики; рендеры в `data/iter_1b/`. |
| `src/scripts/proto_clank_2a.py` | WAV + `--preset` A1, A2 или A3 | Wet-DI float32 WAV и JSON пика. |
| `src/scripts/validate_iter_2a.py` | Прототип + NAM CLI | `validation_iter_2a.json`, 3 PNG, audition WAV в `data/iter_2a/`. |
| `tenebrae_cli --dump-params` | Реестр C++ | JSON `48` параметров. |
| `tenebrae_cli` + `--in`/`--out`/`--param` | WAV + значения | Обработанный float32 WAV + JSON. |
| `tenebrae_cli --null-test` | WAV | `max_abs_diff`, `pass`, `non_finite`. |
| `tenebrae_cli --silence-test` | — | `worst_peak_db`, `pass`. |
| `tenebrae_cli --hiir-phase-test` | — | `ripple_db`, `max_abs_deviation_db`. |
| `tenebrae_cli --multi-sr-test` | — | Матрица SR × block и `rtf_96k_4x_block512`. |
| `tenebrae_cli --hibernation-test` | — | `sleep_transitions`, `wake_transitions`. |
| `tenebrae_ui_snapshot` | — | PNG `960×720`, `pixel_std`, `title`, `fonts`. |
| `nam_reamp_cli` | `.nam`, WAV, флаги калибровки | Mono float32 WAV + телеметрия JSON. |
| `nam_reamp_cli --calibration-selftest` | — | Проверка знака `+12→+18 = −6 dB`. |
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
| Validation JSON | `schema`, `gates[]`, `pass`, `gate_count`, `gates_passed`. |
| 2A validation JSON | `gates[]`, `cases[]`, `twotone_probe`, `selector`, `ir`, `post_ir_trim_db`. |
| Metric domains | `pre_cab.wet_di`, `pre_cab.amp_di`, `post_cab`; `clank_band_percent`, `post_cab_fizz_percent`, `presence_clank_ratio`. |
| NAM baseline JSON | `selector`, `ir`, `di_files[]`, `cases[]`, `all_complete`. |
| Snapshot JSON | `width`, `height`, `resizable`, `pixel_mean`, `pixel_std`, `title`, `status_utf8`, `fonts`. |
| WAV contract | RIFF/WAVE; вход PCM16/24/32 или float32; выход моно float32. |

- Калибровка NAM: `G_in,dB = G_user + (L_DI − L_in,model)`; calibrated output `L_out − L_out,user`; normalized `−18 − loudness`.
- `CORE_CLANK_ON=false && CORE_BOIL_ON=false` включает complementary crossfade `8 ms` и затем побитовый bypass.
- `SYS_MIX` смешивает dry и wet строго внутри одного HIIR-домена до downsampling.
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
| Pole A prototype | De-Humbucker source `2100 Hz Q1.05`; voices P90 `3900 Hz Q1.8`, Single `4800 Hz Q2.4`, Bass VI `3300 Hz Q1.4`; Pre-HPF taper `60+300·(TIGHT·0.01)^0.30`; 4x ADAA1; Anti-Fizz LPF `5.8–6.2 kHz`; drive compensation `(1+9·CLANK·0.01)^-1`. |
| Amp Interface | Modern `HPF130 + shelf -1.5@110 + bell +1.8@2.2k`; Dark `HPF60 + shelf +2@90 + bell +2.2@3.2k + LPF8.2k`; Crunch `HPF85 + bell +3@1.2k + LPF6.2k +4 dB`; Flat unity. |

- `.gitignore` исключает `external/`, `build_*`, `dist`, `.venv/`, `.temp/`, `data/iter_*/` и все WAV/NAM/AIFF/FLAC внутри `user/`.
- `user/` read-only: ни один скрипт не изменяет его содержимое.
- NAM-профили рекомендуется выбирать с непустым `input_level_dbu >= 12`; при отсутствии bench фиксирует явный fallback.

## 6. Инварианты и жёсткие ограничения

- Vision-анализ изображений запрещён; инспекция только численная.
- `tenebrae_dsp` не включает JUCE, APVTS, NAM, файловый I/O и аллокации в `processBlock`.
- `processBlock` заполняет `ParameterSnapshot` один раз на блок и не создаёт `juce::String`.
- Hard-bypass: после `8 ms` `out[n]=in[n]` побитово, `max_abs_diff == 0.0`, стерео-изоляция сохраняется.
- Активная wet-ветка 1B линейна; нелинейности появятся в итерациях `2B`/`3B`.
- HIIR-домен один: `2x` или `4x`; 50/50 dry/wet даёт ripple `< 0.5 dB` в `100 Hz–14 kHz`.
- `Silence Sweep`: пик `< −120 dBFS` при свипе всех `48` параметров.
- `Multi-SR × Block`: `44.1`, `48`, `96`, `192 kHz` × `16`, `64`, `512`, `2048` сэмплов, `0` NaN/Inf.
- Hibernation: не менее `3` циклов sleep/wake; пробуждение без fade-in.
- Все не-ASCII строки C++ проходят через `juce::String::fromUTF8`.
- Pole A Python-прототип: silence `0.0`, phase ripple `< 0.5 dB`, ASR(4x+ADAA) `<` ASR(1x), De-Humbucker guard `< 0 dB @12 kHz`.
- 2A NAM-матрица: `64` из `64` кейсов, `13` из `13` гейтов; Sub-Mud 5150 `<16.5%`; Presence/Clank `<=0.20`.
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
./build_linux/tenebrae_cli --multi-sr-test
./build_linux/tenebrae_cli --hibernation-test
./build_linux/tenebrae_ui_snapshot --out docs/iterations/iter_1b/plots/ui_snapshot_1b.png
./build_linux/nam_reamp_cli --calibration-selftest
.venv/bin/python src/scripts/reamp_bench.py
.venv/bin/python src/scripts/validate_iter_1b.py
.venv/bin/python src/scripts/proto_clank_2a.py --in data/test_inputs/synth_riff_A1_48k.wav --out data/iter_2a/proto.wav --preset A1
.venv/bin/python src/scripts/validate_iter_2a.py
cmake -S . -B build_win -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/toolchain-mingw-w64-x86_64.cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build_win -j4 --target Tenebrae_VST3 Tenebrae_Standalone
x86_64-w64-mingw32-objdump -p build_win/Tenebrae_artefacts/Release/VST3/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3
bash src/scripts/deploy_vst3.sh --system
wc -l docs/SPEC.md
git status --short
```

Ожидаемые проверки:

- `tenebrae_cli --dump-params`: ровно `48` уникальных ID.
- `validate_iter_1b.py`: все гейты `PASS`, JSON в `docs/iterations/iter_1b/plots/`.
- `validate_iter_2a.py`: `13` из `13` гейтов, `64` из `64` NAM-кейсов, JSON и PNG в `docs/iterations/iter_2a/plots/`.
- `docs/SPEC.md`: не более `250` строк и ровно семь разделов.
- `git status --short`: пусто после коммита.
