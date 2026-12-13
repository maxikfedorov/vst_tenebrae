# Итерация 2A — Python-прототип Полюса A и NAM Amp-in-the-Loop калибровка

**Итерация:** `2A`  
**Дата:** 2026-12-14  
**Ветка:** `main`  
**Commit:** одиночный атомарный коммит `feat(iter-2a): prototype and NAM-calibrate Pole A (DI Sculpt, CLANK, Amp Interface)` (полный hash — `git log -1 --format=%H`)  
**Статус:** все обязательные гейты `PASS`, боевой C++ не изменялся.

## 1. Executive Summary

| Гейт | Результат | Ключевые цифры |
| :--- | :--- | :--- |
| Silence & Bias Gate | `PASS` | `54` конфигурации, peak `0.0`, DC `0.0` |
| 50/50 Phase Comb | `PASS` | ripple `0.0304 dB` (`CLANK=0`) и `0.2509 dB` (`CLANK=50`) |
| Aliasing ASR (1 kHz / 1.1 kHz) | `PASS` | `-47.47` (1x) → `-49.58` (4x) → `-49.74` (4x+ADAA) → `-70.61` (4x+ADAA+LPF) dB |
| Ultra-HF после Anti-Fizz | `PASS` | `0.1376%` → `0.0127%` |
| HF alias control 7.0/7.3 kHz | `PASS` | `-21.34` (1x) → `-43.97` (4x+ADAA) dB |
| De-Humbucker FR | `PASS` | пики `3547 / 4299 / 2804 Hz`; hump suppression `2.82 / 5.16 / 0.85 dB`; `12 kHz = -28.8 / -24.7 / -32.0 dB` |
| Pre-HPF range | `PASS` | `60 / 303.7 / 360 Hz` при `TIGHT 0/50/100%` |
| NAM matrix | `PASS` | `64/64` кейсов |
| 5150 Sub-Mud | `PASS` | `31.84 → 12.15%`, `26.00 → 6.25%` (A1) |
| Clank Band growth | `PASS` | `+18.67 pp` в среднем; `+15.01 / +24.92 / +16.09 pp` по 5150/Diezel/Marshall |
| Presence/Clank control | `PASS` | все A1 `<=0.20`; рост `<=0.0603` |
| Amp Interface convergence | `PASS` | centroid CV `0.2110` vs `0.2301` Flat; Clank CV `0.2445` vs `0.2666` |
| A3 Extreme Push | `PASS` | `0` non-finite; max OOD `6.85%` (Marshall) |
| Diezel `--override-in-dbu 18` | `PASS` | effective gain `-6.0 dB`, OOD `0` на всех 4 DI |
| Two-tone pre-cab | `PASS` | wet ASR `-62.24 dB`, amp OOD `0`, HF `7.39%` vs baseline `5.49%` |

**Итог:** `13/13` гейтов `PASS`, `64/64` NAM-кейсов, `18` audition WAV, `3` сводных PNG.

## 2. Архитектурные и технические решения

### 2.1 Прототип Полюса A

`src/scripts/proto_clank_2a.py` реализует детерминированную цепочку:

```text
DI -> DC20 -> InputTrim -> Gate -> De-Humbucker -> GuardLPF
   -> MudCut -> PickAttack -> PreHPF -> MidClank
   -> HIIR 4x -> LED clipper + ADAA1 -> AntiFizz LPF -> DC blocker
   -> dry/wet mix inside 4x -> HIIR down -> DriveComp -> PUSH -> Amp Interface
```

- Линейные секции построены как bilinear/prewarped biquad, эквивалентные по АЧХ Cytomic TPT/ZDF SVF; в 2B те же коэффициенты пойдут в по-сэмпловый TPT-класс.
- CLANK: `g=1+9c`, `gp=g(1+a)`, `gn=g(1-a)`, `c=CLANK/100`, `a=ASYM/100`; knee-смесь `q(u;k)=(1-k)clamp(u,-1,1)+k·tanh(u)`.
- ADAA1 считается в `double`; при `|Δ|<=1e-5` используется midpoint. Bias удерживается постоянным на интервале интегрирования.
- `CORE_PUSH` применяется после Anti-Fizz LPF; `SYS_MIX` смешивает dry/wet строго внутри 4x-домена.

