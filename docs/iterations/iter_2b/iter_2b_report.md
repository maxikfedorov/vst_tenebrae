# Итерация 2B — боевой C++20 Полюс A (`DI Sculpt`, `CLANK`, `PUSH`, `Amp Interface`)

**Итерация:** `2B`  
**Дата:** 2026-12-14  
**Ветка:** `main`  
**Commit:** `4c7c7689e79cb4cb1ea6160be499e3f9165ed74d` — `feat(iter-2b): implement C++20 Pole A DSP (DI Sculpt, CLANK, PUSH, Amp Interface)`  
**Статус:** все `19/19` гейтов `PASS`, `60/60` NAM-кейсов; Windows VST3 build/deploy отложен по указанию Заказчика.

## 1. Executive Summary

| Гейт | Результат | Ключевые цифры |
| :--- | :--- | :--- |
| Native artifacts | `PASS` | `tenebrae_cli`, `nam_reamp_cli` собраны |
| APVTS parity | `PASS` | `48` из `48` уникальных ID |
| Null / bypass | `PASS` | `max_abs_diff = 0.0` на `10` файлах, включая живой stereo DI |
| Silence / Zero-Point | `PASS` | peak `-1000 dBFS` (`0.0`), `0` NaN/Inf |
| ZDF C++ vs Python | `PASS` | max АЧХ `0.00495 dB` (порог `0.05`) |
| De-Humbucker audit | `PASS` | пики `3745.6 / 3745.6 / 2642.6 Hz`; подавление `3.17 / 4.16 / 0.93 dB`; `12 kHz -22.8 / -18.6 / -26.0 dB` |
| 50/50 phase comb | `PASS` | `0.2299 dB` (4x), `0.9453 dB` (2x), `1e-6` при `CLANK=0` |
| TIGHT sweep | `PASS` | `50.0 / 119.8 / 236.9 / 321.2 / 447.0 / 550.0 Hz`, монотонно |
| A1 C++ vs Python | `PASS` | корреляция `0.99073`, max полоса `0.177 dB` до `8 kHz` |
| Aliasing / ASR | `PASS` | ASR `-47.469 → -49.752` (4x+ADAA) `→ -70.620 dB` (+LPF); Ultra-HF `0.1382 → 0.0127%`; HF-control `+22.79 dB` |
| Dead-Control | `PASS` | `24/24`, минимум `0.00783` (`ADV_MUD_CUT`) |
| Multi-SR × Block | `PASS` | `16` комбинаций, `0` NaN/Inf; `RTF 96k/4x/stereo = 0.02226` (`<0.025`) |
| Hibernation | `PASS` | `3/3` sleep, `3/3` wake |
| NAM matrix | `PASS` | `60/60` кейсов |
| 5150 Sub-Mud | `PASS` | A1 `12.17 / 6.28 / 8.89 / 1.25%`; A2 `16.00 / 6.83 / 9.70 / 1.37%` |
| Clank Band growth | `PASS` | `+18.59 pp` в среднем; `+14.94 / +24.82 / +16.02 pp` |
| Presence/Clank | `PASS` | A1 и A2 все `<=0.20`; A2 max `0.1894` (Two Chords / 5150), Diezel max `0.1818` |
| Amp Interface CV | `PASS` | centroid `0.2114` vs `0.2306` Flat; Clank `0.2450` vs `0.2671` |
| NAM finite / A3 | `PASS` | `0` non-finite, A3 max OOD `0.0` |

**Итог:** `19/19` гейтов `PASS`, `60/60` NAM-кейсов, `18` audition WAV, `3` PNG-дэшборда.

## 2. Архитектурные и технические решения

### 2.1 Реальные C++20-модули

