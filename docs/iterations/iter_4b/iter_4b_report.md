# Итерация 4B — Отчёт: боевой лицевой UI, Top System Bar, v2-крутилка, 3-поз. REGISTER, underglow, Editor readout, Init и preset reset (4B-fix3)

**Проект:** TENEBRAE by FEDOROV  
**Дата:** 2026-12-14  
**Фаза:** `B` (боевой C++20 / JUCE 7)  
**Ветка:** `main`  
**Commit:** актуальный хэш: `git log -1 --format=%h` (коммит содержит этот файл)

---

## 1. Executive Summary

| Гейт | Статус | Ключевая цифра / факт |
| :--- | :--- | :--- |
| Валидация 4B / 4B-fix3 | `PASS` | `36/36` гейтов (`validation_iter_4b.json`) |
| SSE2 Null Test | `PASS` | `max_abs_diff = 0.0` |
| SSE2 Silence | `PASS` | `worst_peak_db = -1000` (`< -120 dBFS`) |
| SSE2 HIIR phase | `PASS` | comb `0.0562 dB` (`< 0.5 dB`) |
| SSE2 Dead-Control | `PASS` | `48/48` |
| SSE2 Multi-SR × Block | `PASS` | `25/25`, `0` NaN/Inf |
| CPU @ 96 kHz, full 4x | `PASS` | Mono `0.02799` (`< 0.032`), Dual `0.05407` (`< 0.07`) |
| Hibernation | `PASS` | speedup `101.05x` (`>= 3x`) |
| 14 пресетов | `PASS` | `14/14`, peak `-0.100…-7.366 dBFS`, `non_finite=0` |
| UI self-test | `PASS` | Undo/Redo, A/B, Mix Lock, `Init`, preset-value reset, skull wake |
| 4 стадии | `PASS` | body diff `9.038 / 5.973 / 2.877` (`> 2.0`) |
| `FUZZ` / `REGISTER` / футсвич | `PASS` | diffs `0.059/0.062`, `0.114/0.122`, press `0.270` |
| Emissive bloom | `PASS` | 3 × `527×486`, coverage `7.5–7.9 %`, `84–88 KB` each |
| v2 knob texture | `PASS` | `knob_tenebrae_flat_v2`, sector `15.667`, centre `0.432 px`, angle `0.029°`, holes `0` |
| REGISTER 3-pos | `PASS` | nut alignment `0.0 px`, holes `0`, bore mean `98.1–126.5` |
| Gaussian underglow | `PASS` | `240×180 L`, σ `56 px`, border `0.0`, max step `0.0196` |
| Editor readout | `PASS` | `TIGHT: 50 %`, bounds `[186,170,84,19]`, 0 clip |
| Preset `*` / `v` | `PASS` | dedicated slots, gap bright px `0` |
| Undo/Redo lamps | `PASS` | 20 Hz poll of `canUndo/canRedo`, first gesture lights them |
| `Init` + double-click | `PASS` | immutable first preset; reset to loaded preset value |
| Top Bar grid | `PASS` | brand `118 px`, preset `196 px`, A/B flip diff `12.01`, square icons |
| JUCE splash | `PASS` | `JUCE_DISPLAY_SPLASH_SCREEN=0`, `JUCE_REPORT_APP_USAGE=0` |
| Масштабы `85/100/150%` | `PASS` | первый кадр непустой, `816×612 / 960×720 / 1440×1080` |
| UTF-8 audit | `PASS` | `0` raw non-ASCII literals |
| Бюджет `assets/` | `PASS` | `4 376 388 B` = `4.1736 MiB` (`<= 4.35 MiB`) |
| Windows x64 `v0.4.0` | `PASS` | `0` MinGW DLL, 3 экспорта, stripped |
| Windows deploy | `PASS` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, MD5 совпал |

**Главный вывод:** 4B-fix3 принят заказчиком в Ableton Live. v2-крутилка сохранена 1-в-1 по текстуре, 3-позиционный `REGISTER` собран из цельных спрайтов, underglow заменён Gaussian-маской, readout вынесен на уровень редактора, Top Bar получил слоты `*`/`v`, `Init` добавлен первым, Undo/Redo корректно зажигаются, double-click возвращает значение текущего пресета. DSP-регрессия не изменилась.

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
- **4B-fix2:** удалена растянутая на `1.2%` обводка и 8-слойные прямоугольники. Вместо них:
  - `drawUnderglow()` — `pedal_underglow.png` `240×180 L`, Gaussian `σ 14` в четверть-разрешении (`56 px` на `960×720`), мягкая альфа `0.14 + reactive*0.24`, край строго `0.0`;
  - `drawEmissiveBloom()` — три PNG-карты горячих янтарно-оранжево-красных пикселей брони, лавы, огня и глазниц, размытые двумя Gaussian (`σ = 4` и `14 px`) и наложенные поверх плиты с альфой `reactive`.