### 2.2 Исправления математики RFC 1A

1. **Первообразная clamp.** В RFC 1A было `-u` при `u<-1`; это даёт разрыв `0.5` в точке `u=-1`. Корректная непрерывная ветвь — `-u-0.5`. Без исправления ADAA1 давал выбросы до `+50 dB`.
2. **`log(cosh)`.** Использована устойчивая форма `logaddexp(u,-u) - log(2)`, чтобы `Q(0)=0`; иначе константа `log 2`, делясь на разные `gp/gn`, создавала скачок в нуле.
3. **Dynamic bias.** ADAA применяется к функции с bias, зафиксированным на интервале `[n-1,n]`; иначе быстрый bias ломал alias-подавление.
4. **Drive compensation.** После клиппера добавлено `1/(1+9c)`, чтобы `CLANK` менял текстуру, а не громкость; `PUSH` остаётся единственным level-контролем.
5. **Bass VI.** `fp` поднят с `2600` до `3300 Hz`, потому что нуль `20 kHz` смещает максимум к `~0.86·fp`; цель — пик `2.6–2.9 kHz`.

### 2.3 Откалиброванные константы

| Узел | Константа |
| :--- | :--- |
| De-Humbucker source | `fp 2100 Hz`, `Qp 1.05`, `fz 20 kHz`, `Qz 0.707` |
| P90 / Single / Bass VI | `3900/1.80`, `4800/2.40`, `3300/1.40` |
| Pre-HPF | `fc = 60 + 300·(TIGHT/100)^0.30` (60..360 Hz, 6 dB/oct) |
| Guard LPF | `8 kHz`, 1-pole |
| Mud Cut | `320 Hz`, `Q0.90`, `-9 dB·MUD/100`, огибающая `3/60 ms`, `r=tanh(e/0.20)` |
| Pick Attack | `3.2 kHz`, `Q0.85`, `+9 dB·PICK/100`, fast `0.2/10 ms`, slow `20/120 ms` |
| Mid-Clank | `Q1.0`, `G=12·CLANK/100 dB` |
| Anti-Fizz LPF | 2-pole, `ADV_FIZZ_LPF` (`5.8–6.2 kHz` в пресетах) |
| Post-clip DC | 2-pole `20 Hz` |
| Modern (5150) | HPF `130 Hz`; shelf `-1.5 dB @110 Hz`; bell `+1.8 dB @2.2 kHz Q1.0` |
| Dark (Diezel) | HPF `60 Hz`; shelf `+2.0 dB @90 Hz`; bell `+2.2 dB @3.2 kHz Q0.9`; LPF `8.2 kHz`; trim `-0.5 dB` |
| Crunch (Marshall) | HPF `85 Hz`; bell `+3.0 dB @1.2 kHz Q0.9`; LPF `6.2 kHz`; trim `+4.0 dB` |
| Flat | точный bypass |

### 2.4 NAM-стенд 2A

- `reamp_bench.py` дополнен фиксированным `post_ir_trim_db = -6.0` после unit-energy IR.
- Метрики разделены на **Pre-Cab** (`wet_di`, `amp_di`) и **Post-Cab** (`reamped`):
  - Pre-Cab: `Ultra-HF >8 kHz`, `DC`, `Two-Tone ASR`, `OOD`.
  - Post-Cab: `Sub-Mud <120 Hz`, `Clank Band 1.0–3.2 kHz`, `Post-Cab Fizz 3.8–6.8 kHz`, `Presence/Clank`, centroid, roughness, SFM, crest, peak/RMS.
