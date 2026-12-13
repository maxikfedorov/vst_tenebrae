# Итерация 1A — Отчёт: SDD-нормализация, реестр параметров, DSP/NAM RFC и синтетические входы

**Проект:** TENEBRAE by FEDOROV  
**Дата:** 2026-12-13  
**Фаза:** `1A` — RFC/контракты/SDD; боевой C++ и сборочный граф не создавались  
**Ветка:** `main`  
**Коммит:** `docs(iter-1a): finalize parameter registry, DSP/NAM RFC, synth test inputs and strict SDD SPEC.md`  
**Хэш:** определяется после коммита командой `git log -1 --format=%h`; встроить его в этот же коммит невозможно без самоссылки.

---

## 1. Executive Summary

| Гейт | Статус | Ключевая цифра / факт |
| :--- | :--- | :--- |
| Фаза `A` без боевого C++ | `PASS` | `0` файлов `.cpp/.h/.hpp/.cc` в `src/`; сборочный граф отсутствует |
| Строгий SDD `SPEC.md` | `PASS` | `127` строк, ровно `7` разделов, `25` проверенных path-токенов, `0` отсутствующих |
| История/планы/код в `SPEC.md` | `PASS` | Маркеры истории и планов не найдены; C++-фрагментов нет |
| Реестр APVTS | `PASS` | `48` уникальных ID: `10 CORE_*`, `3 SYS_*`, `35 ADV_*`; дублей `0` |
| Типы параметров | `PASS` | `35 Float`, `8 Choice`, `5 Bool` |
| Вкладки Advanced | `PASS` | I `8`, II `7`, III `8`, IV `7`, V `6` контролов; максимум `8` на 4-колоночную сетку |
| UI-state вне APVTS | `PASS` | `UI_SCALE`, `TOOLTIPS`, `MIX_LOCK`, `MIDI_CC_MAP`, `A/B` |
| Hard-bypass contract | `PASS` | Оба канала OFF → после `8 ms` `out[n]=in[n]`; `Null Test == 0.0` |
| DSP RFC | `PASS` | HIIR, ADAA1, ZDF SVF, Lemme morph, CLANK, BOIL/SUB/FOLD, CORE, YIN, Amp/Safety, CPU |
| Численная проверка формул | `PASS` | CLANK/BOIL antiderivatives `<1e-6`; Lockhart derivative `5.02e-10`; Wright-Omega `<5.97e-7` |
| 1B/NAM specification | `PASS` | Pins, target graph, calibration, strict/fallback, prewarm, OOD JSON |
| Синтетические входы | `PASS` | `6/6` WAV, `58/58` гейтов, `48 kHz`, mono, float32 |
| Детерминизм | `PASS` | Два последовательных запуска дали идентичные SHA256 |
| Vision-запрет | `PASS` | Изображения не читались; использованы только числовые данные |
| `user/` read-only | `PASS` | `git diff -- user` пуст |
| Python-изоляция | `PASS` | Запуск через `.venv`; `py_compile` зелёный |
| NAM/live DI Заказчика | `BLOCKED` | `.nam` и живые DI отсутствуют; синтетика не заменяет живой материал |
| Чистый Git после коммита | `PASS` | Проверяется финальным `git status --porcelain` |

**Главный вывод фазы:** архитектурный контур 1A непротиворечив на уровне контрактов: `48` параметров имеют уникальные ID и допустимые контексты влияния, DSP использует один HIIR-домен, а hard-bypass не зависит от `SYS_MIX`, `SYS_OUTPUT`, Amp Interface и SafetyLimiter. Реализация 1B остаётся полностью открытой; C++-код в этой фазе не создавался.

---

## 2. Архитектурные и технические решения

### 2.1 Строгий SDD

- В `AGENTS.md` добавлен обязательный As-Is формат `docs/SPEC.md`: семь разделов, лимит `250` строк, запрет истории, планов, TODO-фич и кода.
- `docs/SPEC.md` переписан как текущая системная спецификация: модули, внешние контракты, схемы, конфигурация, инварианты и рабочие команды.
- Отсутствующие C++/UI/CLI слои зафиксированы как «Не реализовано» без описания будущей реализации.
- `src/README.md` синхронизирован с фактическим составом скриптов.

