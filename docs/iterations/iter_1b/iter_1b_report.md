# Итерация 1B — сквозной каркас C++20/JUCE 7.0.12, HIIR SSE2, `nam_reamp_cli` и первый Windows VST3

**Итерация:** `1B`  
**Дата:** 2026-12-14  
**Ветка:** `main`  
**Commit:** одиночный атомарный коммит `feat(iter-1b): build C++20/JUCE7 skeleton, HIIR 4x engine, calibrated nam_reamp_cli and Windows VST3` (полный hash — `git log -1 --format=%H`)  
**Статус:** все обязательные гейты `PASS`.

## 1. Executive Summary

| Гейт | Результат | Ключевые цифры |
| :--- | :--- | :--- |
| Native build | `PASS` | `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli`, Linux `Tenebrae_VST3`/`Standalone` |
| APVTS registry parity | `PASS` | `48/48`, missing `0`, extra `0`, duplicates `0` |
| Null Test | `PASS` | `10/10` файлов: `6` synth + `4` живых DI, `max_abs_diff == 0.0`, `non_finite == 0` |
| Silence Sweep | `PASS` | `48` параметров × min/max, `worst_peak = -1000 dBFS` (точные нули) |
| HIIR 4x 50/50 Phase Comb | `PASS` | ripple `1.17e-06 dB` в `100 Hz–14 kHz`, max deviation `8.48e-07 dB` |
| Multi-SR × Block | `PASS` | `16/16` комбинаций `44.1/48/96/192 kHz` × `16/64/512/2048`, `0` NaN/Inf |
| CPU RTF @ 96 kHz, 4x, stereo | `PASS` | `0.006575` при бюджете `< 0.025` |
| Hibernation | `PASS` | `3` sleep / `3` wake цикла |
| NAM calibration sign | `PASS` | `+12→+18 = -6.0 dB`, `+18→+12 = +6.0 dB` |
| NAM baseline bench | `PASS` | `16/16` кейсов (`4` DI × `3` amp + `4` proxy), `ood_fraction = 0` |
| UI snapshot | `PASS` | `960×720`, `pixel_std = 15.38`, `pixel_mean = 19.29`, PNG `31 493 B` |
| UTF-8 source audit | `PASS` | `0` сырых не-ASCII вне `fromUTF8` |
| Windows x64 build | `PASS` | VST3 `7 304 682 B`, Standalone `8 514 648 B`, `0` MinGW DLL |
| VST3 exports | `PASS` | `GetPluginFactory`, `InitDll`, `ExitDll` |
| System deploy | `PASS` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, MD5 совпал, per-user дубль отсутствует |

**Итог:** `12/12` orchestrated-гейтов `PASS`, `validation_iter_1b.json.pass = true`.

## 2. Архитектурные и технические решения

### 2.1 Зависимости и изоляция

| Зависимость | Pin | Область |
| :--- | :--- | :--- |
| JUCE | `7.0.12`, `4f43011b96eb0636104cb3e433894cda98243626` | plugin, standalone, UI snapshot |
| HIIR | `51ec3c01a1762a42f37539f60d95f5ef515b0f4d` | только SSE2 2x/4x |
| NAM | `a17870c3b0dfc0a3a49dc053d6f34d6bd2e7a018` | только Linux `nam_reamp_cli` |
| Eigen | `bc3b39870ecb690a623a3f49149a358b95c5781d` | NAM |
| AudioDSPTools | `0827c6c2fc0deced568536142ea86f189e0b98a1` | NAM + Lanczos A12 |

- `src/scripts/bootstrap_deps.sh` проверяет commit каждого checkout до конфигурации.
- NAM никогда не входит в `tenebrae_dsp`, `TenebraePlugin`, `Tenebrae_VST3`, `Tenebrae_Standalone`; связь только через `nam_reamp_cli` на Linux.
- Для NAM CLI применён `--whole-archive`: иначе линкер выбрасывает static-регистрации парсеров `WaveNet`, `SlimmableContainer`, `Linear`.

### 2.2 `tenebrae_dsp`