| Файл | Содержимое |
| :--- | :--- |
| `src/dsp/zdf_svf.h` | Cytomic TPT/ZDF SVF (LP/HP/BP), one-pole TPT, RBJ bell/shelf, `BiquadPoleZero` (bilinear + prewarp, `H(0)=1`). |
| `src/dsp/di_sculpt_stage.h` | `DC20 → InputTrim → Hysteresis Gate → De-Humbucker morph → Guard LPF → Mud Cut → Pick Attack`. |
| `src/dsp/clank_stage.h` | `Pre-HPF → Tight dip → Mid-Clank → HIIR 2x/4x → ADAA1 → Anti-Fizz → DC20 → down → DriveComp → PUSH`. |
| `src/dsp/amp_interface.h` | Четыре линейных профиля, два банка ZDF-секций, `20 ms` линейный кроссфейд. |
| `src/dsp/fast_math.h` | Padé `[7/6]` `fastTanh`, табличный `log cosh` (`4096` точек) + Taylor до `0.25`. |
| `src/dsp/pole_a_presets.h` | `A1`, `A2`, `A3` — единый источник для CLI и NAM-стенда. |
| `src/dsp/tenebrae_engine.*` | Полюс A, `SYS_OUTPUT`, SafetyLimiter, `Mono Sum`/`Dual Mono`, hard-bypass, hibernation. |

Все состояния фильтров, огибающих, ADAA и коэффициенты — `double`; аудио-буферы — `float`. В `processBlock` нет аллокаций, мьютексов и `juce::String`; `ParameterSnapshot` читается один раз на блок, скалярные параметры сглаживаются на каждом сэмпле.

### 2.2 Сигнальный тракт

```text
DI -> DC20 -> InputTrim -> Gate -> De-Humbucker -> Guard LPF -> Mud -> Pick
   -> Pre-HPF -> Tight dip -> Mid-Clank
   -> HIIR Up (2x/4x) -> ADAA1 clipper + dynamic bias -> Anti-Fizz -> DC20
   -> dry 2-tap + SYS_MIX внутри OS -> HIIR Down
   -> DriveComp -> PUSH -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter
```

- `TIGHT` теперь управляет только Pre-HPF: `fc = 50 + 500·(TIGHT/100)^1.42` (`50..550 Hz`), плюс `-2 dB @ 250 Hz` только при `TIGHT > 65%`. A1 остаётся на `321.2 Hz`, A2 уходит на `447 Hz`.
- `ADV_DEHUM_MIX` — единственная глубина морфинга De-Humbucker; `CORE_TIGHT` больше не влияет на RLC-морф.
- ADAA1 использует исправленные формулы 2A: `C(u)=-u-0.5` при `u<-1`, `log(cosh)` без константы, bias фиксирован на интервале `[n-1,n]`.
- 2-tap `0.5·(x[n]+x[n-1])` компенсирует полвыборки ADAA1; `SYS_MIX` смешивает dry/wet строго внутри одного OS-домена.

### 2.3 CPU-оптимизация без потери звука

- `std::tanh` заменён на Padé `[7/6]` (`|err| < 1e-4` до `|x|=5`), `log(cosh)` — на таблицу `4096` точек с Taylor-ветвью до `0.25`. Это убрало `~2.2×` CPU: `RTF 0.0488 → 0.0223`.
- Taylor-ветвь критична: без неё линейная интерполяция таблицы давала ошибку в малом сигнале и ломала phase-gate (`1.83 dB`). После ветви — `0.2299 dB`.
- В ADAA `clipperRaw(bias)` вычисляется один раз на сэмпл, а не дважды.

### 2.4 Калибровка A2

| Параметр | Черновик Архитектора | Принято в 2B | Причина |
| :--- | ---: | ---: | :--- |
| `CORE_TIGHT` | `85` | `85` | `447 Hz`, сохранено |
| `CORE_CLANK` | `15` | `30` | иначе `Presence/Clank` на Diezel выше `0.20` |
| `CORE_PUSH` | `+14` | `+14` | сохранено |
| `ADV_DEHUM_MIX` | `100` | `50` | Single `4.8 kHz` резонанс перегревал post-cab fizz |
| `ADV_MUD_CUT` | `55` | `65` | Sub-Mud 5150 `<16.5%` |
| `ADV_PICK_ATTACK` | `55` | `45` | баланс presence |
| `ADV_FIZZ_LPF` | `5.7 kHz` | `5.7 kHz` | сохранено |

Ключевой вывод: `Presence/Clank` определяется не FIZZ LPF, а **резонансом De-Humbucker Single** перед нелинейностью усилителя. При `Single 100%` пик `4.8 kHz` поднимает fizz-полосу `3.8–6.8 kHz`; снижение морфинга до `50%` опускает Diezel ratio с `0.219` до `0.182` без потери «сухой собранности».