### 2.2 Реестр параметров

| Группа | Параметры | UI |
| :--- | ---: | :--- |
| `CORE_*` | `10` | Лицевая панель |
| `SYS_*` | `3` | Top Bar `2`, Adv Tab V `1` |
| `ADV_*` Tab I | `8` | DI Sculpt & Gate |
| `ADV_*` Tab II | `7` | Clank Circuit |
| `ADV_*` Tab III | `8` | Boil & Fuzz |
| `ADV_*` Tab IV | `7` | Register Brain |
| `ADV_*` Tab V | `5` | Amp Interface & Routing |
| Всего | `48` | Уникальные APVTS IDs |

- Частоты и времена используют логарифмический taper; уровни и проценты — линейный.
- `SYS_MIDI_CHANNEL` имеет одну каноническую строку и один будущий APVTS-экземпляр.
- Макро-ручки не подменяют `ADV_*`: например, `CORE_TIGHT` и `ADV_DEHUM_MIX` совместно задают глубину морфинга, а `CORE_CLANK` масштабирует drive/gain при независимой форме клиппера.
- Условные параметры имеют явно указанный контекст: режим `SUB/FOLD/BOIL`, `RAW/SMART/CHORD`, число включённых каналов, stereo/mono или наличие MIDI CC.

### 2.3 Hard-bypass

- Переход выполняется линейным complementary crossfade `8 ms`.
- После перехода состояния сбрасываются, а выход копируется из входа побитово.
- В bypass не выполняются `SYS_MIX`, `SYS_OUTPUT`, Amp Interface, SafetyLimiter и OS-latency.
- Это гарантирует `max(abs(out-in)) == 0.0f`, но означает, что глобальные post-controls активны только при включённом канале.

### 2.4 DSP-архитектура

- Stage 0 работает на `fs`: DC blocker, trim, gate, De-Humbucker, guard LPF, Pick Attack и Mud Cut.
- `RegisterBrain` является sidechain с `0` сэмплов аудио-задержки.
- Один HIIR SSE2 up/down-домен обслуживает dry, CLANK, BOIL, CORE, routing и `SYS_MIX`.
- ADAA1 считается в `double`; fallback `|Δ|<=1e-5` использует midpoint.
- Параллельная линейная ветка получает `D(z)=(1+z^-1)/2` на каждый последовательный ADAA1; при Parallel используется одна задержка.
- Все модулируемые фильтры используют Cytomic TPT/ZDF SVF.
- `BOIL` — stateful voltage sag с `V_rail>=0.08`, гистерезисом `4–6 dB`, Zero-Point compensation и DC blocker.
- `SUB` — фазовый делитель, 4-pole HPF, harmonic-weight crossfade ниже `58 Hz` и `+1 oct` rectifier.
- `FOLD` — одна Lockhart-ячейка с Wright-Omega и ADAA1; три Newton-шага дают ошибку `<5.97e-7` на контрольной сетке.
- `CORE` — линейная Clarity-ветка с LR4-маршрутизацией high-band и фазовым выравниванием.
- `RegisterBrain` объединяет 4-band ZDF energies, tilt `350 Hz`, 4-band SFM, decimated YIN CMNDF, blanking, softmax-веса, attack/release и Schmitt hysteresis.

### 2.5 Каркас 1B и NAM

- JUCE закреплён на `7.0.12` / `4f43011b…`; HIIR header-only mirror v1.50 — `51ec3c0…`; NAM v0.7.0 — `a17870c…`.
- `tenebrae_dsp` не зависит от JUCE/APVTS/NAM; NAM изолирован в Linux-only `nam_reamp_cli`.
- `nam_reamp_cli` выполняет `validate_nam_file`, отключает автоматический prewarm, вызывает `Reset(expectedRate,4096)` и один явный `prewarm()`.
- Вход ресемплируется Lanczos A12; stereo приводится к mono.
- Калибровка: `gain_in_db=input_level_dbu-di_dbu`; calibrated output использует `output_level_dbu-out_dbu`.
- Non-strict режим имеет документированный `0 dB` fallback и `calibration_fallback=true`; strict-режим отклоняет любой fallback и manual gain.
- OOD JSON включает `ood_fraction`, `peak_in_dbfs`, `dc_offset`, `max_abs_out`, `non_finite_count`, metadata и processing.