- Один HIIR SSE2 домен: `Upsampler2xSse<12>` → `Upsampler2xSse<12>` (4x) и симметричный down-chain; коэффициенты `compute_coefs_spec_order_tbw(coefs, 12, 0.10)`.
- Dry и wet смешиваются строго внутри OS-домена до downsampling, поэтому 50/50 не даёт гребёнки.
- Hard-bypass: `CORE_CLANK_ON=false && CORE_BOIL_ON=false` → линейный complementary crossfade `8 ms`; после завершения `out[n]=in[n]` побитово, включая стерео-изоляцию. В bypass не работают `SYS_MIX`, `SYS_OUTPUT`, `PUSH`, limiter и OS.
- Активная wet-ветка 1B — честный линейный passthrough; нелинейные узлы появятся в `2B`/`3B`.
- `SYS_MIX`, `CORE_PUSH`, `SYS_OUTPUT` и `SafetyLimiter` (`knee 0.80`, ceiling `-0.1 dBFS`) уже подключены.
- `ScopedNoDenormals` на стороне JUCE; `std::isfinite` guard в DSP; пики `inPeakDb`/`outPeakDb` — `alignas(64)` атомики.
- Hibernation: вход `< -96 dBFS` и выход `< -100 dBFS` в течение `2.0 s`; `flushDspStates`, пробуждение с первого ненулевого блока без fade-in.

### 2.3 APVTS и processor

- Единый `src/dsp/parameter_registry.h` генерирует enum `Param`, таблицу `kParamSpecs` и `ParameterSnapshot`; JUCE layout строится из той же таблицы.
- `48` ID: `10 CORE_*` + `3 SYS_*` + `35 ADV_*`; `SYS_MIDI_CHANNEL` ровно один.
- `processBlock` один раз за блок заполняет POD из `std::atomic<float>*` и вызывает DSP; без `juce::String`, без аллокаций и мьютексов.
- State сохраняется через `APVTS::copyState()`/`replaceState()`.

### 2.4 `nam_reamp_cli` и калибровка

Исправлен знак калибровки из 1A:

```text
G_in,dB = G_user + (L_DI - L_in,model)
G_out,dB = L_out - L_out,user          # calibrated
G_out,dB = -18.0 - loudness            # normalized
```

- `+12 dBu` DI → модель `+18 dBu` даёт `-6.0 dB`; обратный случай `+6.0 dB`.
- `--strict-calibration` отклоняет fallback и ручной `--gain-db`; `--override-in-dbu` помечается как `calibration_source="override"`.
- Вход: PCM16/24/32 и float32, stereo → `(L+R)/2`; при несовпадении SR — `dsp::ResamplingContainer<double,1,12>` (Lanczos A12) с компенсацией latency.
- Загрузка: `validate_nam_file` → `get_dsp(prewarm=false)` → `SetPrewarmOnReset(false)` → `Reset(modelSR, 4096)` → один `prewarm()`.
- Телеметрия: `ood_fraction`, `peak_in_dbfs`, `dc_offset`, `max_abs_out`, `non_finite_count`, `calibration_fallback`, реальные gain, metadata модели.

### 2.5 NAM baseline selector и метрики

- Сканируются только Amp-only профили (`gear_type="amp"`, без `_trash`, без корневого `_t.nam`).
- Приоритет: непустой `input_level_dbu >= 12`; иначе — зафиксированный fallback с `calibration_fallback=true`.
- IR: Mesa Oversized 4x12 V30, выбран 48 kHz файл `Mesa_OS_4x12_57_m160`, unit-energy нормализация.
- Метрики: Peak/RMS/Crest, Sub-Mud `<120 Hz`, Fizz `>8 kHz`, spectral centroid, SFM, Vassilakis roughness, DC, OOD.
- Физический контроль: 4x oversampled `tanh` waveshaper proxy (не замена NAM).

### 2.6 CMake, Windows и UI

- `CMAKE_CXX_STANDARD 20`, `POSITION_INDEPENDENT_CODE ON`; флаги `-O3 -fno-math-errno -ffp-contract=fast -mfpmath=sse -msse2`, без AVX/AVX2/`-march=native`.
- Cross-build: MinGW-w64 posix, `-static` из toolchain, case-shim, `VST3_AUTO_MANIFEST FALSE`, `POST_BUILD strip --strip-unneeded`.
- Редактор: `960×720`, `setConstrainer(nullptr); setResizable(false,false); setSize(960,720); jassert(!isResizable())`; вшитые `EBGaramond12-Bold` и `UISans-Regular` через `BinaryData`.
- `tenebrae_ui_snapshot` рендерит editor offscreen в PNG и считает `mean/std` по `0..255`.

## 3. Инспекция и метрики

### 3.1 DSP-инварианты

