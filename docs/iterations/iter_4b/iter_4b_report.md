# Итерация 4B — Отчёт: боевой лицевой UI, Top System Bar, 4-стадийный реактивный корпус, 14 пресетов и 4B-fix полировка

**Проект:** TENEBRAE by FEDOROV  
**Дата:** 2026-12-14  
**Фаза:** `B` (боевой C++20 / JUCE 7)  
**Ветка:** `main`  
**Commit:** актуальный хэш: `git log -1 --format=%h` (коммит содержит этот файл)

---

## 1. Executive Summary

| Гейт | Статус | Ключевая цифра / факт |
| :--- | :--- | :--- |
| Валидация 4B / 4B-fix | `PASS` | `27/27` гейтов (`validation_iter_4b.json`) |
| SSE2 Null Test | `PASS` | `max_abs_diff = 0.0` |
| SSE2 Silence | `PASS` | `worst_peak_db = -1000` (`< -120 dBFS`) |
| SSE2 HIIR phase | `PASS` | comb `0.0562 dB` (`< 0.5 dB`) |
| SSE2 Dead-Control | `PASS` | `48/48` |
| SSE2 Multi-SR × Block | `PASS` | `25/25`, `0` NaN/Inf |
| CPU @ 96 kHz, full 4x | `PASS` | Mono `0.02767` (`< 0.032`), Dual `0.05361` (`< 0.07`) |
| Hibernation | `PASS` | speedup `94.84x` (`>= 3x`) |
| 14 пресетов | `PASS` | `14/14`, peak `-0.100…-7.366 dBFS`, `non_finite=0` |
| UI self-test | `PASS` | Undo/Redo, A/B, Mix Lock + skull wake (`reactive 0.984`) |
| 4 стадии | `PASS` | body diff `9.038 / 5.973 / 2.877` (`> 2.0`) |
| `FUZZ` / `REGISTER` / футсвич | `PASS` | diffs `0.070/0.075`, `0.136/0.144`, press `0.299` |
| Emissive bloom | `PASS` | 3 × `527×486`, coverage `7.5–7.9 %`, `84–88 KB` each |
| Clean knob cap | `PASS` | sector uniformity `0.0/255` (`< 4`) |
| REGISTER bore | `PASS` | mean luminance `137.9 / 119.6 / 139.3` (`> 20`) |
| Top Bar grid | `PASS` | reference `vst_glitch_knight`, preset `180 px`, square icons |
| JUCE splash | `PASS` | `JUCE_DISPLAY_SPLASH_SCREEN=0`, `JUCE_REPORT_APP_USAGE=0` |
| Масштабы `85/100/150%` | `PASS` | первый кадр непустой, `816×612 / 960×720 / 1440×1080` |
| UTF-8 audit | `PASS` | `0` raw non-ASCII literals |
| Бюджет `assets/` | `PASS` | `4 224 114 B` = `4.0284 MiB` (`<= 4.3 MiB`) |
| Windows x64 `v0.4.0` | `PASS` | `0` MinGW DLL, 3 экспорта, stripped |
| Windows deploy | `PASS` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, MD5 совпал |

**Главный вывод:** лицевой UI `v0.4.0` прошёл живой аудит и 4B-fix: убрано залипание черепа, edge-обводка заменена на emissive bloom фактуры и мягкий underglow, шапка крутилки очищена, `REGISTER` получил солидный рычаг и хромированный шарнир, а Top Bar переверстан строго по эталонной 960 px сетке. DSP-регрессия не изменилась, CPU-лимит выполняется с запасом.

---

## 2. Архитектурные и технические решения

### 2.1 Сборка и вшивка ассетов

- `-march=x86-64-v3` удалён полностью для Linux и MinGW; флаги строго `-O3 -fno-math-errno -ffp-contract=fast -mfpmath=sse -msse2`.
- `project(Tenebrae VERSION 0.4.0)`; добавлены `JUCE_DISPLAY_SPLASH_SCREEN=0` и `JUCE_REPORT_APP_USAGE=0`.
- `TenebraeAssets` вшивает `assets/*.ttf|*.png|*.jpg`, `assets/layout.json` и `docs/iterations/iter_4a/presets_4b.json`.
- DSP-математика `src/dsp/` не менялась. UI читает lock-free `inputPeakDb()`/`outputPeakDb()`; новый `getReactiveLevel()` переводит dB в линейный `0..1` для пробуждения анимации.