### 2.6 Синтетические входы

- Генератор не использует системное время и не добавляет timestamped `PEAK` chunk.
- WAV пишется явно как RIFF + `fmt` format `3` + `data`.
- Сигналы покрывают ультраниз, рифф, диссонансный аккорд, лид, two-tone ASR/IMD и impulse/sweep.
- Скрипт валидирует формат, конечность, peak и сигнальные признаки, затем пишет strict JSON.

---

## 3. Инспекция и метрики

### 3.1 Реестр и SDD

| Метрика | Значение |
| :--- | ---: |
| Уникальные parameter IDs | `48` |
| `CORE_* / SYS_* / ADV_*` | `10 / 3 / 35` |
| `Float / Choice / Bool` | `35 / 8 / 5` |
| Tab I / II / III / IV / V | `8 / 7 / 8 / 7 / 6` |
| APVTS-дубли | `0` |
| Non-APVTS states | `5` |
| `SPEC.md` строк | `127` |
| `SPEC.md` разделов | `7` |
| Проверенные repository paths | `25` |
| Отсутствующие paths | `0` |

### 3.2 Синтетические WAV

| Файл | Длит. | Peak | Контроль | SHA256 |
| :--- | ---: | ---: | :--- | :--- |
| `synth_ultralow_E1_48k.wav` | `12.0 s` | `0.7000` | fundamental `41.25 Hz`; паузы точные | `ea2d50a9…cb017` |
| `synth_riff_A1_48k.wav` | `10.0 s` | `0.8000` | `54.93–82.40 Hz` по note-window | `5529ee30…91904` |
| `synth_chord_add9_48k.wav` | `12.0 s` | `0.8000` | `7` fundamentals `82.5–311.0 Hz` | `5f6baf5a…5a307` |
| `synth_lead_B4_48k.wav` | `12.0 s` | `0.7000` | tracked `493.65–889.16 Hz` | `2f80f415…003c9` |
| `synth_twotone_asr_48k.wav` | `10.0 s` | `0.4978` | `1000/1100 Hz`; residual `-163.54 dB` | `ea878910…fd604` |
| `synth_impulse_48k.wav` | `10.0 s` | `1.0000` | impulse index `24000`; sweep `20.51–19272.95 Hz` | `d68b1104…bd8` |

- Все файлы: `48 kHz`, `1` канал, subtype `FLOAT`, dtype `float32`, `non_finite_count=0`.
- JSON: `58/58 PASS`, `all_pass=true`.
- SHA256 JSON: `d3847afeb139cf7f1909aaf2e026804604a768f4992a601001474dabf892bbac`.
- Два полных запуска дали идентичные SHA256 всех шести WAV.

### 3.3 Численная проверка RFC

| Проверка | Результат |
| :--- | :--- |
| Производная `Q` равна CLANK `q` | максимальная ошибка `<1e-6` |
| Производная BOIL `F` равна `f` | максимальная ошибка `<1e-6` |
| Производная Lockhart `FL` равна `fL` | максимальная ошибка `5.02e-10` |
| Wright-Omega, три Newton-шага | максимальная ошибка `5.97e-7` |
| `git diff --check` | `0` ошибок |
| Python `py_compile` | `PASS` |
| Shell `bash -n` | `PASS` |
| `deploy_vst3.sh --help` | `PASS` |

### 3.4 Артефакты

| Артефакт | Путь |
| :--- | :--- |
| Реестр параметров | `docs/PARAMETER_REGISTRY.md` |
| DSP RFC | `docs/iterations/iter_1A_dsp_rfc.md` |
| 1B/NAM spec | `docs/iterations/iter_1A_skeleton_nam_spec.md` |
| Генератор | `src/scripts/make_test_inputs.py` |
| JSON валидации | `docs/reports/iter_1A_plots/iter_1a_synth_inputs.json` |
| Синтетические WAV | `data/test_inputs/synth_*_48k.wav` |
| Текущая спецификация | `docs/SPEC.md` |

---

## 4. Проблемы, аномалии и Edge Cases

