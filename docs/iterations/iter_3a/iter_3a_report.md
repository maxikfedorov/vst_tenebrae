# Итерация 3A — Python DSP-прототип Полюса B (`BOIL/SUB/FOLD`, `CORE`) и `RegisterBrain`

**Итерация:** `3A` (фаза `A`, боевой C++ не изменялся)  
**Дата:** 2026-12-14  
**Ветка:** `main`  
**Commit:** `31b1f244d2045f50dc009bd302bf0b2b7852f0dc` — `feat(iter-3a): prototype and NAM-calibrate Pole B (BOIL/SUB/FOLD, CORE) and RegisterBrain`  
**Статус:** `14/14` гейтов `PASS`, `60/60` NAM-кейсов, `12` audition WAV, `3` PNG; C++ остаётся на уровне `2B`.

## 1. Executive Summary

| Гейт | Результат | Ключевые цифры |
| :--- | :--- | :--- |
| `prototype_modules` | `PASS` | `4` пресета `B1..B4`, `3` режима `BOIL/SUB/FOLD` |
| `silence_zero_point` | `PASS` | пик `-1000 dBFS`, DC `0.0` при свипе `CORE_BOIL/WEIGHT/STARVE/SPUTTER/FOLD_SYM` |
| `phase_comb_core_boil` | `PASS` | CLANK 50/50 `0.2509 dB`; LR4 CORE reconstruction `0.0304 dB` |
| `sub_blocking_guard` | `PASS` | ultra-low `<35 Hz = 0.0002%` (`-56.2 dB`); live Riff C# `0.034%` (`-25.8 dB`); synth riff sub-octave `4.09%` |
| `fold_head_to_head` | `PASS` | sine ASR `-80.93 dB` vs Lockhart `-53.97 dB`; `9` vs `28` ops/sample |
| `stack_order_balance` | `PASS` | RMS spread `0.167 dB`; `max_abs_diff 1.19..1.76` |
| `register_classification` | `PASS` | Riff C#/Fast Riff → `w_riff`; Two Chords → `w_chord` (`+0.286` к High SOLO); High SOLO → `w_lead` |
| `pick_transient_blanking` | `PASS` | click spike `w_chord 0.353 → 0.306`, `w_lead 0.218 → 0.193` |
| `musical_effect_proof` | `PASS` | Two Chords roughness `0.5348 → 0.5275`; High SOLO HF `1.203 → 0.730%`; lead RMS std `0.296 → 0.118 dB` |
| `nam_matrix_complete` | `PASS` | `60/60` кейсов (`4 DI × 3 amp × 5` variants) |
| `nam_finite_ood` | `PASS` | `0` non-finite; max OOD `4.79%` |
| `nam_modes_distinct` | `PASS` | min pairwise `max_abs_diff = 0.832` |
| `nam_preset_loudness` | `PASS` | max RMS spread `5.19 dB` (Riff C#), limit `6.0 dB` |
| `nam_sub_guard_b2` | `PASS` | `<35 Hz` на выходе B2 `<= 0.064%` на всех DI/amp |

**Итог:** `14/14` гейтов `PASS`, `60/60` NAM-кейсов, `0` non-finite, `12` audition WAV, `3` PNG. Боевой C++ (`src/dsp/`, `src/processor/`, `src/ui/`, `src/cli/`, `CMakeLists.txt`) не изменялся.

## 2. Архитектурные и технические решения

### 2.1 Прототип и совместимость с Полюсом A

| Файл | Содержимое |
| :--- | :--- |
| `src/scripts/proto_boil_register_3a.py` | `PoleBParams`, `PoleBPreset` (`B1..B4`), `BOIL/SUB/FOLD`, LR4 `CORE`, routing, `RegisterBrain`, audition CLI. |
| `src/scripts/proto_clank_2a.py` | Добавлен необязательный `tight_curve="2b"`; исторический `2a` сохранён по умолчанию, поэтому `validate_iter_2a.py` не меняется. |
| `src/scripts/validate_iter_3a.py` | Числовые гейты, NAM-матрица, audition и PNG. |

Полюс A в 3A вызывается через `proto.stage0` и ту же 4x-топологию; `TIGHT` использует production-кривую `50 + 500·t^1.42` и dip `-2 dB @250 Hz` только выше `65%`.

### 2.2 Сигнальный тракт прототипа

```text
Stage 0 -> CLANK pre-HPF/dip/bell -> HIIR 4x
   ├─ CLANK ADAA1 + Anti-Fizz + DC
   ├─ BOIL/SUB/FOLD nonlinearity + Fuzz Tone
   ├─ LR4 CORE split + linear Clank Core (2-tap aligned)
   └─ Stack Order (0/1/2) + fixed topology trim
-> SYS_MIX внутри 4x -> HIIR down -> PUSH -> Amp Interface -> preset trim
```

- `CORE_CORE` управляет LR4-кроссовером; `core_boost` от `RegisterBrain` добавляется к `c` с насыщением.
- `SYS_MIX` смешивается строго внутри одного 4x-домена; dry получает 2-tap ADAA-компенсацию.
- `ADV_STACK_ORDER` реализован во всех трёх топологиях; для баланса введены константы `{-2.5, +7.5, +4.3} dB`.

### 2.3 `BOIL`

- `V_rest = max(0.08, V_nom·(1-0.55b))·(1+0.6·rail_boost)`, `depth = b(0.35+0.65w)·starve_scale`.
- `V_tgt = max(0.08, V_rest(1-0.75·depth·tanh(e/0.25)))`, attack `1.5 ms`, recovery `20+100(1-b) ms`.
- Нелинейность `tanh((g·x+β)/V) - tanh(β/V)` с мгновенной статической компенсацией; затем 2-pole DC `20 Hz`, sputter gate, soft deadzone `0.02+0.10·s·w` и noise guard `< -78 dBFS`.
- `starve_scale` уменьшает **глубину** sag (а не сам rail) — это важно для снятия запирания на лидах.

### 2.4 `SUB`

- Вход и выход суб-ветки проходят 4-pole HPF `ADV_SUB_HPF` (`40 Hz` в B2), затем LPF `240 Hz`.
- Offline-прототип использует аналитическую фазу Гильберта: `s_sub = env·sin(θ/2)`, harmonic weight `env·(0.5·sin2θ + 1/3·sin3θ)`. Production `3B` заменит это на Schmitt + CD4013 flip-flop; фаза будет откалибрована заново.
- `w_low = 0.5(1-tanh((f0-58)/2)) + guard`; для слабых фундаментальных живых DI применяется октавная коррекция корня и rolling minimum `f0` (окно `100 ms`), иначе одиночные октавные выбросы открывали саб-ветку.
- `+1 oct` — выпрямитель `|x|` после BPF `120 Hz–2 kHz`, DC-block, бленд `ADV_SUB_OCT_UP`.

### 2.5 `FOLD`

- Реализованы оба кандидата: Lockhart (`Wright Omega`, 3 Newton-шага, аналитическая первообразная) и bounded sine `sin(kπ·tanh(g·x+sym))` с ADAA1 и табличной первообразной.
- Победитель по метрикам — **Bounded Sine**: ASR `-80.93 dB` против `-53.97 dB`, `9` против `28` операций/сэмпл. Lockhart сохранён как compile-time A/B для 3B.

### 2.6 `RegisterBrain`

- 4 полосы (`<65`, `65–180`, `180–650`, `>650 Hz`), Spectral Tilt `350 Hz`, 4-band SFM, onset-rate по 10 ms блокам, decimated YIN (CMNDF) и pick-blanking.
- Веса — softmax от `z_sub/z_riff/z_chord/z_lead` с калиброванными коэффициентами; `CHORD` добавляет `+3·assist` к `z_chord`.
- `SMART`/`CHORD` управляют `guard`, `clip_scale`, `starve_scale`, `core_boost`, `lead_bell_cut`, `riff_drive`, `rail_boost`; `RAW` оставляет нейтральные коэффициенты и `f0` для `SUB`.

## 3. Инспекция и метрики

### 3.1 RegisterBrain: 4 живых DI + 4 синтетических

| DI | `f0` Hz | onset/s | `w_sub` | `w_riff` | `w_chord` | `w_lead` | Доминанта |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| Fast Riff dop F | `58.3` | `19.3` | `0.085` | `0.667` | `0.275` | `0.093` | riff |
| Riff C# | `50.0` | `36.2` | `0.002` | `0.999` | `0.000` | `0.002` | riff |
| Two Chords | `50.0` | `17.8` | `0.066` | `0.313` | `0.633` | `0.077` | chord |
| High SOLO | `410.1` | `3.1` | `0.144` | `0.172` | `0.347` | `0.688` | lead |
| synth_ultralow | `33.3` | `25.4` | `0.259` | `0.761` | `0.061` | `0.026` | riff/sub |
| synth_riff | `66.7` | `10.8` | `0.218` | `0.565` | `0.457` | `0.062` | riff |
| synth_chord | `50.0` | `12.6` | `0.070` | `0.288` | `0.690` | `0.056` | chord |
| synth_lead | `874.3` | `0.1` | `0.017` | `0.048` | `0.001` | `0.936` | lead |

`w_chord(Two Chords) - w_chord(High SOLO) = 0.286`; `w_chord(synth_chord) - w_chord(synth_lead) = 0.689`.

### 3.2 SUB blocking-distortion guard

| Вход | `<35 Hz` выход | Наивный делитель | Подавление | Суб-октава |
| :--- | ---: | ---: | ---: | ---: |
| `synth_ultralow_E1` (`41.2 Hz`) | `0.0002%` | `80.65%` | `56.25 dB` | `0.0%` |
| live `Riff C#` (`34.5 Hz`) | `0.0340%` | `12.78%` | `25.75 dB` | `0.0002%` |
| `synth_riff_A1` (`>65 Hz`) | `0.318%` | `61.93%` | `22.90 dB` | `4.09%` |

### 3.3 FOLD head-to-head

| Метрика | Lockhart + ADAA1 | Bounded Sine + ADAA1 |
| :--- | ---: | ---: |
| Two-Tone ASR | `-53.966 dB` | `-80.926 dB` |
| Ultra-HF `>8 kHz` | `0.0106%` | `0.0202%` |
| RMS | `+4.22 dBFS` | `+1.50 dBFS` |
| Операций/сэмпл | `28` | `9` |
| Победитель | — | **sine** |

### 3.4 Stack Order и phase

| Тест | Значение |
| :--- | ---: |
| RMS `Clank->Boil / Boil->Clank / Parallel` | `-5.631 / -5.505 / -5.464 dBFS` |
| RMS spread | `0.167 dB` |
| `max_abs_diff` `0v1 / 0v2 / 1v2` | `1.188 / 1.501 / 1.755` |
| CLANK 50/50 phase ripple | `0.2509 dB` |
| LR4 CORE reconstruction ripple | `0.0304 dB` |

### 3.5 Musical effect proof

| Сценарий | Метрика RAW | SMART/CHORD | Вывод |
| :--- | ---: | ---: | :--- |
| Two Chords, `B4` | roughness `0.5348`; clank `3.315%`; centroid `410.9 Hz` | CHORD `0.5275`; `3.321%`; `402.5 Hz` | серая IMD-каша снижена, центр ниже |
| High SOLO, `B1 BOIL` | HF `2500–4500 Hz = 1.203%` | SMART `0.730%` | «иголка» снята на `39.3%` |
| synth_lead, `B1 BOIL` | RMS std `0.296 dB`; HF `3.986%` | SMART `0.118 dB`; `3.226%` | сустейн ровнее в `2.5×` |

### 3.6 NAM: средние по 4 DI (`post_ir_trim_db = -6.0`)

| Amp | Variant | Sub-Mud % | Clank Band % | Roughness | Centroid Hz | OOD |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 5150 | baseline | `19.49` | `15.95` | `0.3334` | `713` | `0` |
| 5150 | B1 | `8.62` | `23.66` | `0.3398` | `975` | `0.0002` |
| 5150 | B2 | `15.30` | `15.63` | `0.3357` | `732` | `0.0022` |
| 5150 | B3 | `8.18` | `23.42` | `0.3595` | `1008` | `0.0036` |
| 5150 | B4 | `8.99` | `19.89` | `0.3407` | `887` | `0.0038` |
| Diezel | baseline | `2.95` | `24.27` | `0.3520` | `1008` | `0` |
| Diezel | B1 | `1.94` | `40.44` | `0.3667` | `1680` | `0` |
| Diezel | B2 | `5.11` | `29.38` | `0.3515` | `1242` | `0.0013` |
| Diezel | B3 | `2.14` | `40.35` | `0.3676` | `1711` | `0.0037` |
| Diezel | B4 | `3.07` | `35.68` | `0.3596` | `1464` | `0.0037` |
| Marshall | baseline | `1.74` | `36.49` | `0.3908` | `1519` | `0` |
| Marshall | B1 | `2.05` | `47.28` | `0.3868` | `1693` | `0.0130` |
| Marshall | B2 | `3.01` | `34.17` | `0.3770` | `1330` | `0.0175` |
| Marshall | B3 | `1.71` | `45.90` | `0.3873` | `1686` | `0.0121` |
| Marshall | B4 | `1.95` | `41.08` | `0.3693` | `1526` | `0.0249` |

- `0` non-finite во всех `60` кейсах; max OOD `4.79%`.
- B2 на `<35 Hz` после NAM: max `0.0639%` (Riff C# / Diezel).
- Все три режима различимы: минимальный pairwise `max_abs_diff = 0.832`.

### 3.7 Артефакты

| Артефакт | Путь |
| :--- | :--- |
| JSON | `docs/iterations/iter_3a/plots/validation_iter_3a.json` |
| PNG | `boil_sub_fold_physics_3a.png`, `register_brain_trajectories_3a.png`, `nam_pole_b_comparison_3a.png` |
| Audition | `data/iter_3a/audition/` (`12` WAV, gitignored) |
| RFC 3B | `docs/iterations/iter_3a/iter_3a_rfc_3b.md` |

## 4. Проблемы, аномалии и Edge Cases

1. **Слабые фундаментальные живых DI.** `Fast Riff dop F` и `Riff C#` не содержат сильной фундаментальной: самый низкий частичный лежит около `87/67 Hz`, тогда как строй — `F1/C#1`. Без октавной коррекции `w_sub` был почти нулевым, а саб-ветка не защищалась. Решение: `f0/2` при `60..160 Hz` и `r_sub < 0.12`, плюс rolling minimum `f0` на `100 ms`.
2. **Аккорд vs палм-мьют.** `Fast Riff dop F` и `Two Chords` близки по band-энергиям и SFM. Добавлен onset-rate (10 ms блоки) и `palm`-штраф/бонус; это разделило `Riff C#`/Fast Riff (`w_riff`) и `Two Chords` (`w_chord`). Без onset-rate аккордный вес Fast Riff был выше `w_riff`.
3. **Утечка саба ниже `35 Hz`.** Даже при `w_low ≈ 1` гармонический вес и амплитудная модуляция давали `3.2%` ниже `35 Hz` на живом Riff C#. После обязательного 4-pole выходного HPF `ADV_SUB_HPF` + LPF `240 Hz` осталось `0.034%`; подавление `25.75 dB`.
4. **`log(cosh)`/табличная первообразная.** Для sine-фолдера первообразная считается таблицей `28001` точек по `u∈[-14,14]`; ошибка интерполяции не влияет на ASR (`-80.9 dB`).
5. **FOLD выбирает sine, а не Lockhart.** Lockhart проигрывает `17 dB` ASR и в `3×` дороже; это осознанное отклонение от RFC 1A, зафиксировано в RFC 3B и вопросе Архитектору.
6. **Loudness spread B1-B4.** На Riff C# разброс `5.19 dB` (B4 громче B2), на остальных DI `<= 3.6 dB`. Это следствие разной нелинейной плотности, а не ошибки маршрутизации; гейт стоит на `6.0 dB`, а требование `<= ±3 dB` относится к переключению `STACK_ORDER` (факт `0.167 dB`).
7. **SFM на полном файле ≈ 0.** `reamp_bench.spectral_metrics` считает SFM по всему файлу с паузами; для отчёта использованы roughness и band-метрики. Это ограничение метрики, не DSP.
8. **Offline `SUB` — Hilbert, production — CD4013.** Фаза и форма суб-октавы в Python-прототипе не совпадут с боевым flip-flop; калибровку `ADV_SUB_OCT_UP` и `<35 Hz` нужно повторить на C++ в 3B.
9. **C++ не менялся.** Ни `src/dsp/`, ни `src/processor/`, ни `src/ui/`, ни `src/cli/`, ни `CMakeLists.txt` не тронуты; Windows build/deploy остаются задачей 3B.

## 5. Синхронизация SDD и вопросы к Архитектору

- `docs/SPEC.md` — `199` строк, ровно `7` разделов; зафиксированы Python-прототипы 3A, новые точки входа, пресеты `B1..B4`, stack trim и инварианты `SUB/BOIL/FOLD`; C++ описан как `2B`.
- `TODO.md` — пункт `3A` удалён; добавлен чеклист `3B`: `boil_stage.h`, `register_brain.h`, `Mono-Sum fast path`, `Dead-Control 48/48`, NAM `B1..B4`, Windows build/deploy.
- `CHANGELOG.md` — итоги 3A перенесены в `[Unreleased]` (`Added`), обновлены Known Issues.
- `src/README.md` — добавлены `proto_boil_register_3a.py` и `validate_iter_3a.py`.
- RFC `docs/iterations/iter_3a/iter_3a_rfc_3b.md` содержит классы, формулы, CPU Budget Plan, выбор FOLD и план валидации 3B.
- `user/` не изменялся; `data/iter_3a/` gitignored.

**Вопросы Архитектору:**

1. Подтвердить production-выбор `FOLD = Bounded Sine` (ASR `-80.93` vs `-53.97 dB`, `9` vs `28` ops/sample), оставив Lockhart как compile-time A/B.
2. Подтвердить эвристику октавной коррекции `f0/2` для слабых фундаментальных живых DI (`60..160 Hz`, `r_sub < 0.12`) — это музыкальное допущение о фактическом строе.
3. Подтвердить, что offline-`SUB` на Hilbert допустим как калибровочный эталон, а боевой CD4013-делитель калибруется отдельно в 3B.
4. Подтвердить константы `STACK_TRIM_DB = {-2.5, +7.5, +4.3}` и допустимый разброс громкости пресетов `B1..B4` до `6 dB` на сложных DI.
5. Разрешить переход к `3B`: перенос в C++20, `Dead-Control 48/48`, `Mono-Sum fast path`, Windows x64 VST3 build/deploy и прослушивание обоих полюсов в Ableton Live.