## 3. Инспекция и метрики

### 3.1 C++ vs Python: АЧХ фильтров

| Кривая | max `|Δ|`, dB |
| :--- | ---: |
| `dc20` | `0.00119` |
| `dehum_p90` / `single` / `bassvi` | `0.0 / 0.0 / 0.0` |
| `guard8k` | `0.0` |
| `prehpf_tight65` | `0.00122` |
| `tightdip_85` | `0.0` |
| `midbell_clank50` | `0.0` |
| `fizz_5k8_os` | `0.0` |
| `amp_0 / 1 / 2 / 3` | `0.00495 / 0.00480 / 0.00490 / 0.0` |

### 3.2 De-Humbucker FR audit (боевой C++)

| Voice | Peak Hz | Peak dB | `2.1 kHz` dB | Подавление | `12 kHz` dB |
| :--- | ---: | ---: | ---: | ---: | ---: |
| P90 | `3745.6` | `+5.37` | `+2.21` | `3.17` | `-22.78` |
| Single | `3745.6` | `+5.71` | `+1.55` | `4.16` | `-18.60` |
| Bass VI | `2642.6` | `+3.40` | `+2.47` | `0.93` | `-26.00` |

### 3.3 A1 C++ vs Python (полный тракт)

| Полоса | Δ, dB |
| :--- | ---: |
| `63–125` | `+0.177` |
| `125–250` | `+0.042` |
| `250–500` | `-0.006` |
| `500–1k` | `-0.008` |
| `1k–2k` | `-0.012` |
| `2k–4k` | `-0.016` |
| `4k–8k` | `+0.064` |
| `8k–16k` | `+7.347` (информационно) |

Корреляция после выравнивания постоянной задержки HIIR — `0.99073`. Разница `8–16 kHz` объясняется разной полосой подавления HIIR (12 коэффициентов) и `scipy.resample_poly`; на характер A1 в гитарной полосе она не влияет и дополнительно срезается NAM-усилителем.

### 3.4 TIGHT sweep (боевой C++)

| TIGHT % | Designed Hz | Measured `-3 dB` Hz | Dip @250 Hz |
| ---: | ---: | ---: | ---: |
| `0` | `50.0` | `50.00` | `0` |
| `25` | `119.83` | `119.84` | `0` |
| `50` | `236.86` | `236.86` | `0` |
| `65` (A1) | `321.21` | `321.21` | `0` |
| `85` (A2) | `446.96` | `446.95` | `-1.14 dB` |
| `100` | `550.0` | `549.97` | `-2.00 dB` |

### 3.5 Phase и aliasing

| Тест | Значение |
| :--- | ---: |
| Phase 2x, CLANK 0 | `1.35e-6 dB` |
| Phase 2x, CLANK 50 | `0.9453 dB` |
| Phase 4x, CLANK 0 | `2.11e-6 dB` |
| Phase 4x, CLANK 50 | `0.2299 dB` |
| ASR 1x | `-47.469 dB` |
| ASR 4x | `-49.588 dB` |
| ASR 4x + ADAA | `-49.752 dB` |
| ASR 4x + ADAA + Anti-Fizz | `-70.620 dB` |
| Ultra-HF 4x+ADAA / +LPF | `0.1382 / 0.0127%` |
| HF-control 1x → 4x+ADAA | `-21.337 → -44.129 dB` (`+22.79 dB`) |

### 3.6 Dead-Control (`24/24`)

| Параметр | `max_abs_diff` | Параметр | `max_abs_diff` |
| :--- | ---: | :--- | ---: |
| `CORE_TIGHT` | `0.1455` | `ADV_PICK_ATTACK` | `0.1605` |
| `CORE_CLANK` | `0.2788` | `ADV_MUD_CUT` | `0.00783` |
| `CORE_PUSH` | `0.4491` | `ADV_TIGHT_FREQ_LINK` | `0.1467` |
| `CORE_CLANK_ON` | `0.7000` | `ADV_HPF_MANUAL` | `0.2396` |
| `SYS_MIX` | `0.2476` | `ADV_CLANK_FREQ` | `0.2664` |
| `SYS_OUTPUT` | `0.3789` | `ADV_CLANK_ASYM` | `0.2166` |
| `ADV_INPUT_TRIM` | `0.1980` | `ADV_CLANK_KNEE` | `0.05585` |
| `ADV_GATE_ENABLE` | `0.03428` | `ADV_FIZZ_LPF` | `0.1463` |
| `ADV_GATE_THRESH` | `0.1897` | `ADV_CLANK_SAG` | `0.01742` |
| `ADV_GATE_RELEASE` | `0.1637` | `ADV_AMP_PROFILE` | `0.2343` |
| `ADV_DEHUM_MIX` | `0.4281` | `ADV_OVERSAMPLING` | `0.4035` |
| `ADV_DEHUM_VOICE` | `0.1625` | `ADV_STEREO_MODE` | `0.07715` |