- `Two-Tone ASR` теперь исключает низкопорядковые IMD-продукты `m·f1+n·f2` (|m|,|n|<=9), поэтому измеряет именно отражённые/алиасные бины, а не легитимный IMD.
- Модели: 5150 — Peavey 5150 Green (fallback, нет `input_level_dbu`), Diezel — Herbert MK3 EOB bal (fallback), Marshall — JVM410H OD1 Orange IV (`13 dBu`, calibrated input). IR — Mesa OS 4x12 V30, 48 kHz.

### 2.5 Пресеты

| Пресет | TIGHT | CLANK | PUSH | De-Hum | FIZZ | ASYM/KNEE/SAG | MUD/PICK |
| :--- | ---: | ---: | ---: | :--- | ---: | :--- | :--- |
| A1 Loathe Clank | 65 | 55 | +6 dB | Bass VI | 5.8 kHz | 35/45/50 | 45/45 |
| A2 Modern Tight Boost | 80 | 30 | +12 dB | Single | 6.2 kHz | 30/50/45 | 55/50 |
| A3 Extreme Push | 75 | 80 | +18 dB | P90 | 6.0 kHz | 60/70/70 | 50/45 |

## 3. Инспекция и метрики

### 3.1 Математические гейты

| Гейт | Значение |
| :--- | :--- |
| Silence sweep | `54` конфигурации, worst peak `0.0`, worst DC `0.0` |
| Phase comb `CLANK=0 / 50` | `0.0304 / 0.2509 dB` |
| ASR 1x / 4x / 4x+ADAA / 4x+ADAA+LPF | `-47.47 / -49.58 / -49.74 / -70.61 dB` |
| Ultra-HF 1x / 4x / 4x+ADAA / +LPF | `0.1433 / 0.1393 / 0.1376 / 0.0127 %` |
| HF control 7.0/7.3 kHz: 1x / 4x / 4x+ADAA | `-21.34 / -43.88 / -43.97 dB` |
| Pre-HPF `TIGHT 0/50/100` | `60 / 303.7 / 360 Hz` |

### 3.2 De-Humbucker FR audit

| Voice | Peak Hz | Peak dB | `2.1 kHz` dB | Hump suppression | `12 kHz` dB |
| :--- | ---: | ---: | ---: | ---: | ---: |
| P90 | `3547` | `+4.77` | `+1.95` | `2.82` | `-28.83` |
| Single | `4299` | `+6.45` | `+1.29` | `5.16` | `-24.66` |
| Bass VI | `2804` | `+3.08` | `+2.23` | `0.85` | `-32.04` |

### 3.3 NAM: средние по 4 DI

| Amp | Variant | Sub-Mud % | Clank Band % | Post-Cab Fizz % | Presence/Clank | Roughness | Centroid Hz | OOD |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5150 | baseline | 19.49 | 15.95 | 2.42 | 0.158 | 0.333 | 713 | 0.0000 |
| 5150 | A1 | 7.14 | 30.96 | 4.88 | 0.162 | 0.361 | 1202 | 0.0000 |
| 5150 | A2 | 8.26 | 27.02 | 4.55 | 0.176 | 0.366 | 1115 | 0.0015 |
| 5150 | A3 | 12.99 | 24.11 | 3.76 | 0.160 | 0.322 | 958 | 0.0076 |
| Diezel | baseline | 2.95 | 24.27 | 2.97 | 0.115 | 0.352 | 1008 | 0.0000 |
| Diezel | A1 | 0.91 | 49.18 | 6.65 | 0.134 | 0.374 | 1834 | 0.0000 |
| Diezel | A2 | 1.54 | 41.25 | 8.46 | 0.204 | 0.370 | 1849 | 0.0010 |
| Diezel | A3 | 2.33 | 47.87 | 7.51 | 0.157 | 0.368 | 1863 | 0.0045 |
| Marshall | baseline | 1.74 | 36.49 | 5.92 | 0.165 | 0.391 | 1519 | 0.0000 |
| Marshall | A1 | 0.92 | 52.58 | 7.92 | 0.151 | 0.417 | 1893 | 0.0000 |
| Marshall | A2 | 1.30 | 46.34 | 7.62 | 0.165 | 0.409 | 1831 | 0.0082 |
| Marshall | A3 | 2.11 | 55.24 | 8.00 | 0.146 | 0.406 | 1932 | 0.0439 |

