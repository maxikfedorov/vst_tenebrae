# Спецификация каркаса 1B и `nam_reamp_cli` (Итерация 1A)

**Статус:** контракт фазы `A`; `CMakeLists.txt`, C++-цели и Python-стенд ещё не реализованы.

## 1. Границы реализации 1B

- Linux-таргеты: `tenebrae_dsp`, `TenebraeAssets`, `tenebrae_ui`, `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli`.
- Windows-таргеты: `Tenebrae_VST3`, `Tenebrae_Standalone`; `NeuralAmpModelerCore` в них не входит.
- `tenebrae_dsp` — чистый C++20 без JUCE, APVTS, GUI, NAM и файловых форматов.
- `TenebraeAssets` — только упаковка `assets/`; UI не читает файлы с диска.
- `tenebrae_ui` зависит от JUCE и `TenebraeAssets`, но не от NAM.
- `tenebrae_cli` линкует только `tenebrae_dsp`; `nam_reamp_cli` линкует только Linux NAM и собственный WAV/resampling-контур.

## 2. Пины внешних зависимостей

| Путь | Источник | Pin | Лицензия | Назначение |
| :--- | :--- | :--- | :--- | :--- |
| `external/JUCE` | `juce-framework/JUCE` | tag `7.0.12`, commit `4f43011b96eb0636104cb3e433894cda98243626` | JUCE GPLv3/commercial | Plugin, Standalone, UI, snapshot. |
| `external/hiir` | header-only mirror HIIR v1.50 | commit `51ec3c01a1762a42f37539f60d95f5ef515b0f4d` | WTFPL v2 | Только SSE2 `UpSampler2x`/`DownSampler2x`; `alignas(16)`. |
| `external/NeuralAmpModelerCore` | `sdatkinson/NeuralAmpModelerCore` | v0.7.0, commit `a17870c3b0dfc0a3a49dc053d6f34d6bd2e7a018` | MIT | Только Linux `nam_reamp_cli`. |
| `external/NeuralAmpModelerCore/Dependencies/eigen` | submodule | `bc3b39870ecb690a623a3f49149a358b95c5781d` | MPL-2.0 | NAM. |
| `external/NeuralAmpModelerCore/Dependencies/AudioDSPTools` | submodule | `0827c6c2fc0deced568536142ea86f189e0b98a1` | MIT; Lanczos file has MIT/BSD exception | NAM и Lanczos resampler. |

- `external/` остаётся в `.gitignore`; bootstrap-скрипт 1B проверяет commit каждого dependency перед конфигурацией.
- Для HIIR запрещены AVX/AVX2/AVX-512 headers и флаги; публичный путь — SSE2.
- NAM не добавляется в include path, compile definitions, link interface или install/export set plugin-целей.

## 3. План `CMakeLists.txt`

### 3.1 Общие правила

- C++20, `CMAKE_CXX_STANDARD_REQUIRED ON`, `CMAKE_CXX_EXTENSIONS OFF`.
- Linux и Windows — отдельные configure-профили; NAM-блок активен только при `CMAKE_SYSTEM_NAME STREQUAL "Linux"` и `NOT CMAKE_CROSSCOMPILING`.
- Все предупреждения включены; публичные headers не тянут JUCE/NAM.
- Plugin flags следуют `docs/runbooks/toolchain_wsl2_mingw.md`; `-mavx*`, `-march=native` и `-ffast-math` запрещены.
- `tenebrae_dsp` получает `-O3 -fno-math-errno -ffp-contract=fast -mfpmath=sse -msse2`; `nam_reamp_cli` — `-O3 -fno-fast-math -ffp-contract=off`.

### 3.2 Граф целей