| Гейт | Значение | Файл |
| :--- | :--- | :--- |
| Null Test worst diff | `0.0` (10 файлов) | `plots/validation_iter_1b.json` |
| Silence worst peak | `-1000 dBFS` | там же |
| HIIR ripple `100 Hz–14 kHz` | `1.17379925e-06 dB` | там же |
| HIIR max deviation | `8.47687295e-07 dB` | там же |
| RTF 96 kHz / 4x / block 512 | `0.0065750885` | там же |
| Multi-SR cases | `16/16`, non-finite `0` | там же |
| Hibernation | sleep `3`, wake `3` | там же |

### 3.2 NAM baseline: 4 DI × 3 усилителя

Модели: `5150/6505` — Peavey 5150 Green (fallback, нет `input_level_dbu`); `Diezel` — Herbert MK3 EOB bal (fallback); `Marshall` — **JVM410H OD1 Orange IV** (`input_level_dbu=13`, calibrated input). IR: Mesa OS 4x12, 48 kHz.

| DI | Amp | Peak dBFS | RMS dBFS | Crest dB | Sub-Mud % | Fizz % | Roughness | SFM | OOD |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fast Riff dop F | 5150 | -0.60 | -12.77 | 12.17 | 31.84 | 0.00 | 0.330 | 1.41e-05 | 0 |
| Fast Riff dop F | Diezel | +0.87 | -14.18 | 15.05 | 5.64 | 0.00 | 0.392 | 1.19e-05 | 0 |
| Fast Riff dop F | Marshall | -3.23 | -16.39 | 13.16 | 2.69 | 0.00 | 0.392 | 4.90e-05 | 0 |
| Riff C# | 5150 | -1.24 | -12.79 | 11.55 | 26.00 | 0.00 | 0.346 | 1.31e-05 | 0 |
| Riff C# | Diezel | +1.43 | -15.72 | 17.15 | 2.69 | 0.00 | 0.341 | 1.44e-05 | 0 |
| Riff C# | Marshall | -3.44 | -16.01 | 12.57 | 1.88 | 0.00 | 0.364 | 6.10e-05 | 0 |
| Two Chords | 5150 | -1.62 | -12.98 | 11.36 | 16.91 | 0.00 | 0.370 | 1.10e-05 | 0 |
| Two Chords | Diezel | +0.27 | -14.19 | 14.46 | 3.44 | 0.00 | 0.430 | 1.17e-05 | 0 |
| Two Chords | Marshall | -3.91 | -16.84 | 12.93 | 2.16 | 0.00 | 0.451 | 3.90e-05 | 0 |
| High SOLO | 5150 | -3.50 | -20.09 | 16.60 | 3.20 | 0.01 | 0.288 | 1.05e-05 | 0 |
| High SOLO | Diezel | -0.44 | -17.80 | 17.37 | 0.04 | 0.00 | 0.246 | 1.08e-05 | 0 |
| High SOLO | Marshall | -6.32 | -19.63 | 13.31 | 0.22 | 0.01 | 0.357 | 6.80e-05 | 0 |

Proxy `4x tanh`: Peak `-0.01…+2.32 dBFS`, RMS `-12.48…-8.57 dBFS`, Roughness `0.104…0.507`; используется только как контроль OOD-выбросов.

### 3.3 Отбор моделей и IR

| Семейство | Режим | Профиль | Input dBu | Candidates / with input |
| :--- | :--- | :--- | ---: | ---: |
| 5150/6505 | `fallback_no_input_level` | Peavey 5150 ~ Green | `null` | `8 / 0` |
| Diezel | `fallback_no_input_level` | Diezel Herbert ~ EOB bal | `null` | `16 / 0` |
| Marshall | `calibrated_input` | Marshall JVM410H ~ OD1 Orange IV | `13` | `14 / 4` |
| IR | unit energy | Mesa OS 4x12 V30 ~ 57/m160 | 48 kHz | 10 cabs |

### 3.4 Windows x64 артефакты

| Артефакт | Размер | MD5 | Экспорты |
| :--- | ---: | :--- | :--- |
| `Tenebrae.vst3` | `7 304 682 B` | `02fedd733a5cdf63ca0daca6a2c4b61f` | `GetPluginFactory`, `InitDll`, `ExitDll` |
| `Tenebrae.exe` | `8 514 648 B` | `c3d3c816dd1306769a585861ca1d8a96` | GUI subsystem |

- `objdump -p`: `0` зависимостей `libstdc++-6.dll`, `libgcc_s_*`, `libwinpthread-1.dll`; оба файла `stripped`.
- Deploy: source/dest MD5 совпали; per-user дубль `AppData\Local\Programs\Common\VST3\Tenebrae.vst3` отсутствует.

