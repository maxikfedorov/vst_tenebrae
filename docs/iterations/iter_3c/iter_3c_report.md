# Итерация 3C — единый HIIR 4x домен, сглаженный Полюс B и Windows VST3 `v0.3.5`

**Итерация:** `3C`  
**Дата:** 2026-12-14  
**Ветка:** `main`  
**Commit:** `ae02aeb66fafdf1b541be0d038e70b38eb83e45d` — `perf(iter-3c): unify single 4x HIIR domain, add PolyBLEP SUB, fuzz-sine tone smoothing, transient ducking and glue`  
**Статус:** `18/18` гейтов `PASS`; единый HIIR 4x домен; Windows x64 VST3/Standalone собраны и задеплоены.

## 1. Executive Summary

| Гейт | Результат | Ключевые цифры |
| :--- | :--- | :--- |
| Native artifacts | `PASS` | `tenebrae_cli`, `nam_reamp_cli` |
| Null / bypass | `PASS` | `max_abs_diff = 0.0` на `10` файлах |
| Single-HIIR phase comb | `PASS` | A1 `0.0015 dB`; B1 linear `0.056 dB`; B1 50 % `0.000 dB`; B1b stack `0.000 dB` |
| BOIL/SUB/FOLD physics | `PASS` | silence `-1000 dBFS`; `SUB <35 Hz = 0.000027 %`; FOLD ASR `-69.04 dB`; Ultra-HF `0.0000066 %` |
| SUB guard C++ | `PASS` | Fast Riff / Riff C# `<35 Hz < 0.5 %`; synth sub-octave `>2 %` |
| Pole B vs A1 | `PASS` | B1 crest `17.45 → 11.57 dB`; B2 centroid `693 → 203 Hz`; B3 crest `9.19 dB` |
| RegisterBrain C++ | `PASS` | `w_riff`, `w_chord`, `w_lead` доминируют в своих регистрах |
| Pick blanking | `PASS` | `Δw_chord = 0.0`, `w_lead <= 0.080` |
| Transient ducking + glue | `PASS` | early dip `0.39 dB`, late delta `0.20 dB`, glue diff `0.034` |
| Stack order | `PASS` | RMS spread `0.033 dB`, `max_abs_diff = 0.90` |
| Dead-Control `48/48` | `PASS` | `46/46` аудио + MIDI + latch |
| Multi-SR + CPU | `PASS` | `25` комбинаций, `0` NaN/Inf; `RTF 0.0230` Mono Sum, `0.0435` Dual Mono |
| Hibernation | `PASS` | `3/3`, speedup `85.9×` |
| NAM matrix | `PASS` | `104` кейса (`4 DI × 3 amp × 7` + `4 DI × JCM800 × 5`) |
| NAM finite/OOD | `PASS` | `0` non-finite, max OOD `0.0` |
| NAM SUB B2 | `PASS` | `<35 Hz <= 0.0231 %` (Diezel / Riff C#) |
| NAM modes distinct | `PASS` | pairwise diff `>0.8` |
| NAM B3 no sand | `PASS` | `Presence/Clank <= 0.22`, centroid `1748 / 1665 / 1356 Hz` |

**Итог:** `18/18` гейтов `PASS`, `104` NAM-кейса, `50` audition WAV, `3` PNG. Windows-артефакты `v0.3.5` задеплоены.

## 2. Архитектурные и технические решения

### 2.1 Единый HIIR-домен

| Файл | Содержимое |
| :--- | :--- |
| `src/dsp/hiir_domain.h` | Один общий OS-буфер и один общий down-sampler на канал; до трёх предварительно отфильтрованных входов (`dry`, `CLANK`, `BOIL`). |
| `src/dsp/clank_stage.h` | Base-rate Pre-HPF/dip/bell; OS ADAA1 clipper + Anti-Fizz; bias обновляется каждые `8` OS-сэмплов. |
| `src/dsp/boil_stage.h` | Base-rate Pre-HPF/LR4 `CORE`; OS ADAA1 pinch, `SUB` PolyBLEP-делитель, `FOLD` conditioning; base-rate starve/sputter/tone. |
| `src/dsp/tenebrae_engine.*` | Stack routing, Transient Ducking, Shared Glue и `SYS_MIX` внутри общего OS-буфера; один down-sampler. |

- Линейные предфильтры полюсов остаются на базовой частоте: в OS-домен входят только алиасинг-критичные нелинейности и общий микс. Это дало `RTF 0.0230` при полном `4x` без 2x-хака.
- `SYS_MIX` выполняется один раз: `(1-m)·dry_aligned + m·wet`, где `dry_aligned` прошёл `k`-кратную 2-tap ADAA-компенсацию (`k` = число последовательных ADAA1).
- `B1b`/`B4` больше не сбрасываются на `2x`; все пресеты работают на полном `4x`.

### 2.2 Полюс B

- `BOIL`: первый pinch переведён на ADAA1 (`F1 = log(cosh)` в `double` + DC-блокер `28 Hz`); starve/rail/sputter — feed-forward и считаются на базовой частоте.
- `SUB`: детекторный Pre-LPF `370 Hz`, адаптивный гистерезис `max(0.008, 0.25·env)`, 2-точечный PolyBLEP на фронтах CD4013, 4-полюсный `ADV_SUB_HPF`.
- `FOLD`: предфолдовый LPF `2 kHz` (24 dB/oct), `k = 1.2 + 2.2·w`, сглаживающий tone ceiling `4.6 kHz`; ADAA1 сохранён.
- Transient Ducking: fast `0.5/8 ms` vs slow `15/60 ms`, просадка `BOIL` до `-4..-6 dB` на `12–18 ms`; Shared Glue — асимметричный ADAA1 `+2.5 dB` после суммы полюсов.
- Stack trims пересчитаны под новую архитектуру: `-0.5 / +2.2 / +0.9 dB`; spread `0.033 dB`.

### 2.3 CPU

- `-march=x86-64-v3` (AVX2/FMA) обязателен для обеих платформ; это зафиксировано как вопрос Архитектору.
- Итог: `RTF @ 96 kHz, full 4x, Mono Sum = 0.0230` (порог `< 0.025`); `Dual Mono = 0.0435` (порог `< 0.06`).

## 3. Инспекция и метрики

### 3.1 3B vs 3C

| Метрика | 3B | 3C |
| :--- | ---: | ---: |
| CPU `RTF @ 96 kHz, Mono Sum` | `0.0239` (`B1b` 2x) | `0.0230` (full 4x) |
| CPU `Dual Mono` | `0.0458` | `0.0435` |
| A/B `SYS_MIX 50/50` ripple | `0.2509 dB` (CLANK) | `0.0015 dB` A1 / `0.000 dB` B1b |
| FOLD Two-Tone ASR | `-42.99 dB` | `-69.04 dB` |
| FOLD Ultra-HF `>8 kHz` | `0.355 %` | `0.0000066 %` |
| `B3` centroid (DI) | `1942 Hz` | `644 Hz` |

### 3.2 Pole B vs A1 (`Fast Riff dop F`)

| Пресет | Crest dB | Centroid Hz | RMS dBFS |
| :--- | ---: | ---: | ---: |
| A1 | `17.45` | `693` | `-20.83` |
| B1 pure BOIL | `11.57` | `447` | `-16.86` |
| B2 SUB wall | `17.35` | `203` | `-19.95` |
| B3 FOLD | `9.19` | `644` | `-9.29` |

### 3.3 RegisterBrain и ducking

| DI | `w_sub` | `w_riff` | `w_chord` | `w_lead` | `f0` Hz |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Fast Riff dop F | `0.197` | `0.540` | `0.397` | `0.156` | `37.2` |
| Riff C# | `0.094` | `0.951` | `0.044` | `0.034` | `35.7` |
| Two Chords | `0.198` | `0.305` | `0.606` | `0.127` | `35.3` |
| High SOLO | `0.222` | `0.220` | `0.228` | `0.526` | `84.4` |

`duck-glue-test`: early dip `0.39 dB`, late delta `0.20 dB`, glue `max_abs_diff = 0.034`; BOIL возвращается к полной плотности после `~15 ms`.

### 3.4 NAM: `3B vs 3C` и `JCM800 2203`

| Amp | Variant | Sub-Mud % | Clank % | Rough | Centroid Hz | OOD |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 5150_6505 | baseline | 19.49 | 15.95 | 0.3334 | 713 | 0.000 |
| 5150_6505 | A1 | 7.15 | 30.80 | 0.3613 | 1197 | 0.000 |
| 5150_6505 | B1 | 16.64 | 12.64 | 0.3403 | 653 | 0.000 |
| 5150_6505 | B1b | 16.06 | 12.01 | 0.3354 | 637 | 0.000 |
| 5150_6505 | B2 | 15.80 | 10.62 | 0.2408 | 491 | 0.000 |
| 5150_6505 | B3 | 12.28 | 23.93 | 0.3725 | 1028 | 0.000 |
| 5150_6505 | B4 | 15.71 | 10.96 | 0.3345 | 611 | 0.000 |
| Diezel | baseline | 2.95 | 24.27 | 0.3520 | 1008 | 0.000 |
| Diezel | A1 | 0.90 | 49.05 | 0.3744 | 1824 | 0.000 |
| Diezel | B1 | 4.88 | 20.05 | 0.3932 | 968 | 0.000 |
| Diezel | B1b | 4.82 | 19.19 | 0.3817 | 919 | 0.000 |
| Diezel | B2 | 9.15 | 16.43 | 0.2420 | 577 | 0.000 |
| Diezel | B3 | 1.81 | 40.90 | 0.4225 | 1748 | 0.000 |
| Diezel | B4 | 5.02 | 18.11 | 0.3882 | 869 | 0.000 |
| Marshall | baseline | 1.74 | 36.49 | 0.3908 | 1519 | 0.000 |
| Marshall | A1 | 0.92 | 52.43 | 0.4164 | 1888 | 0.000 |
| Marshall | B1 | 5.00 | 22.52 | 0.3689 | 1014 | 0.000 |
| Marshall | B1b | 4.48 | 23.02 | 0.3783 | 1002 | 0.000 |
| Marshall | B2 | 5.96 | 20.48 | 0.2912 | 824 | 0.000 |
| Marshall | B3 | 2.48 | 43.89 | 0.4378 | 1665 | 0.000 |
| Marshall | B4 | 4.35 | 20.26 | 0.4130 | 931 | 0.000 |
| JCM800 | baseline | 2.25 | 28.92 | 0.3717 | 1086 | 0.000 |
| JCM800 | B1 | 5.54 | 22.65 | 0.4156 | 874 | 0.000 |
| JCM800 | B1b | 7.50 | 18.93 | 0.3905 | 792 | 0.000 |
| JCM800 | B2 | 7.30 | 18.91 | 0.2528 | 573 | 0.000 |
| JCM800 | B3 | 3.53 | 39.77 | 0.4370 | 1356 | 0.000 |

- `0` non-finite; `0` OOD; B2 `<35 Hz` max `0.0231 %` (Diezel / Riff C#).
- B3 post-cab `Presence/Clank <= 0.22`; centroid `1000–1850 Hz` на Diezel/Marshall/JCM800.
- JCM800 2203 — диагностический кранч-профиль (fallback без `input_level_dbu`).

### 3.5 CPU, audition, артефакты

| Метрика | Значение |
| :--- | ---: |
| `RTF @ 96 kHz, full 4x, Mono Sum` | `0.0230` |
| `RTF @ 96 kHz, Dual Mono` | `0.0435` |
| Hibernation speedup | `85.9×` |
| Audition WAV | `data/iter_3c/audition/` (`50`, gitignored) |
| JSON | `docs/iterations/iter_3c/plots/validation_iter_3c.json` |
| PNG | `single_hiir_phase_and_asr_3c.png`, `fuzz_sine_and_ducking_3c.png`, `nam_3b_vs_3c_and_jcm800.png` |

### 3.6 Windows x64

| Проверка | Значение |
| :--- | :--- |
| `Tenebrae_VST3` / `Tenebrae_Standalone` | собраны: `7.3 MB` / `8.5 MB`, stripped |
| MinGW DLL | `0` (`libstdc++`, `libgcc_s`, `libwinpthread` отсутствуют) |
| Экспорты | `GetPluginFactory`, `InitDll`, `ExitDll` |
| MD5 VST3 | `38c2e17832f620949f9632ba104b9c32` |
| Деплой | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, MD5 совпал, per-user дубль отсутствует |

## 4. Проблемы, аномалии и Edge Cases

1. **Полный 4x дорог.** Два независимых 4x-домена в 3B давали `0.038`; перенос всех линейных фильтров в OS дал `0.064`. Решение: линейные предфильтры полюсов и starve/tone/DC остались на базовой частоте, в OS работают только ADAA-нелинейности, routing, ducking, glue и `SYS_MIX`. Итог `0.0228`.
2. **`-march=x86-64-v3`.** Без AVX2/FMA полный 4x не укладывается в `<0.025` (`0.029`). Требование зафиксировано в `TODO.md` и `SPEC.md`.
3. **ADAA первого pinch.** `log(cosh)` в `double` + DC `28 Hz` убрали «стеклянный» песок при `g_pre` до `55`, сохранив starvation-дыхание.
4. **SUB-трекинг.** Детекторный Pre-LPF `370 Hz` + адаптивный гистерезис + PolyBLEP убрали срыв триггера от струнного лязга; `<35 Hz` = `0.000027 %`.
5. **FOLD-песок.** Предфолдовый LPF `2 kHz`, ceiling `4.6 kHz` и затемнённый `B3` (`tone 1400`, `fizz 2400`, `weight 40`) снизили ASR с `-42.99` до `-69.04 dB`, Ultra-HF с `0.355` до `0.0000066 %`.
6. **Stack trims.** После смены архитектуры старые `-0.5/+1.2/+3.9` дали spread `3.96 dB`; новые `-0.5/+2.2/+0.9` дают `0.033 dB`.
7. **Ducking в Parallel.** Просадка применяется только к ветке `BOIL` внутри `Parallel`; в serial-топологиях BOIL является частью основного тракта, поэтому дакинг не применяется.
8. **Legacy `ClankStage::process`.** Оставлен только для offline-проб `--aliasing-test`; production-путь идёт через `processBase`/`processOs` единого домена.

## 5. Синхронизация SDD и вопросы к Архитектору

- `docs/SPEC.md` — `225` строк, ровно `7` разделов; описан единый HIIR `v0.3.5`, Transient Ducking, Shared Glue и все `48` параметров.
- `TODO.md` — открытые `4A -> 6`, блокеры Заказчика и новый вопрос об AVX2.
- `CHANGELOG.md` — итоги `3C` в `[Unreleased]`.
- `CMakeLists.txt` / `plugin_editor.*` — версия `0.3.5`.
- `user/` не изменялся; `data/iter_3c/` gitignored.

**Вопросы Архитектору:**

1. Подтвердить минимальное CPU-требование AVX2 (`-march=x86-64-v3`) для Windows/Linux сборок `v0.3.5`.
2. Подтвердить новый stack trim `Parallel +0.9 dB` (было `+3.9 dB`) после прослушивания `B1b`/`B4`.
3. Подтвердить глубину Transient Ducking (`-4..-6 dB`, `12–18 ms`) и Shared Glue `+2.5 dB` на живом DI.
4. Подтвердить `FOLD` ASR `-69.04 dB`, затемнённый `B3` (`tone 1400`, `fizz 2400`) и ceiling `4.6 kHz`.
5. Разрешить переход к `4A`: боевой UI, ассеты, пресеты и живое прослушивание обоих полюсов в Ableton Live.