| Цель | Тип | Зависимости | Контракт |
| :--- | :--- | :--- | :--- |
| `tenebrae_dsp` | static | HIIR headers | `ParameterSnapshot` POD, zero-allocation processing, no JUCE/APVTS. |
| `TenebraeAssets` | static | JUCE binary-data target | Fonts/sprites embedded; no runtime file I/O. |
| `tenebrae_ui` | static | JUCE, `TenebraeAssets` | LookAndFeel, controls, drawer, snapshot renderer. |
| `TenebraePlugin` | static | `tenebrae_dsp`, `tenebrae_ui`, JUCE | Processor/editor boundary and APVTS adapter. |
| `Tenebrae_VST3` | plugin | `TenebraePlugin` | Windows x64 VST3; static MinGW link; strip; exports checked. |
| `Tenebrae_Standalone` | executable | `TenebraePlugin` | Windows x64 standalone; static MinGW link. |
| `tenebrae_cli` | executable | `tenebrae_dsp` | Offline WAV processing and invariant tests. |
| `tenebrae_ui_snapshot` | executable | `tenebrae_ui`, JUCE | Offscreen `960×720` render and numeric layout report. |
| `nam_reamp_cli` | executable | NAM, Eigen, AudioDSPTools | Linux-only calibrated model renderer. |

`TenebraePlugin` не линкуется в `nam_reamp_cli`; `nam_reamp_cli` не линкуется в plugin. Отдельный `NAM` CMake project не подключается целиком: в 1B используется минимальный список его исходников либо `add_subdirectory` с отключёнными tools/tests и изолированным include interface.

### 3.3 Проверки сборки

- Linux: configure/build всех native-целей, затем `tenebrae_cli --self-test`, `tenebrae_ui_snapshot`, `nam_reamp_cli --help`.
- Windows: MinGW-w64 posix, `Tenebrae_VST3`/`Tenebrae_Standalone`, `objdump -p` без MinGW DLL, три экспорта VST3, strip.
- `git status` не должен содержать `external/`, `build_*/`, `dist/`, `.venv/`, `.temp/`.

## 4. Контракт `nam_reamp_cli`

### 4.1 CLI

```text
nam_reamp_cli
  --model <model.nam>
  --input <input.wav>
  --output <output.wav>
  [--di-dbu <dBu>]
  [--gain-db <dB>]
  [--output-mode normalized|calibrated]
  [--out-dbu <dBu>]
  [--strict-calibration]
  [--telemetry <telemetry.json>]
  [--block-size <frames>]
```

- Вход: PCM16/24/32 или IEEE float32, mono/stereo; stereo приводится к `(L+R)/2`.
- Выход: mono IEEE float32 на `GetExpectedSampleRate()` модели.
- Модель должна иметь `1` вход и `1` выход; неизвестная expected sample rate отклоняется.
- `--block-size` по умолчанию `64`, допустимый диапазон `1..4096`; `Reset` получает максимум `4096`.

### 4.2 Загрузка и прогрев

1. `nam::validate_nam_file` проверяет JSON до создания DSP.
2. Модель загружается с `DspLoadOptions.prewarm=false`.
3. `SetPrewarmOnReset(false)` отключает автоматический прогрев в `Reset`.
4. `Reset(expectedRate, 4096)` выполняется вне аудио-контекста.
5. `prewarm()` вызывается ровно один раз; его выход не записывается в WAV.
6. Обработка идёт блоками `block-size`; хвост входа не дополняется нулями.

### 4.3 Ресемплинг

- Если `inputRate != expectedRate`, вход ресемплируется до модели детерминированным Lanczos-контуром AudioDSPTools, `A=12`, mono.
- Фаза — рациональная (`gcd` частот), без накопления double-ошибки; края файла обрабатываются явным flush.
- В телеметрии записываются `input_sample_rate`, `model_sample_rate`, `resampled`, `resampler="lanczos_a12"`.
- Если частоты равны, resampler не создаётся.

### 4.4 Калибровка

`metadata.input_level_dbu` и `output_level_dbu` трактуются как dBu RMS, соответствующие `0 dBFS peak` синусоиде `1 kHz`.

```text
gain_in_db = gain_db + (di_dbu - input_level_dbu)
gain_out_db = output_level_dbu - out_dbu          # calibrated
gain_out_db = -18.0 - loudness                    # normalized
```

