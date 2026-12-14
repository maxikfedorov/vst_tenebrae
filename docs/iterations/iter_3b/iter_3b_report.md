# Итерация 3B — боевой C++20 Полюс B, `RegisterBrain`, `Mono-Sum` fast path и Windows VST3

**Итерация:** `3B`  
**Дата:** 2026-12-14  
**Ветка:** `main`  
**Commit:** `ccb09e365f2e2667fdf6fca5e50fd47a7bf8b574` — `feat(iter-3b): implement full C++20 Pole B synth-fuzz, RegisterBrain, Mono-Sum fast path and deploy Windows VST3`  
**Статус:** `16/16` гейтов `PASS`, `84/84` NAM-кейса, `48/48` Dead-Control; Windows x64 VST3/Standalone собраны и задеплоены.

## 1. Executive Summary

| Гейт | Результат | Ключевые цифры |
| :--- | :--- | :--- |
| Native artifacts | `PASS` | `tenebrae_cli`, `nam_reamp_cli` |
| Null / bypass | `PASS` | `max_abs_diff = 0.0` на `10` файлах |
| Phase comb | `PASS` | CLANK 4x `0.2509 dB` |
| BOIL/SUB/FOLD physics | `PASS` | silence `-1000 dBFS`; `SUB <35 Hz = 0.000012%`; FOLD ASR `-42.99 dB` |
| SUB guard C++ | `PASS` | Fast Riff `0.00016%`, Riff C# `0.00084%`; synth sub `3.96%` |
| Pole B vs A1 | `PASS` | B1 crest `17.55 → 15.21 dB`; B2 centroid `698 → 258 Hz`; B3 crest `10.49 dB`; pairwise diff `1.12..1.76` |
| RegisterBrain C++ | `PASS` | Fast/Riff → `w_riff`; Two Chords `w_chord` (`+0.394` к High SOLO); High SOLO → `w_lead` |
| Pick blanking | `PASS` | `Δw_chord = 0.0`, `w_lead <= 0.080` |
| Stack order | `PASS` | RMS spread `0.196 dB`, `max_abs_diff = 0.642` |
| Dead-Control `48/48` | `PASS` | `46/46` аудио + MIDI + latch |
| Multi-SR + CPU | `PASS` | `25` комбинаций, `0` NaN/Inf; `RTF 0.02385` Mono Sum, `0.0458` Dual Mono |
| Hibernation | `PASS` | `3/3`, speedup `84.2×` |
| NAM matrix | `PASS` | `84/84` кейсов (`4 DI × 3 amp × 7 variants`) |
| NAM finite/OOD | `PASS` | `0` non-finite, max OOD `0.0` |
| NAM SUB B2 | `PASS` | `<35 Hz <= 0.0204%` |
| NAM modes distinct | `PASS` | pairwise diff `>0.8` |

**Итог:** `16/16` гейтов `PASS`, `84/84` NAM-кейса, `34` audition WAV, `3` PNG. Windows-артефакты `v0.3.0` задеплоены.

## 2. Архитектурные и технические решения

### 2.1 Новые C++-модули

| Файл | Содержимое |
| :--- | :--- |
| `src/dsp/boil_stage.h` | `BOIL`: `g_pre=4..55`, pinch/duty shift, 2-каскадный starve с rail `>=0.06`, sag `2–6 ms`, sputter gate, soft deadzone. `SUB`: Schmitt + CD4013 flip-flop, resonant LPF `170–260 Hz`, harmonic weight, `+1 oct` rectifier, 4-pole `ADV_SUB_HPF`. `FOLD`: `sin(kπ·tanh(g·x+sym))`, `k=1.2+3w`, `g=1.5+10.5b`, ADAA1 + табличная первообразная. LR4 `CORE` + 2-tap align. |
| `src/dsp/register_brain.h` | 4 полосы, Tilt `350 Hz`, SFM, onset-rate, decimated YIN, октавная коррекция `f0/2`, rolling-min `100 ms`, softmax, CHORD boost, pick blanking, `RegisterControls`, `alignas(64)` атомики телеметрии. |
| `src/dsp/tenebrae_engine.*` | Оба полюса, три `STACK_ORDER`, глобальный `SYS_MIX` для BOIL, `Mono Sum` fast path, hibernation, hard-bypass. |
| `src/dsp/pole_a_presets.h` | `A1..A3`, `B1`, `B1b`, `B2`, `B3`, `B4`. |