### 2.2 `SpriteMipCache`, `LayoutData`, шрифты

- Все спрайты декодируются синхронно в конструкторе редактора до первого `paint()`; `jassert` на валидность.
- Мипы: лестница `48…1024 px`; для вращаемых/масштабируемых спрайтов запрос `target × physicalScale × 2`, всегда `highResamplingQuality`.
- Три full-plate JPEG получают альфа-канал `pedal_body.png` один раз; три emissive bloom `527×486` грузятся как обычные RGBA-ассеты.
- `LayoutData` парсит `BinaryData::layout_json` один раз в типизированные структуры (`knobs`, `toggle`, `fuzz`, `footswitches`, `leds`, Top Bar, body).
- `TenebraeLookAndFeel` — палитра, `boldFont`, безопасный hex-парсер; бренд `EBGaramond12-Bold`.

### 2.3 4-стадийный корпус, underglow и emissive bloom

- `v1` → `pedal_body.png`; `boil` → `pedal_boil.jpg`; `eclipse` → `pedal_eclipse.jpg`; `skull_peak` → `pedal_skull.jpg`; кроссфейд `380 ms`.
- `pedal_skull.jpg` проявляется поверх `boil`/`eclipse` при `Reactive Artwork == ON` и `CORE_BOIL_ON`; альфа `smoothstep(-24, -8 dBFS)`, порог `-12 dBFS`, attack `35 ms` / decay `180 ms`.
- **4B-fix:** удалена растянутая на `1.2%` обводка. Вместо неё:
  - `drawUnderglow()` — 8 концентрических скруглённых прямоугольников на `14..32 px` наружу, квадратичный спад `0.06 → 0.005`, без резкой границы;
  - `drawEmissiveBloom()` — три PNG-карты горячих янтарно-оранжево-красных пикселей брони, лавы, огня и глазниц, размытые двумя Gaussian (`σ = 4` и `14 px`) и наложенные поверх плиты с альфой `reactive`.
- **4B-fix:** `TopSystemBar` 20 Hz tick проверяет `getReactiveLevel() > 1e-4` и вызывает `ensureArtworkAnimation()`; 60 FPS таймер просыпается без трогания параметров.
- Snapshot-хук `setSnapshotState` мгновенно фиксирует стадию и реактивный уровень, отключая таймер.

### 2.4 Контролы

| Контрол | Реализация |
| :--- | :--- |
| 6 крутилок | 3 слоя: статичная тень, вращаемый `knob_tenebrae.png`, деликатный процедурный блик; `-135..+135°`; readout при hover/drag |
| Шапка крутилки | **4B-fix:** `r < 0.78R` выглажена в матовый анодированный металл, микро-шум `σ 1.15`, радиальный подъём `2.2`, сектора `< 4/255`, рифление и белая риска сохранены |
| `FUZZ MODE` | 3 жёстких детента `-34.055 / +0.260 / +34.175°`, `0 ms`, `26 px/step`, клик циклирует |
| `REGISTER` | **4B-fix:** рычаг `+20%` (`96.728 px`), родная гайка + `sw_lever_*`, тёмно-стальная втулка и выпуклый хромированный шарнир `r = bore_r + 1.5 px`, пружина 60 FPS |
| Футсвичи | Родное кольцо + тёмно-стальная подложка + `fs_button`; `scale 0.955`, `dy +1.1 px`, brightness `0.84`; `ADV_BOIL_LATCH=false` = momentary |
| LED | Аддитивное ядро + радиальное гало, `alpha=0` до края, hitTest по линзе |
| Top Bar | **4B-fix:** точная сетка `vst_glitch_knight` (`960 px`, controls `28`, preset `180`), 1 px dividers, бренд, Undo/Redo, A/B copy-flash, пресеты, floppy Save, ADVANCED, MIX/OUT, метры, меню; иконки `16×16`, lock `14×14` |

### 2.5 Пресеты, A/B, Mix Lock, масштаб