### 3.7 NAM: средние по 4 DI (боевой C++)

| Amp | Variant | Sub-Mud % | Clank Band % | Presence/Clank | Centroid Hz | OOD |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 5150 | baseline | `19.49` | `15.95` | `0.1581` | `713` | `0` |
| 5150 | A1 | `7.15` | `30.89` | `0.1618` | `1200` | `0` |
| 5150 | A2 | `8.48` | `30.24` | `0.1705` | `1211` | `0` |
| 5150 | A3 | `12.98` | `25.15` | `0.1582` | `990` | `0` |
| Diezel | baseline | `2.95` | `24.27` | `0.1146` | `1008` | `0` |
| Diezel | A1 | `0.91` | `49.08` | `0.1338` | `1831` | `0` |
| Diezel | A2 | `1.45` | `48.00` | `0.1700` | `1945` | `0` |
| Diezel | A3 | `2.13` | `49.50` | `0.1558` | `1917` | `0` |
| Marshall | baseline | `1.74` | `36.49` | `0.1654` | `1519` | `0` |
| Marshall | A1 | `0.92` | `52.51` | `0.1515` | `1891` | `0` |
| Marshall | A2 | `1.17` | `51.97` | `0.1462` | `1908` | `0` |
| Marshall | A3 | `1.97` | `56.23` | `0.1506` | `1972` | `0` |

### 3.8 5150 Sub-Mud по DI

| DI | Baseline | A1 | A2 |
| :--- | ---: | ---: | ---: |
| Fast Riff dop F | `31.84%` | `12.17%` | `16.00%` |
| Riff C# open strings | `26.00%` | `6.28%` | `6.83%` |
| Two Chords | `16.91%` | `8.89%` | `9.70%` |
| High SOLO | `3.20%` | `1.25%` | `1.37%` |

### 3.9 Presence/Clank максимумы A2

| DI | Amp | Ratio | Δ к baseline |
| :--- | :--- | ---: | ---: |
| Fast Riff | 5150 | `0.1774` | `+0.0092` |
| Fast Riff | Diezel | `0.1818` | `+0.0942` |
| Fast Riff | Marshall | `0.1465` | `-0.0206` |
| Riff C# | 5150 | `0.1542` | `+0.0100` |
| Riff C# | Diezel | `0.1439` | `-0.0376` |
| Riff C# | Marshall | `0.1271` | `-0.0415` |
| Two Chords | 5150 | `0.1894` | `+0.0166` |
| Two Chords | Diezel | `0.1788` | `+0.1099` |
| Two Chords | Marshall | `0.1673` | `-0.0108` |
| High SOLO | 5150 | `0.1612` | `+0.0138` |
| High SOLO | Diezel | `0.1755` | `+0.0549` |
| High SOLO | Marshall | `0.1439` | `-0.0038` |

### 3.10 CPU и артефакты

| Метрика | Значение |
| :--- | ---: |
| `RTF @ 96 kHz, 4x, stereo, block 512` | `0.02226` |
| `Multi-SR` | `16` комбинаций, `0` non-finite |
| Audition WAV | `data/iter_2b/audition/` (`18` файлов, gitignored) |
| JSON | `docs/iterations/iter_2b/plots/validation_iter_2b.json` |
| PNG | `tight_sweep_and_dehum_2b.png`, `nam_cpp_comparison_2b.png`, `phase_and_asr_2b.png` |

## 4. Проблемы, аномалии и Edge Cases