### 2.2 Тракт

```text
Stage 0 -> RegisterBrain sidechain (0 latency)
        -> CLANK (4x) -> BOIL (4x/2x) / CORE / Stack Routing
        -> SYS_MIX -> PUSH -> Amp Interface -> SYS_OUTPUT -> SafetyLimiter
```

- `Mono Sum` обрабатывает ровно один канал и копирует `L=R`; `Dual Mono` — два независимых экземпляра.
- Pure BOIL/SUB остаются на `4x`; FOLD — `4x`; сдвоенные BOIL-пресеты (`B1b`, `B4`) используют `2x` fast path, чтобы уложиться в CPU-бюджет без второго полноценного 4x-домена.
- `ADV_STACK_ORDER`: `Clank->Boil -0.5 dB`, `Boil->Clank +1.2 dB`, `Parallel +3.9 dB`.
- `ADV_BOIL_LATCH` обрабатывается processor/CLI как momentary-состояние, в аудио-ядро не входит.

### 2.3 Усиленный синт-фузз

- `BOIL` получает полнотелый Stage-0 сигнал с пре-фузз HPF `55–85 Hz` (не `320–450 Hz`), поэтому фундаментал реально расплющивается.
- `CORE_BOIL/WEIGHT` задают `g_pre` до `+35 dB` и скважность pinch-каскада; rail проседает до `0.06`.
- `SUB` на `CORE_WEIGHT >= 60%` становится главным слоем: resonant LPF превращает flip-flop в массивную синусоидальную октаву, `ADV_SUB_OCT_UP` добавляет выпрямитель.
- `FOLD` делает `3–4` реальные складки, ADAA1 держит цифровой мусор под контролем.

### 2.4 RegisterBrain

- Быстрый контур: 4 полосы `20–65/65–180/180–650/650–4000 Hz`, Tilt `350 Hz`, SFM, onset-rate по `10 ms`.
- Медленный контур: anti-alias LPF, децимация до ~`6 kHz`, окно `30 ms`, hop `8 ms`, YIN каждые `32 ms`.
- Октавная коррекция: `f0/2` при `60–160 Hz` и `r_sub < 0.12`; rolling-min `f0` `100 ms`.
- `RAW` нейтрален, но `f0` продолжает поставляться для `SUB`.

## 3. Инспекция и метрики

### 3.1 Pole B vs A1 (`Fast Riff dop F`)

| Пресет | Crest dB | Centroid Hz | RMS dBFS | `max_abs_diff` vs A1 |
| :--- | ---: | ---: | ---: | ---: |
| A1 | `17.55` | `698` | `-20.70` | — |
| B1 pure BOIL | `15.21` | `735` | `-16.32` | `1.335` |
| B2 SUB wall | `19.18` | `258` | `-19.28` | `1.593` |
| B3 FOLD perc | `10.49` | `1942` | `-12.17` | `1.214` |

### 3.2 RegisterBrain: боевой C++

| DI | `w_sub` | `w_riff` | `w_chord` | `w_lead` | `f0` Hz | onset/s |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fast Riff dop F | `0.197` | `0.540` | `0.397` | `0.156` | `37.2` | `12.3` |
| Riff C# | `0.094` | `0.951` | `0.044` | `0.034` | `35.7` | `22.9` |
| Two Chords | `0.198` | `0.305` | `0.606` | `0.127` | `35.3` | `5.8` |
| High SOLO | `0.222` | `0.220` | `0.228` | `0.525` | `84.4` | `3.4` |
| synth_chord | `0.165` | `0.260` | `0.664` | `0.060` | `36.5` | `4.0` |
| synth_lead | `0.018` | `0.046` | `0.009` | `0.939` | `197.3` | `0.5` |