- `PresetManager` парсит вшитый `presets_4b.json` (14 полных 48-значных снимков), пользовательские — `PropertiesFile` под `userPreset::<name>`.
- A/B — два полных `ValueTree`-снимка APVTS; **4B-fix:** кнопка копирования запускает 420 ms copy-flash (искра + импульс слотов) и обновляет tooltip направления.
- Mix Lock сохраняет `SYS_MIX` при загрузке пресета и при A/B.
- `UI_SCALE`, `TOOLTIPS`, `REACTIVE_ARTWORK`, `MIX_LOCK` — `PropertiesFile`, не APVTS.
- Масштаб `85/100/115/130/150%` — только `setSize` + `resized()`; окно жёстко `setResizable(false)`.
- `ADVANCED` намеренно показывает короткий статус «arrives in Iteration 5B».

### 2.6 `tenebrae_ui_snapshot`

Флаги `--state`, `--reactive`, `--fuzz`, `--register`, `--scale`, `--pressed`, `--preset-index`, `--preset-name`, `--self-test`, `--cache-audit`. **4B-fix:** self-test дополнительно проверяет цикл «тишина → таймер уснул → громкий блок → 20 Hz tick разбудил 60 FPS таймер».

### 2.7 4B-fix — точечные решения

| Проблема живой приёмки | Решение |
| :--- | :--- |
| Залипание черепа | 20 Hz метры будят 60 FPS арт-таймер по `getReactiveLevel() > 1e-4`; тест `skull_wakeup` |
| «Кринжовая» 1.2% обводка | Удалена; emissive bloom по горячим пикселям + 8-слойный underglow |
| Муар на шапке крутилки | Внутренняя шапка заменена на чистый сатин, uniformity `0.0/255` |
| Маленький рычаг `REGISTER` | `+20%` до `96.728 px` |
| Чёрная дыра в гайке `REGISTER` | Резьбовая втулка + хромированный шарнир, bore mean `119.6–139.3` |
| Пережатый Top Bar | Перенесена сетка `vst_glitch_knight`, квадратные иконки, без `drawFittedText` |
| JUCE splash | `JUCE_DISPLAY_SPLASH_SCREEN=0`, `JUCE_REPORT_APP_USAGE=0` |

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
| RTF @ 96 kHz, full 4x, Mono Sum | `0.027667` | `< 0.032` |
| RTF Dual Mono | `0.053606` | `< 0.07` |
| Hibernation speedup | `94.84x` | `>= 3x` |

### 3.2 UI и пресеты

| Метрика | Значение |
| :--- | :--- |
| 4 стадии, body mean-abs diff | `v1→boil 9.038`, `boil→eclipse 5.973`, `eclipse→skull 2.877` |
| `FUZZ` diffs | `BOIL→SUB 0.069672`, `SUB→FOLD 0.074578` |
| `REGISTER` diffs | `RAW→SMART 0.136395`, `SMART→CHORD 0.144023` |
| Футсвич UP→PRESSED | `0.298607` |
| REGISTER bore mean (3 states) | `137.879 / 119.573 / 139.333` |
| Clean cap sector uniformity | `0.0/255` |
| Emissive bloom | boil `88 470 B` / eclipse `83 426 B` / skull `83 807 B`; coverage `0.0795 / 0.0748 / 0.0749` |
| Snapshot wake test | `timer_slept=true`, `timer_woke=true`, `reactive_level=0.984189` |
| Масштабы | `816×612`, `960×720`, `1440×1080`; все кадры непустые |
| Шрифты первого кадра | `EBGaramond12-Bold`, `UISans-Regular`, `UISans-Bold` |
| UTF-8 нарушения | `0` |
| Бюджет `assets/` | `4 224 114 B` = `4.0284 MiB` |
| 14 пресетов peak | `-0.100 … -7.366 dBFS`, `non_finite=0` |

### 3.3 Сводные листы

| Артефакт | Размер | Байт | pixel std | unique colours |
| :--- | :--- | ---: | ---: | ---: |
| `ui_4b_states_and_topbar.png` | `1996×1590` | `3 275 916` | `35.718` | `208 729` |
| `ui_4b_controls_and_scales.png` | `1466×1704` | `1 239 550` | `33.648` | `107 962` |

Top Bar в листе — увеличенный `2×` кроп; в контрольном листе добавлены `3×` кропы чистой шапки крутилки и `REGISTER` без чёрной дыры.