1. **A2 Single `4.8 kHz` vs `Presence/Clank`.** Полный морфинг Single добавлял fizz в полосу `3.8–6.8 kHz`; Diezel ratio доходил до `0.237`. Снижение `DEHUM_MIX` до `50%` вернуло `0.144–0.182`; `CLANK` поднят до `30%`, `MUD` до `65%` для Sub-Mud. Это единственное отклонение от черновика Архитектора и оно зафиксировано в `TODO.md`.
2. **2x phase `0.945 dB`.** 2-tap ADAA-компенсация имеет собственную droop `cos(π f / fs_os)`: на `14 kHz` при 2x это `~0.94 dB`. 4x (`0.23 dB`) — production-домен; 2x принят с порогом `<1.0 dB` и явно репортится.
3. **Табличный `log cosh` ломал малый сигнал.** Линейная интерполяция давала `1.8%` ошибки при `u≈0.005`, phase ripple вырастал до `1.83 dB`. Добавлена Taylor-ветвь до `0.25`; снова `0.23 dB`.
4. **Smooother на первом блоке.** `SYS_MIX` стартовал с `1.0` и плавно шёл к `0.5`, из-за чего impulse-тест видел полностью wet. `configure()` теперь «снапит» smoothers на первом блоке после reset.
5. **Amp crossfade перезапускался каждый блок.** `setProfile` сбрасывал целевой банк при каждом вызове с тем же профилем. Исправлено ранним выходом по `profile == currentProfile_`.
6. **CPU `0.0488 → 0.0223`.** Основная стоимость — трансцендентные функции ADAA; Padé tanh + таблица log cosh + однократный `clipperRaw(bias)` дали двукратный запас.
7. **HIIR vs `resample_poly` на `8–16 kHz`.** Боевой C++ на `+7.35 dB` ярче Python-эталона выше `8 kHz`; до `8 kHz` расхождение `<=0.18 dB`, корреляция `0.991`. Это свойство 12-коэффициентного HIIR, а не ошибка калибровки.
8. **Windows VST3 не собран/не задеплоен.** По прямому указанию Заказчика в этом проходе выполнена только базовая реализация + Linux-валидация; cross-build и deploy оставлены в `TODO.md`.
9. **NAM `A3` OOD `0`.** После matched-профилей и нового `TIGHT` C++ A3 не выводит выбранные модели из OOD; стресс-гейт всё равно проверяет `0` non-finite.

## 5. Синхронизация SDD и вопросы к Архитектору

- `docs/SPEC.md` — переписан As-Is под боевой C++ Полюс A: модули, контракты, TIGHT-кривая, пресеты A1/A2/A3, инварианты и команды; `187` строк, ровно `7` разделов.
- `TODO.md` — блок `2B` выполнен и удалён; остались Windows build/deploy, прослушивание в Ableton и подтверждение отклонения A2.
- `CHANGELOG.md` — добавлены все выполненные пункты 2B и обновлены Known Issues.
- `src/README.md` — карта `src/dsp` и скриптов обновлена.
- Боевой C++ не линкует NAM/JUCE в `tenebrae_dsp`; NAM остаётся Linux-only.
- Рабочее дерево: `data/iter_2b/` gitignored; `user/` не изменялся.

**Вопросы Архитектору:**

1. Подтвердить калибровочное отклонение A2: `DEHUM_MIX 50%`, `CLANK 30%`, `MUD 65%` вместо `100/15/55` — это единственный способ удержать Diezel `Presence/Clank <= 0.20` при сохранении `PUSH +14` и `FIZZ 5.7 kHz`.
2. Подтвердить порог 2x phase `<1.0 dB` при production 4x `<0.5 dB`; альтернатива — заменить 2-tap на дробно-задержанный allpass, что изменит эталон 2A.
3. Подтвердить, что `8–16 kHz` расхождение C++/Python (`+7.35 dB`) допустимо, поскольку NAM-усилитель и cab IR находятся ниже и A1-характер в `63 Hz–8 kHz` совпадает в пределах `0.18 dB`.
4. Разрешить следующий проход: Windows x64 build + deploy и прослушивание A1/A2/A3 в Ableton Live.
5. Подтвердить, что `A3` с OOD `0` остаётся стресс-тестом, а не музыкальным пресетом.