### 3.5 UI snapshot

| Параметр | Значение |
| :--- | :--- |
| Размер | `960×720`, `resizable=false` |
| Luminance mean / std | `19.291387` / `15.381068` |
| PNG | `plots/ui_snapshot_1b.png`, `31 493 B` |
| Шрифты | `EBGaramond12-Bold`, `UISans-Regular` |
| UTF-8 статус | `TENEBRAE v0.1.0 · Skeleton` |

## 4. Проблемы, аномалии и Edge Cases

1. **Ложный ripple `0.54 dB` на phase-тесте.** Импульс подавался в самом начале файла и попадал под `8 ms` fade-in. Перенос импульса на sample `4096` дал `1.17e-06 dB`; это подтвердило, что гребёнка была артефактом теста, а не HIIR.
2. **NAM: `No config parser registered for architecture: SlimmableContainer`.** Static-регистрации в `container.cpp`/`wavenet/model.cpp` выброшены линкером. Исправлено `-Wl,--whole-archive tenebrae_nam`.
3. **AudioDSPTools-заголовки не самодостаточны.** `LanczosResampler.h` ссылается на `iplug::PI`, `ResamplingContainer.h` — на `DEFAULT_BLOCK_SIZE`; добавлен `src/cli/iplug_pi_shim.h`, CLI собирается с `-fpermissive` только для этого TU.
4. **Неоднозначный `get_dsp`.** `std::string` конвертировался и в `std::filesystem::path`, и в JSON; исправлено явным `std::filesystem::path(opt.model)`.
5. **JUCE `BinaryData` символы.** Файлы `EBGaramond12-Bold.ttf` дают `EBGaramond12Bold_ttf` (без подчёркивания перед цифрой); имена исправлены.
6. **`ValueTree` не конвертируется в `bool`.** State save/restore переведён на `isValid()`.
7. **UI snapshot gate.** Порог `std > 5` считался для `0..1`; luminance переведена в `0..255`, gate зелёный (`15.38`).
8. **Калибровочный fallback.** У 5150 и Diezel нет `input_level_dbu`; вход оставлен `0 dB` и явно помечен `calibration_fallback=true`. Marshall получил профиль JVM410H с `13 dBu` вместо JCM800.
9. **Пики baseline > 0 dBFS.** Unit-energy IR повышает уровень; float WAV не клиппирует, но метрики `+1.43 dBFS` нужно учитывать при сравнении. Решение о дополнительном trim — за Архитектором.
10. **NAM-модели не имеют `output_level_dbu` у Diezel/Marshall.** Baseline использует `normalized` режим (`-18 - loudness`), поэтому уровни сопоставимы.
11. **Hibernation в bypass.** В bypass счётчики не тикают по контракту; гейт проверяет активную ветку.

## 5. Синхронизация SDD и вопросы к Архитектору

- `docs/SPEC.md` — переписан под As-Is 1B: `147` строк, ровно `7` разделов, все path-токены существуют; боевой C++ больше не помечен как отсутствующий.
- `TODO.md` — блок `1B` удалён; открытыми остались `2A…6` и блокеры Заказчика.
- `CHANGELOG.md` — добавлены все выполненные пункты `1B`, обновлены Known Issues (зависимости в `external/`, линейная wet-ветка 1B).
- `docs/iterations/iter_1a/iter_1a_skeleton_and_nam_spec.md` и `iter_1a_report.md` — исправлен знак входной калибровки.
- Отчёт и артефакты: `docs/iterations/iter_1b/iter_1b_report.md`, `plots/validation_iter_1b.json`, `plots/nam_baseline_1b.json`, `plots/ui_snapshot_1b.png`; рендеры — в gitignored `data/iter_1b/`.

**Вопросы Архитектору:**

1. Подтвердить замену Marshall JCM800 на JVM410H OD1 Orange IV ради реального `input_level_dbu=13` — или вернуть JCM800 и принять fallback.
2. Подтвердить эталонный IR `Mesa_OS_4x12_57_m160` среди четырёх Mesa-файлов.
3. Разрешить/запретить дополнительный output trim, чтобы baseline не превышал `0 dBFS` после unit-energy IR.
4. Подтвердить, что `input_level_dbu` для 5150/Diezel останется fallback до обновления профилей Заказчиком.
5. Подтвердить, что `Dead-Control 100%` переносится в `2B`, когда появятся реальные нелинейные узлы (в 1B большинство параметров ещё не влияет на линейный passthrough).