### 3.4 Windows x64 `v0.4.0`

| Метрика | Значение |
| :--- | :--- |
| VST3 | `10 967 018 B`, MD5 `7b01ad601d6e3fe29e54d20efc4dc898` |
| Standalone | `12 175 960 B`, MD5 `a8b6e30aaccadb109b767b5975f9f85e` |
| DLL dependencies | `17` системных, `0` MinGW (`libstdc++/libgcc/libwinpthread`) |
| Экспорты | `ExitDll`, `GetPluginFactory`, `InitDll` |
| Strip | `stripped to external PDB` |
| Deploy | `--system` OK; source/dest MD5 `7b01ad60…`; per-user дубль отсутствует |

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

1. **Реактивный череп и таймер.** Раньше 60 FPS таймер засыпал при `reactive < 1e-4` и не просыпался от нового аудио. Теперь 20 Hz tick Top Bar проверяет `getReactiveLevel()` и вызывает `ensureArtworkAnimation()`; self-test подтверждает sleep/wake без изменения параметров.
2. **Emissive bloom вместо размытия.** JUCE не даёт дешёвого runtime blur, поэтому карты горячих пикселей размываются офлайн (`σ 4 + 14`), постерризуются до 4/3 бит и вшиваются как `527×486` RGBA. Это даёт живое разгорание фактуры без пятна на рыцаре.
3. **Underglow без обводки.** 8 слоёв рисуются под непрозрачной плитой; снаружи видна только мягкая кайма, внутри — ничего.
4. **Чистая шапка крутилки.** Внешнее рифление (`r >= 0.78R`) и белая риска защищены маской; гейт меряет медианы четырёх секторов (`0.0/255`).
5. **REGISTER +20%.** Увеличенный рычаг расширяет компонент вправо до подписей; hitbox `RAW/SMART/CHORD` по-прежнему берётся из `layout.json`, а bore закрыт втулкой и шарниром.
6. **Top Bar.** `ADVANCED` остаётся заглушкой 5B; `MIX`/`OUT` показывают значения при hover/drag, иконки строго квадратные, copy-flash работает на 60 Hz и возвращается на 20 Hz.
7. **Undo в офлайн-тесте.** APVTS сбрасывает значения по таймеру; `--self-test` использует `JUCE_MODAL_LOOPS_PERMITTED=1` и прокручивает очередь.
8. **Мипы 2× для плит.** Источник `1054×972` меньше `2×` при 150%; кэш возвращает максимальный мип `1024 px` без апскейла. Bloom `527×486` честно апскейлится до плиты, но это размытая карта — артефактов нет.
9. **Windows deploy.** Выполняется после сборки: Ableton закрыт, `--system`, сверка MD5, проверка отсутствия per-user дубля.

---

## 5. Синхронизация SDD и вопросы к Архитектору

### 5.1 Синхронизация

- `docs/SPEC.md` — `250` строк, ровно `7` разделов, только As-Is: `v0.4.0`, SSE2, bloom, clean cap, `REGISTER +20%`, Top Bar grid, `27/27`.
- `TODO.md` — блок `4B` удалён; остались `5A/5B` (`Advanced`, Codex, About, MIDI CC Learn), `6` (релиз) и блокер Заказчика.
- `CHANGELOG.md` — добавлены записи `4B-fix` (wake, bloom, cap, lever/pivot, Top Bar, splash, `27/27`).
- `user/` не изменялся; DSP-математика `src/dsp/` не менялась.
- `assets/` расширен тремя bloom PNG; бюджет `4.0284 MiB` (`<= 4.3 MiB`).

### 5.2 Вопросы к Архитектору

1. Подтвердить визуальную приёмку обновлённых листов (`ui_4b_states_and_topbar.png`, `ui_4b_controls_and_scales.png`).
2. Подтвердить поведение `ADVANCED`-заглушки до 5B.
3. Подтвердить, что при 150% допустим максимальный мип `1024 px` для full-plate (`1054×972`) без апскейла.
4. Подтвердить живой тест `v0.4.0` в Ableton Live после повторного деплоя: bloom, чистые крутилки, `REGISTER`, Top Bar и copy-flash.