- **4B-fix:** `TopSystemBar` 20 Hz tick проверяет `getReactiveLevel() > 1e-4` и вызывает `ensureArtworkAnimation()`; 60 FPS таймер просыпается без трогания параметров.
- Snapshot-хук `setSnapshotState` мгновенно фиксирует стадию и реактивный уровень, отключая таймер.

### 2.4 Контролы

| Контрол | Реализация |
| :--- | :--- |
| 6 крутилок | тень + вращаемый v2 `knob_tenebrae.png`; `-135..+135°`; bounds `+8 px`; hover outline `+10% / 1.5 px` (варианты 3–15% / 1–2 px в `knob_outline_variants.png`) |
| Шапка крутилки | **4B-fix2:** оригинальная пескоструйная текстура v2 и рифление сохранены 1-в-1; только alpha cleanup, fill holes, RANSAC-центровка и доводка риски |
| `FUZZ MODE` | 3 жёстких детента `-34.055 / +0.260 / +34.175°`, `0 ms`, `26 px/step`, клик циклирует |
| `REGISTER` | **4B-fix2:** цельные `sw_pos_{up,center,down}.png` `256×256` с гайкой и шарниром, общий масштаб `+1.5 px` к запечённой гайке; RAW↔CHORD кроссфейд `55 ms` через center |
| Футсвичи | Родное кольцо + тёмно-стальная подложка + `fs_button`; `scale 0.955`, `dy +1.1 px`, brightness `0.84`; `ADV_BOIL_LATCH=false` = momentary |
| LED | Аддитивное ядро + радиальное гало, `alpha=0` до края, hitTest по линзе |
| Top Bar | **4B-fix2:** бренд `84 px`, divider `102`, preset `186 px` со слотами `[name 8 | * 12 | gap 4 | v 18 | pad 6]`, A/B крупнее + flip-стрелка, readout MIX/OUT через Editor overlay |

### 2.5 Пресеты, A/B, Mix Lock, масштаб

- `PresetManager` ставит первым неизменяемый `Init` (registry defaults), затем 14 заводских снимков `presets_4b.json`; пользовательские — `PropertiesFile` под `userPreset::<name>`.
- A/B — два полных `ValueTree`-снимка APVTS; **4B-fix:** кнопка копирования запускает 420 ms copy-flash; **4B-fix3:** 20 Hz tick обновляет лампы Undo/Redo, а double-click любого контрола возвращает значение текущего пресета.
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

### 2.8 4B-fix2 — новые ассеты и Editor readout

| Узел | Реализация |
| :--- | :--- |
| Knob v2 | `user/pedal/knob_tenebrae_flat_v2.png`, largest-component alpha, `binary_fill_holes`, RANSAC + marker rotation; никакой синтетической заливки шапки |
| Toggle 3-pos | 1×3 sheet split by alpha gaps, per-sprite distance-transform centre, common `nut_diameter` scale, sub-pixel `(0.5,0.5)` shift -> `(128,128)` |
| Underglow | `pedal_underglow.png` `240×180 L`, fill-holes silhouette, Gaussian `σ 14` quarter = `56 px` canvas, edge fade to zero |
| Readout | `KnobReadoutOverlay` child of Editor, `setInterceptsMouseClicks(false,false)`, 30 Hz poller, dynamic width, gold frame, above knob or below Top Bar |
| Top Bar | brand `84 px`, divider rolled back to `102` (−22 px from 124), preset `186 px` (−20% from 232), freed space distributed as inter-group air, ellipsis + dedicated star/chevron slots, `flipLeft` copy arrow |

### 2.9 4B-fix3 — Undo-лампы, Init и double-click

| Узел | Реализация |
| :--- | :--- |
| Undo/Redo lamps | В 20 Hz `TopSystemBar::timerCallback` добавлен poll `canUndo/canRedo`; лампы зажигаются после первого же изменения, в том числе после загрузки и A/B |
| Init preset | `PresetManager::load()` вставляет `Init` индексом `0` из `kParamSpecs[].defaultValue`; `saveUserPreset("Init")` и `userPreset::Init` отбрасываются |
| Preset reset | `PresetManager::valueForParameter(id, out)` читает снимок текущего пресета; провайдер прокинут в 6 крутилок, `FUZZ`, `MIX/OUT`, `REGISTER`, футсвичи; fallback — registry default |
| Gesture path | Double-click использует `ParameterAttachment::setValueAsCompleteGesture`, поэтому сброс остаётся одним шагом Undo |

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
| RTF @ 96 kHz, full 4x, Mono Sum | `0.027991` | `< 0.032` |
| RTF Dual Mono | `0.054072` | `< 0.07` |
| Hibernation speedup | `101.05x` | `>= 3x` |

### 3.2 UI и пресеты

