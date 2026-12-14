# Итерация 4B — Отчёт: боевой лицевой UI, Top System Bar, 4-стадийный реактивный корпус, 14 пресетов и откат AVX2→SSE2

**Проект:** TENEBRAE by FEDOROV  
**Дата:** 2026-12-14  
**Фаза:** `B` (боевой C++20 / JUCE 7)  
**Ветка:** `main`  
**Commit:** актуальный хэш: `git log -1 --format=%h` (коммит содержит этот файл)

---

## 1. Executive Summary

| Гейт | Статус | Ключевая цифра / факт |
| :--- | :--- | :--- |
| Валидация 4B | `PASS` | `21/21` гейтов (`validation_iter_4b.json`) |
| SSE2 Null Test | `PASS` | `max_abs_diff = 0.0` |
| SSE2 Silence | `PASS` | `worst_peak_db = -1000` (`< -120 dBFS`) |
| SSE2 HIIR phase | `PASS` | comb `0.0562 dB` (`< 0.5 dB`) |
| SSE2 Dead-Control | `PASS` | `48/48` |
| SSE2 Multi-SR × Block | `PASS` | `25/25`, `0` NaN/Inf |
| CPU @ 96 kHz, full 4x | `PASS` | Mono `0.02779` (`< 0.032`), Dual `0.05362` (`< 0.07`) |
| Hibernation | `PASS` | speedup `100.8x` (`>= 3x`) |
| 14 пресетов | `PASS` | `14/14`, peak `-0.100…-7.366 dBFS`, `non_finite=0` |
| UI self-test | `PASS` | Undo/Redo `1 жест = 1 шаг`; A/B round-trip; Mix Lock |
| 4 стадии | `PASS` | body diff `8.734 / 5.750 / 2.307` (`> 2.0`) |
| `FUZZ` / `REGISTER` / футсвич | `PASS` | diffs `0.102/0.137`, `0.152/0.134`, press `0.304` |
| Масштабы `85/100/150%` | `PASS` | первый кадр непустой, размеры `816×612 / 960×720 / 1440×1080` |
| UTF-8 audit | `PASS` | `0` raw non-ASCII literals |
| Бюджет `assets/` | `PASS` | `4 168 113 B` = `3.975 MiB` (`<= 4.2 MiB`) |
| Windows x64 `v0.4.0` | `PASS` | `0` MinGW DLL, 3 экспорта, stripped |
| Windows deploy | `PASS` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, MD5 совпал |

**Главный вывод:** лицевой UI `v0.4.0` собран и численно проверен на SSE2-сборке. Все 4 стадии, 3 детента `FUZZ MODE`, 3 положения `REGISTER`, оба футсвича и три масштаба рендерятся валидными спрайтами с первого кадра; DSP-регрессия не изменилась, а CPU-лимит выполняется с запасом.

---

## 2. Архитектурные и технические решения

### 2.1 Сборка и вшивка ассетов

- `-march=x86-64-v3` удалён полностью для Linux и MinGW; флаги строго `-O3 -fno-math-errno -ffp-contract=fast -mfpmath=sse -msse2`.
- `project(Tenebrae VERSION 0.4.0)`.
- `TenebraeAssets` теперь вшивает `assets/*.ttf|*.png|*.jpg`, `assets/layout.json` и `docs/iterations/iter_4a/presets_4b.json`.
- DSP-математика `src/dsp/` не менялась. UI читает уже существующие lock-free `inputPeakDb()`/`outputPeakDb()` атомики движка как `reactiveLevel`.

### 2.2 `SpriteMipCache`, `LayoutData`, шрифты

- Все спрайты декодируются синхронно в конструкторе редактора до первого `paint()`; `jassert` на валидность.
- Мипы: лестница `48…1024 px`; для вращаемых/масштабируемых спрайтов запрос `target × physicalScale × 2`, всегда `highResamplingQuality`.
- Три full-plate JPEG получают альфа-канал `pedal_body.png` **один раз** при загрузке; `paint()` делает чистый `drawImage` без повторного маскирования.
- `LayoutData` парсит `BinaryData::layout_json` один раз в типизированные структуры (`knobs`, `toggle`, `fuzz`, `footswitches`, `leds`, Top Bar, body).
- `TenebraeLookAndFeel` дополнен `boldFont`, безопасным hex-парсером и цветами `obsidian/gold/cream/dim/amber/orange/crimson/ruby`.

### 2.3 4-стадийный корпус и glow

- `v1` → `pedal_body.png`; `boil` → `pedal_boil.jpg`; `eclipse` → `pedal_eclipse.jpg`; `skull_peak` → `pedal_skull.jpg`.
- Переход между базовыми стадиями — кроссфейд `380 ms` на 60 FPS; таймер останавливается, когда переход завершён и `reactive < 1e-4`.
- `pedal_skull.jpg` проявляется поверх `boil`/`eclipse` при `Reactive Artwork == ON` и `CORE_BOIL_ON`; альфа `smoothstep(-24, -8 dBFS)` с порогом активации `-12 dBFS`, attack `35 ms` / decay `180 ms`.
- Edge-Only Backlit Glow реализован как затемнированный силуэт корпуса, растянутый на `1.2%` и нарисованный **под** плитой: внутри непрозрачная плита полностью скрывает его, снаружи остаётся кайма. Пиковая альфа исходника `0.14`, никакого пятна поверх рыцаря.
- Snapshot-хук `setSnapshotState` мгновенно фиксирует стадию и реактивный уровень, отключая таймер.