### 3.3 SUB guard и FOLD

| Тест | Значение |
| :--- | ---: |
| B2 Fast Riff `<35 Hz` | `0.00016%` |
| B2 Riff C# `<35 Hz` | `0.00084%` |
| B2 synth sub-octave `30–60 Hz` | `3.96%` |
| FOLD Two-Tone ASR | `-42.99 dB` |
| FOLD Ultra-HF `>8 kHz` | `0.355%` |
| Silence sweep BOIL/SUB/FOLD | `-1000 dBFS` |

### 3.4 Dead-Control `48/48`

`46/46` аудио-параметров дают `max_abs_diff > 1e-4`; `ADV_BOIL_LATCH` проверен stateful-тестом, `SYS_MIDI_CHANNEL` — контрактом CC-маршрутизации.

### 3.5 NAM: средние по 4 DI (`post_ir_trim_db = -6.0`)

| Amp | Variant | Sub-Mud % | Clank Band % | Roughness | Centroid Hz | OOD |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 5150 | baseline | `19.49` | `15.95` | `0.3334` | `713` | `0` |
| 5150 | A1 | `7.15` | `30.89` | `0.3613` | `1200` | `0` |
| 5150 | B1 | `14.62` | `13.93` | `0.3305` | `692` | `0` |
| 5150 | B1b | `13.82` | `18.80` | `0.3110` | `810` | `0` |
| 5150 | B2 | `14.62` | `14.08` | `0.2485` | `592` | `0` |
| 5150 | B3 | `3.75` | `46.16` | `0.3403` | `1990` | `0` |
| 5150 | B4 | `15.20` | `13.48` | `0.3165` | `684` | `0` |
| Diezel | A1 | `0.91` | `49.08` | `0.3741` | `1831` | `0` |
| Diezel | B1 | `4.32` | `25.72` | `0.3604` | `1267` | `0` |
| Diezel | B2 | `8.47` | `23.92` | `0.2502` | `797` | `0` |
| Diezel | B3 | `0.51` | `47.29` | `0.4564` | `2911` | `0` |
| Marshall | A1 | `0.92` | `52.51` | `0.4163` | `1891` | `0` |
| Marshall | B1 | `4.06` | `27.65` | `0.3431` | `1126` | `0` |
| Marshall | B2 | `5.13` | `28.21` | `0.2917` | `1051` | `0` |
| Marshall | B3 | `0.74` | `55.54` | `0.4511` | `2525` | `0` |