| Метрика | Значение |
| :--- | :--- |
| 4 стадии, body mean-abs diff | `v1→boil 8.729`, `boil→eclipse 5.757`, `eclipse→skull 3.076` |
| `FUZZ` diffs | `BOIL→SUB 0.058971`, `SUB→FOLD 0.062119` |
| `REGISTER` diffs | `RAW→SMART 0.113652`, `SMART→CHORD 0.122320` |
| Футсвич UP→PRESSED | `0.270427` |
| REGISTER bore mean (3 states) | `98.113 / 118.132 / 126.512` |
| Toggle nut alignment | `0.0 px`, holes `0`, no black bore |
| v2 knob | `sector_uniformity 15.667`, centre `0.432 px`, angle `0.029°` |
| Underglow | `240×180`, `4 319 B`, `max_step_canvas 0.019608`, border `0.0` |
| Readout `TIGHT` | `TIGHT: 50 %`, bounds `[186,170,84,19]` |
| Preset slots | star `[440,10,12,28]`, arrow `[456,10,18,28]`, gap bright `0` |
| A/B arrow flip diff | `12.011054` |
| Clean cap sector uniformity | `0.0/255` |
| Emissive bloom | boil `88 470 B` / eclipse `83 426 B` / skull `83 807 B`; coverage `0.0795 / 0.0748 / 0.0749` |
| Snapshot wake test | `timer_slept=true`, `timer_woke=true` |
| Init / reset self-test | `init_preset=true`, `preset_value_reset=true`, `preset_count=15` |
| Масштабы | `816×612`, `960×720`, `1440×1080`; все кадры непустые |
| Шрифты первого кадра | `EBGaramond12-Bold`, `UISans-Regular`, `UISans-Bold` |
| UTF-8 нарушения | `0` |
| Бюджет `assets/` | `4 376 388 B` = `4.1736 MiB` |
| 14 пресетов peak | `-0.100 … -7.366 dBFS`, `non_finite=0` |
| JUCE splash green px | `0` |

### 3.3 Сводные листы

| Артефакт | Размер | Байт | pixel std | unique colours |
| :--- | :--- | ---: | ---: | ---: |
| `ui_4b_states_and_topbar.png` | `1996×1840` | `3 735 825` | `33.820` | `209 850` |
| `ui_4b_controls_and_scales.png` | `1466×2118` | `1 738 878` | `33.342` | `111 620` |

Top Bar в листе — `2×` кроп с активным `B`, dirty `*` и развёрнутой стрелкой; добавлен `2×` кроп необрезанного readout над `TIGHT`. В контрольном листе — `3×` кропы v2-крутилки, 3-поз. `REGISTER`, `FUZZ` hover и readout.

### 3.4 Windows x64 `v0.4.0`

| Метрика | Значение |
| :--- | :--- |
| VST3 | `11 130 858 B`, MD5 `92bbc47a9efda0f470d99742082e7efc` |
| Standalone | `12 340 312 B`, MD5 `68d9c3a7c5a26fafbd1c561d8f9c5aa9` |
| DLL dependencies | `17` системных, `0` MinGW (`libstdc++/libgcc/libwinpthread`) |
| Экспорты | `ExitDll`, `GetPluginFactory`, `InitDll` |
| Strip | `stripped to external PDB` |
| Deploy | `--system` OK; source/dest MD5 `92bbc47a…`; per-user дубль отсутствует |

### 3.5 Артефакты

| Артефакт | Путь |
| :--- | :--- |
| Валидация | `docs/iterations/iter_4b/plots/validation_iter_4b.json` |
| 4 стадии + Top Bar | `docs/iterations/iter_4b/plots/ui_4b_states_and_topbar.png` |
| Контролы + масштабы | `docs/iterations/iter_4b/plots/ui_4b_controls_and_scales.png` |
| Варианты обводки | `docs/iterations/iter_4b/plots/knob_outline_variants.png` |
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

- `docs/SPEC.md` — `245` строк, ровно `7` разделов, только As-Is: `v0.4.0`, SSE2, v2 knob, `sw_pos_*`, underglow, readout, `Init` + preset reset, `36/36`.
- `TODO.md` — блок `4B` удалён; остались `5A/5B` (`Advanced`, Codex, About, MIDI CC Learn), `6` (релиз) и блокер Заказчика.
- `CHANGELOG.md` — добавлены записи `4B-fix3` (Undo-лампы, `Init`, preset double-click, `36/36`).
- `user/` не изменялся; DSP-математика `src/dsp/` не менялась; живой тест `v0.4.0` в Ableton Live принят заказчиком.
- `assets/` обновлён: v2 knob, 3 `sw_pos_*` вместо `sw_lever_*`, `pedal_underglow.png`; бюджет `4.1736 MiB` (`<= 4.35 MiB`).

### 5.2 Вопросы к Архитектору

1. Подтвердить визуальную приёмку обновлённых листов (`ui_4b_states_and_topbar.png`, `ui_4b_controls_and_scales.png`).
2. Подтвердить поведение `ADVANCED`-заглушки до 5B.
3. Подтвердить, что при 150% допустим максимальный мип `1024 px` для full-plate (`1054×972`) без апскейла.
4. ~~Подтвердить живой тест `v0.4.0` в Ableton Live~~ — **APPROVED** заказчиком: Undo-лампы, `Init`, preset double-click, v2-крутилки, 3-поз. `REGISTER`, underglow, readout и Top Bar приняты.