### 2.4 Контролы

| Контрол | Реализация |
| :--- | :--- |
| 6 крутилок | 3 слоя: статичная тень, вращаемый `knob_tenebrae.png`, статичный процедурный конический блик; `-135..+135°`; readout при hover/drag |
| `FUZZ MODE` | 3 жёстких детента `-34.055 / +0.260 / +34.175°`, `0 ms`, `26 px/step`, барьеры, клик циклирует |
| `REGISTER` | Родная гайка + `sw_lever_*`; верхняя/средняя/нижняя треть и запечённые подписи; пружина 60 FPS с остановкой |
| Футсвичи | Родное кольцо + тёмно-стальная подложка + `fs_button`; `scale 0.955`, `dy +1.1 px`, brightness `0.84`; `ADV_BOIL_LATCH=false` = momentary |
| LED | Аддитивное ядро + радиальное гало, `alpha=0` до края, hitTest по линзе |
| Top Bar | Сетка/отступы/контраст `13.68:1` по эталону `vst_glitch_knight`; бренд, Undo/Redo, A/B, пресеты, Save, ADVANCED-заглушка, MIX+Lock, OUT, метры, меню |

### 2.5 Пресеты, A/B, Mix Lock, масштаб

- `PresetManager` парсит вшитый `presets_4b.json` (14 полных 48-значных снимков) и хранит пользовательские пресеты в `PropertiesFile` под `userPreset::<name>`.
- A/B — два полных `ValueTree`-снимка APVTS; переключение сохраняет текущий слот и восстанавливает другой.
- Mix Lock сохраняет `SYS_MIX` при загрузке пресета и при A/B.
- `UI_SCALE`, `TOOLTIPS`, `REACTIVE_ARTWORK`, `MIX_LOCK` — `PropertiesFile`, не APVTS.
- Масштаб `85/100/115/130/150%` — только `setSize` + `resized()`; окно жёстко `setResizable(false)`, без `setTransform`.
- `ADVANCED` намеренно показывает короткий статус «arrives in Iteration 5B».

### 2.6 `tenebrae_ui_snapshot`

Добавлены флаги `--state`, `--reactive`, `--fuzz`, `--register`, `--scale`, `--pressed`, `--preset-index`, `--preset-name`, `--self-test`, `--cache-audit`. Self-test проверяет Undo/Redo, A/B и Mix Lock на реальном `AudioProcessorValueTreeState`.

---

## 3. Инспекция и метрики

### 3.1 SSE2-регрессия (`validate_iter_4b.py`)

| Метрика | Значение | Лимит |
| :--- | ---: | :--- |
| Null `max_abs_diff` | `0.0` | `== 0.0` |
| Silence `worst_peak_db` | `-1000` | `< -120` |
| HIIR phase comb | `0.056242 dB` | `< 0.5` |
| Dead-Control | `48/48` | `48/48` |
| Multi-SR × Block | `25/25`, `0` non-finite | `25/25` |
| RTF @ 96 kHz, full 4x, Mono Sum | `0.027795` | `< 0.032` |
| RTF Dual Mono | `0.053619` | `< 0.07` |
| Hibernation speedup | `100.80x` | `>= 3x` |

### 3.2 UI и пресеты

| Метрика | Значение |
| :--- | :--- |
| 4 стадии, body mean-abs diff | `v1→boil 8.734`, `boil→eclipse 5.750`, `eclipse→skull 2.307` |
| `FUZZ` diffs | `BOIL→SUB 0.102433`, `SUB→FOLD 0.136807` |
| `REGISTER` diffs | `RAW→SMART 0.152339`, `SMART→CHORD 0.134263` |
| Футсвич UP→PRESSED | `0.303613` |
| Масштабы | `816×612`, `960×720`, `1440×1080`; все кадры непустые |
| Шрифты первого кадра | `EBGaramond12-Bold`, `UISans-Regular`, `UISans-Bold` |
| UTF-8 нарушения | `0` |
| Бюджет `assets/` | `4 168 113 B` = `3.975 MiB` |
| 14 пресетов peak | `-0.100 … -7.366 dBFS`, `non_finite=0` |

### 3.3 Сводные листы

| Артефакт | Размер | Байт | pixel std | unique colours |
| :--- | :--- | ---: | ---: | ---: |
| `ui_4b_states_and_topbar.png` | `1996×1590` | `3 202 513` | `35.479` | `188 985` |
| `ui_4b_controls_and_scales.png` | `1466×1704` | `1 166 775` | `32.973` | `95 338` |