- `0` non-finite, max OOD `0.0`.
- B2 `<35 Hz` после NAM: max `0.0204%` (Riff C# / Diezel).
- Modes distinct: минимальный pairwise `max_abs_diff > 0.8`.

### 3.6 CPU, audition, артефакты

| Метрика | Значение |
| :--- | ---: |
| `RTF @ 96 kHz, Mono Sum, both poles + Brain` | `0.02385` |
| `RTF @ 96 kHz, Dual Mono` | `0.04578` |
| Hibernation speedup | `84.2×` |
| Audition WAV | `data/iter_3b/audition/` (`34`, gitignored) |
| JSON | `docs/iterations/iter_3b/plots/validation_iter_3b.json` |
| PNG | `pole_b_crushing_and_sub_3b.png`, `register_brain_cpp_3b.png`, `nam_full_engine_3b.png` |

### 3.7 Windows x64

| Проверка | Значение |
| :--- | :--- |
| `Tenebrae_VST3` / `Tenebrae_Standalone` | собраны: `7.1 MB` / `8.3 MB`, stripped |
| MinGW DLL | `0` (`libstdc++`, `libgcc_s`, `libwinpthread` отсутствуют) |
| Экспорты | `GetPluginFactory`, `InitDll`, `ExitDll` |
| MD5 VST3 | `d7ca1afa724a37ed17ae64f8fd6f09bc` |
| Деплой | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, MD5 совпал, per-user дубль отсутствует |

## 4. Проблемы, аномалии и Edge Cases

1. **Два 4x-домена дороги.** Полюс A+B с двумя независимыми HIIR не укладывались в `0.025` (факт `0.038` при 4x). Сдвоенные BOIL-пресеты (`B1b`, `B4`) переведены на `2x` fast path; pure BOIL/SUB и FOLD остаются `4x`. Итог `0.02385`. Единый HIIR-домен — оптимизация следующего прохода.
2. **`BOIL` был слишком «робким».** Добавлены `g_pre` до `+35 dB`, двухкаскадный pinch/starve, rail до `0.06`, deadzone и post-LPF `Q 0.85..1.15`; B1 crest снизился на `2.34 dB`, RMS вырос на `4.4 dB`.
3. **`SUB` был шёпотом.** CD4013-делитель с resonant LPF `170–260 Hz`, harmonic weight и `+1 oct`; B2 центроид `258 Hz` против `698 Hz` у A1.
4. **FOLD ASR `-42.99 dB`.** Multi-fold `k` до `4.2` даёт больше складок, чем 3A; ADAA1 и tone LPF держат Ultra-HF `0.355%`. Это ниже 3A `-80 dB`, но выше порога `-35 dB`.
5. **Слабая фундаментальная живых DI.** Октавная коррекция `f0/2` + rolling-min; без неё `SUB` не защищал Riff C#.
6. **Аккорд vs палм-мьют.** После перехода на one-pole полосы SFM вырос; коэффициенты `z_chord/z_riff` пересчитаны, Fast Riff снова `w_riff`, Two Chords — `w_chord`.
7. **`ADV_REG_ULTRALOW` был мёртв в BOIL.** Guard теперь поднимает pre-fuzz HPF на `1+0.5·guard`, поэтому ручка влияет и вне SUB.
8. **Глобальный `SYS_MIX` при BOIL.** CLANK внутренний микс принудительно `100%`, общий dry/wet выполняется один раз на выходе; на B-пресетах `SYS_MIX=100`, чтобы не создавать гребёнку между двумя HIIR-доменами.
9. **Hibernation speedup `84×`** измерен на 512-сэмпловых блоках после входа в сон; пробуждение по-прежнему за `0` сэмплов.

## 5. Синхронизация SDD и вопросы к Архитектору

- `docs/SPEC.md` — `216` строк, ровно `7` разделов; описан боевой двухполюсный C++ `v0.3.0`, `RegisterBrain`, `Mono Sum`, все `48` параметров и команды 3B.
- `TODO.md` — блок `3B` удалён; остались `4A -> 6` и блокеры Заказчика.
- `CHANGELOG.md` — итоги `3B` в `[Unreleased]`.
- `CMakeLists.txt` / `plugin_editor.*` — версия `0.3.0`.
- `user/` не изменялся; `data/iter_3b/` gitignored.

**Вопросы Архитектору:**

1. Подтвердить CPU-компромисс: сдвоенные BOIL-пресеты (`B1b`, `B4`) работают на `2x`, pure BOIL/SUB и FOLD — на `4x`; для полного `4x` нужен единый HIIR-домен.
2. Подтвердить `FOLD` ASR `-42.99 dB` как достаточный для multi-fold `k=4.2` (порог гейта `-35 dB`).
3. Подтвердить баланс `ADV_BOIL_GAIN` (`B1 +5`, `B1b +4`, `B2 +8` дБ) после прослушивания.
4. Подтвердить, что Two Chords `w_chord=0.606` и High SOLO `w_lead=0.525` — достаточная регистровая сепарация.
5. Разрешить переход к `4A`: боевой UI, ассеты, пресеты и живое прослушивание обоих полюсов в Ableton Live.