- Физическая проверка знака: DI `+12 dBu`, модель снята при `+18 dBu` → вход ослабляется на `-6 dB` (`12 - 18 = -6`), а не усиливается. `validate_iter_1b.py` содержит unit-тест этого знака.
- `--di-dbu` — уровень dBu, который представляет `0 dBFS` синусоида на входном интерфейсе.
- `--out-dbu` — аналогичный уровень выходного интерфейса; если не задан, используется `--di-dbu`.
- `--gain-db` — явный override входного gain; в телеметрии `calibration_source="manual"`.
- `--output-mode normalized`: выход модели без `gain_out_db`.
- `--output-mode calibrated`: выход умножается на `10^(gain_out_db/20)`.
- Без `--strict-calibration`: отсутствующие metadata/interface levels дают `0 dB` fallback и `calibration_fallback=true` с массивом причин.
- `--strict-calibration`: отказ при любом fallback, отсутствии `input_level_dbu`, отсутствии явного `--di-dbu`, а в calibrated-режиме — при отсутствии `output_level_dbu` и `--out-dbu`; manual `--gain-db` также отклоняется.

### 4.5 OOD-телеметрия

JSON содержит только конечные числа; `NaN/Inf` отражаются счётчиками.

| Поле | Определение |
| :--- | :--- |
| `ood_fraction` | Доля отсчётов входа модели с `abs(x_nam) > 1.0`. |
| `peak_in_dbfs` | `20·log10(max(abs(x_nam)))`; `-inf` заменяется на `null`. |
| `dc_offset` | Среднее выходного сигнала после выбранного output mode. |
| `max_abs_out` | Максимум модуля выхода. |
| `non_finite_count` | Число нефинитных входов/выходов модели. |
| `calibration_fallback` | `true`, если применён хотя бы один fallback. |
| `calibration_source` | `metadata`, `manual` или `fallback`. |
| `metadata` | `input_level_dbu`, `output_level_dbu`, `sample_rate`, `architecture`, `version`. |
| `processing` | Фактический gain, block size, число кадров и resampler. |

Любой `non_finite_count > 0` завершает CLI ненулевым кодом после записи телеметрии.

## 5. Контракт `reamp_bench.py`

- Вход: WAV-выходы `tenebrae_cli` для шести синтетических сигналов и живых DI Заказчика.
- Матрица: `5150`, `Diezel`, `Marshall` NAM + `ir_4x12_synthetic.wav`; при отсутствии любой модели строка помечается `BLOCKED`, а не заменяется молча.
- Контрольный fallback: физический 4x waveshaper-прокси для экстремальных `BOIL/SUB/FOLD`; он не считается заменой NAM.
- Метрики: `Vassilakis Roughness`, `SFM`, `Sub-Mud <120 Hz`, `Aliasing >8 kHz`, `EMS`, `Crest`, `OOD`, `non_finite_count`.
- Результат — строгий JSON с `PASS/FAIL/BLOCKED`, путями входов, SHA256 и версиями инструментов.

## 6. Контракт `tenebrae_cli` и snapshot

- `tenebrae_cli` принимает WAV и JSON-снимок параметров; пишет WAV и JSON-метрики.
- Обязательные режимы: `null`, `silence`, `phase-mix`, `dead-control`, `multi-sr-block`, `hibernation`.
- `tenebrae_ui_snapshot` рендерит `960×720` без окна и без vision-анализа; метрики геометрии/контраста вычисляются численно.
- UI snapshot не входит в Windows plugin binary и не требует NAM.

## 7. Синтетические входы 1A

`src/scripts/make_test_inputs.py` создаёт шесть `48 kHz`, mono, IEEE float32 WAV в `data/test_inputs/` и JSON-контракт в `docs/iterations/iter_1a/plots/iter_1a_synth_inputs.json`:

- `synth_ultralow_E1_48k.wav`;
- `synth_riff_A1_48k.wav`;
- `synth_chord_add9_48k.wav`;
- `synth_lead_B4_48k.wav`;
- `synth_twotone_asr_48k.wav`;
- `synth_impulse_48k.wav`.

WAV остаются в `.gitignore`; JSON и скрипт — в репозитории. Повторный запуск должен давать идентичные SHA256.