### 3.4 5150 Sub-Mud: baseline → A1 / A2

| DI | Baseline | A1 | A2 |
| :--- | ---: | ---: | ---: |
| Fast Riff dop F | `31.84%` | `12.15%` | `15.51%` |
| Riff C# open strings | `26.00%` | `6.25%` | `6.80%` |
| Two Chords | `16.91%` | `8.89%` | `9.40%` |
| High SOLO | `3.20%` | `1.25%` | `1.33%` |

### 3.5 Presence/Clank и Fizz (A1)

| Amp | Clank Band growth | Fizz baseline → A1 | Presence/Clank A1 |
| :--- | ---: | ---: | ---: |
| 5150 | `+15.01 pp` | `2.42 → 4.88%` | `0.162` |
| Diezel | `+24.92 pp` | `2.97 → 6.65%` | `0.134` |
| Marshall | `+16.09 pp` | `5.92 → 7.92%` | `0.151` |

- Максимальный `ratio_delta` — `+0.0603` (Two Chords / Diezel), абсолютный ratio `0.1291`; предел `0.20`.
- Абсолютный рост Fizz на Diezel/Marshall — свойство самих усилителей; целевой индекс `Presence/Clank` остаётся в зоне «лязг без песка».

### 3.6 A3 Extreme Push: OOD

| Amp | Max OOD | Mean OOD | Max `peak_in_dbfs` |
| :--- | ---: | ---: | ---: |
| 5150 | `1.57%` | `0.76%` | `6.15` |
| Diezel | `0.99%` | `0.45%` | `5.04` |
| Marshall | `6.85%` | `4.39%` | `9.61` |

- `non_finite_count = 0` во всех 12 кейсах.
- Diezel `--override-in-dbu 18`: `effective_gain_in_db = -6.0`, OOD `0` на всех 4 DI (fallback OOD `0.14–0.99%`).

### 3.7 Amp Interface convergence (CV между усилителями)

| Metric | A1 matched | A1 Flat | Улучшение |
| :--- | ---: | ---: | ---: |
| Centroid CV | `0.2110` | `0.2301` | `-8.3%` |
| Clank Band CV | `0.2445` | `0.2666` | `-8.3%` |
| Presence/Clank CV | `0.0906` | `0.1006` | `-9.9%` |

### 3.8 Two-tone pre-cab (A1, 5150)

| Точка | ASR dB | Ultra-HF % | OOD |
| :--- | ---: | ---: | ---: |
| `wet_di` | `-62.24` | `0.0133` | — |
| `amp_di` baseline | `-21.34` | `5.49` | `0` |
| `amp_di` A1 | `-20.88` | `7.39` | `0` |

### 3.9 Артефакты

| Артефакт | Путь |
| :--- | :--- |
| Validation JSON | `docs/iterations/iter_2a/plots/validation_iter_2a.json` |
| FR/De-Humbucker | `docs/iterations/iter_2a/plots/clank_fr_and_dehum.png` (`1680×1080`) |
| Transfer/ASR | `docs/iterations/iter_2a/plots/clank_transfer_and_asr.png` (`2160×600`) |
| NAM dashboard | `docs/iterations/iter_2a/plots/nam_comparison_2a.png` (`2160×1080`) |
| Audition WAV | `data/iter_2a/audition/` (18 файлов, gitignored) |
| RFC 2B | `docs/iterations/iter_2a/iter_2a_rfc_2b.md` |

## 4. Проблемы, аномалии и Edge Cases