1. **Lemme all-pole против pole-zero.** Физическая база Лемме — second-order low-pass без конечных нулей. Контракт добавляет минимально-фазовую пару нулей на `20 kHz`, фактически аппроксимирующую all-pole. Это явно помечено как инженерное расширение, а не буквальная RLC-схема.
2. **ADAA compensation.** `0.5·(x[n]+x[n-1])` точно соответствует первому порядку линейного приближения ADAA1, но не является broadband-идеальным pure delay для произвольной нелинейности. Поэтому обязателен 50/50 ripple-тест.
3. **Hard-bypass и глобальные controls.** Для `Null Test == 0.0` bypass обязан игнорировать `SYS_MIX`, `SYS_OUTPUT`, Amp Interface и SafetyLimiter. Эти controls проверяются `Dead-Control` только в активном состоянии.
4. **YIN на ультранизе.** При `36 Hz` окно `30 ms` содержит около `1.08` периода. RFC понижает доверие YIN и оставляет защиту через быстрый `<65 Hz` контур.
5. **Pick blanking.** Калибровочный ориентир RFC — `4–8 ms`, реестр допускает `2–12 ms`; крайние значения должны быть подтверждены тестом, а не молча трактоваться как мёртвые.
6. **Lockhart/Wright-Omega.** При первичной записи формулы обнаружена ошибка аргумента: требовалось `Omega(ln(a)+b)`, а не `Omega(a·exp(b))`. RFC исправлен; численная производная теперь совпадает.
7. **Детерминизм float WAV.** Стандартная запись libsndfile добавляла timestamped `PEAK` chunk и меняла SHA256. Генератор переведён на явный RIFF без `PEAK`.
8. **HIIR source.** Закреплён header-only mirror официальной библиотеки Laurent de Soras, а не неофициальный runtime-пакет; лицензия WTFPL v2 подтверждена.
9. **NAM strictness.** `Reset()` в v0.7 по умолчанию вызывает prewarm. Контракт отключает это поведение и выполняет один явный `prewarm()`, исключая двойной прогрев.
10. **Дополнительный флаг.** Для физически осмысленного calibrated output добавлен `--out-dbu`; без него используется `--di-dbu`, а strict-режим требует явное значение.
11. **Условные controls.** `ADV_BOIL_LATCH` меняет поведение состояния, `SYS_MIDI_CHANNEL` — маршрутизацию CC, а не transfer function. Их влияние проверяется в собственных контекстах.
12. **Reference-код Lockhart.** Один reference-репозиторий не имеет лицензии, второй — GPLv3. В проект перенесены только математические соотношения; исходный код не копировался.

---

## 5. Синхронизация SDD и вопросы к Архитектору

### 5.1 Синхронизация

- `AGENTS.md` — добавлен строгий семисекционный As-Is стандарт `SPEC.md`.
- `docs/SPEC.md` — `127` строк, семь разделов, только текущее состояние и существующие контракты.
- `docs/PARAMETER_REGISTRY.md` — создан финальный контракт `48` параметров.
- `docs/iterations/iter_1A_dsp_rfc.md` — создан математический RFC.
- `docs/iterations/iter_1A_skeleton_nam_spec.md` — создана спецификация 1B/NAM.
- `TODO.md` — задачи 1A удалены; оставлен точный открытый чеклист 1B и последующие незавершённые работы.
- `CHANGELOG.md` — результаты 1A добавлены в `[Unreleased]`; Known Issues уточнены.
- `src/README.md` и `.gitignore` — синхронизированы с новым скриптом и HIIR.

### 5.2 Требуют подтверждения перед 1B

1. Принимается ли минимально-фазовое расширение all-pole модели Лемме парой нулей `20 kHz`?
2. Принимается ли `2-tap` compensation как first-order ADAA matching при обязательном ripple-гейте `<0.5 dB`?
3. Принимается ли hard-bypass, игнорирующий `SYS_MIX`, `SYS_OUTPUT`, Amp Interface и SafetyLimiter ради точного `Null Test == 0.0`?
4. Принимается ли pin header-only HIIR mirror `51ec3c01…` как воспроизводимый источник `external/hiir`?

### 5.3 Блокер Заказчика

- Нужны три калиброванных `.nam`: `5150`, `Diezel`, `Marshall`.
- Нужны живые DI для ультраниза `D1–F#1` и диссонансных аккордов `E2–E4`.
- При наличии нужен эталонный 4x12 IR.