### 3.4 Windows x64 `v0.4.0`

| Метрика | Значение |
| :--- | :--- |
| VST3 | `10 901 482 B`, MD5 `edfc779f5534c190c57238cc5c54294b` |
| Standalone | `12 109 912 B`, MD5 `b2fc4dc99d4675a93d48683b7a82de7f` |
| DLL dependencies | `17` системных, `0` MinGW (`libstdc++/libgcc/libwinpthread`) |
| Экспорты | `ExitDll`, `GetPluginFactory`, `InitDll` |
| Strip | `stripped to external PDB` |
| Deploy | `--system` OK; source/dest MD5 совпал; per-user дубль отсутствует |

### 3.5 Артефакты

| Артефакт | Путь |
| :--- | :--- |
| Валидация | `docs/iterations/iter_4b/plots/validation_iter_4b.json` |
| 4 стадии + Top Bar | `docs/iterations/iter_4b/plots/ui_4b_states_and_topbar.png` |
| Контролы + масштабы | `docs/iterations/iter_4b/plots/ui_4b_controls_and_scales.png` |
| UI-рендеры | `data/iter_4b/*.png`, `data/iter_4b/*.json` (gitignored) |
| Скрипт | `src/scripts/validate_iter_4b.py` |
| Windows build | `build_win/Tenebrae_artefacts/Release/VST3/Tenebrae.vst3` |

---

## 4. Проблемы, аномалии и Edge Cases

1. **Реактивный череп сильнее стадии.** При `reactive=1.0` `pedal_skull.jpg` перекрывает и `boil`, и `eclipse` — это соответствует контракту (череп живёт поверх текущей стадии). Для коллажа поэтому `v1/boil/eclipse` рендерятся с `reactive=0`, `skull_peak` — с `reactive=1`; numerical gate проверяет именно это.
2. **Glow без размытия внутри.** JUCE не даёт дешёвого blur; вместо него затемнённый силуэт корпуса растянут на `1.2%` и нарисован под плитой. Внутренняя область полностью перекрыта непрозрачной платой — эффект остаётся строго снаружи силуэта.
3. **Undo в офлайн-тесте.** APVTS сбрасывает значения в `ValueTree` по таймеру; без message loop транзакция не появляется. `tenebrae_ui_snapshot --self-test` получил `JUCE_MODAL_LOOPS_PERMITTED=1` и прокручивает очередь 700 ms — в реальном редакторе это делает штатный message loop.
4. **Мипы 2× для плит.** Исходные full-plate JPEG `1054×972` меньше `2×` физического размера при 150% (`968×729` целевых). Кэш честно возвращает максимальный мип `1024 px`, без апскейла; для ручек/рычагов `512 px` источник покрывает `2×` с запасом.
5. **`ADVANCED`.** Кнопка присутствует и подсвечивается, но по границам 4B показывает статус «Iteration 5B»; 5 вкладок, `AboutOverlay`, Codex-картины и MIDI CC Learn не реализованы.
6. **Top Bar meter timer.** Метры обновляются на 20 Hz; арт-таймер 60 FPS останавливается в тишине. Это осознанный компромисс: метры должны быть живыми даже при нулевом аудио.
7. **`presets_4b.json` в BinaryData.** JSON лежит в `docs/`, но вшивается в ассеты через явный `juce_add_binary_data` — дублирования файла в `assets/` нет.
8. **Windows deploy.** Системный деплой выполнен после аппрува: `--system`, MD5 источника и цели `edfc779f5534c190c57238cc5c54294b`, per-user дубль отсутствует.

---

## 5. Синхронизация SDD и вопросы к Архитектору

### 5.1 Синхронизация

- `docs/SPEC.md` — `250` строк, ровно `7` разделов, только As-Is: `v0.4.0`, SSE2, новый CPU-лимит, боевой UI, Top Bar, 14 пресетов.
- `TODO.md` — блок `4B` удалён; остались `5A/5B` (`Advanced`, Codex, About, MIDI CC Learn), `6` (релиз) и блокер Заказчика; деплой `v0.4.0` отмечен как пост-аппрув.
- `CHANGELOG.md` — добавлены записи `4B` (SSE2, UI, Top Bar, пресеты, валидация).
- `user/` не изменялся; DSP-математика `src/dsp/` не менялась.
- `assets/` не расширялся сверх `4A`, бюджет `3.975 MiB`.

### 5.2 Вопросы к Архитектору

1. Подтвердить визуальную приёмку двух сводных листов (`ui_4b_states_and_topbar.png`, `ui_4b_controls_and_scales.png`).
2. Подтвердить поведение `ADVANCED`-заглушки до 5B (короткий статус вместо модального окна).
3. Подтвердить, что при 150% допустим максимальный мип `1024 px` для full-plate (источник `1054×972`) без апскейла.
4. Подтвердить живой тест `v0.4.0` в Ableton Live (оба полюса, 4 стадии, 14 пресетов).