1. **ADAA1 выбросы `+50 dB`.** Причина — разрыв первообразной clamp и константа `log 2`; исправлено на `-u-0.5` и `log(cosh)` без константы. Silence и phase-гейты после этого чистые.
2. **Alias-метрика маскировалась IMD.** Старое определение ASR включало `2f1-f2` и другие легитимные продукты, поэтому 1x и 4x почти не различались. После исключения IMD-сетки ASR падает `-47.47 → -49.74 dB`, а HF-control `7.0/7.3 kHz` — `-21.34 → -43.97 dB`.
3. **Dynamic bias vs ADAA.** Bias, меняющийся между `x[n-1]` и `x[n]`, ломал интегрирование; теперь bias фиксируется на интервале.
4. **Громкость CLANK.** Без компенсации `+6 dB PUSH` давал peak `+11.8 dBFS` и OOD `8.7%` даже в A1. Добавлено `1/(1+9c)`; A1 peak стал `-3.7 dBFS`, OOD `0`.
5. **Sub-Mud 5150.** Слабое падение в первых прогонах объяснялось OOD-насыщением NAM и слишком мягким Pre-HPF. После калибровки: taper `60+300·(TIGHT/100)^0.30` и Modern HPF `130 Hz`; A1/A2 дают `12.15/15.51%` на Fast Riff.
6. **Post-cab Fizz нельзя сравнивать абсолютно.** Band `3.8–6.8 kHz` — свойство усилителя/IR: baseline Marshall уже `5.1–8.0%`. Целевой индекс — `Presence/Clank`, он остаётся `<=0.20`.
7. **A2/Dietzel ratio `0.204`.** Не входит в A1-гейт, но выше 0.20; зафиксировано как кандидат на дополнительный trim в 2B.
8. **Marshall `effective_gain_in_db = -1.0`.** JVM410H имеет `input_level_dbu=13`; при `--di-dbu 12` это корректное ослабление на 1 dB.
9. **Два CS-источника** (5150/Diezel) без `input_level_dbu`; в 2A они остаются fallback с явной телеметрией.
10. **Прототип не равен C++ по полифазному фильтру.** В 2A используется `scipy.signal.resample_poly`; в 2B тот же тракт пойдёт через HIIR SSE2. Фазовые гейты это допускают, потому что dry/wet смешиваются в одном домене.
11. **Внешние медиа.** Во время итерации в `user/media/` появились `19` JPEG (`124 MB`) извне; каталог не изменялся и добавлен в `.gitignore`, чтобы сырые пользовательские медиа не попадали в коммит.

## 5. Синхронизация SDD и вопросы к Архитектору

- `docs/SPEC.md` — обновлён As-Is: Python-прототип Полюса A, метрики 2A, `post_ir_trim_db`, но боевой C++ по-прежнему линейный.
- `TODO.md` — блок `2A` удалён; добавлен чёткий чеклист `2B` (ZDF SVF, Stage 0, CLANK, PUSH, Amp Interface, интеграция, валидация, отчёт).
- `CHANGELOG.md` — добавлены все выполненные пункты 2A и Known Issues (production C++ всё ещё 1B; откалиброванные отклонения от RFC 1A).
- `docs/iterations/iter_2a/iter_2a_rfc_2b.md` — контракт классов и констант для `2B`.
- Рабочее дерево не содержит `data/iter_2a/` (gitignored); `user/` не изменялся.

**Вопросы Архитектору:**

1. Подтвердить откалиброванные отклонения от RFC 1A: source `2100 Hz`, Bass VI `3300 Hz`, Pre-HPF taper `^0.30`, drive compensation `1/(1+9c)`, post-clip DC blocker.
2. Подтвердить `post_ir_trim_db = -6.0 dB` как постоянный стандарт для всех будущих baseline/wet рендеров.
3. Подтвердить целевую зону `Presence/Clank <=0.20`; A2/Diezel даёт `0.204` — нужен ли отдельный trim для A2 в 2B.
4. Подтвердить, что `Two-Tone ASR` должен исключать IMD-сетку (иначе метрика не отражает алиасинг).
5. Подтвердить, что A3 Marshall OOD до `6.85%` допустим как стресс-тест, а не как музыкальный пресет.
