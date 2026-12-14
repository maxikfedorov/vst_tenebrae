# Итерация 5A — Отчёт: калибровка 7 полотен Караваджо и About-баннера, геометрия `AdvancedDrawer` (5 вкладок, 36 контролов), RFC 5B и числовые мокапы (Фаза A)

**Проект:** TENEBRAE by FEDOROV  
**Дата:** 2026-12-14  
**Фаза:** `A` (ассеты, контракт, RFC, Python-мокапы; боевой C++ и `CMakeLists.txt` не изменялись)  
**Ветка:** `main`  
**Коммит:** `feat(iter-5a): calibrate 7 Caravaggio codex paintings and about banner, design Advanced drawer layout, MIDI CC RFC and mockups` (родитель `8ab33cbf6449009b5b5499bf1389e7db4e94be67`)

---

## 1. Executive Summary

| Гейт | Статус | Ключевая цифра / факт |
| :--- | :--- | :--- |
| Валидация 5A (`validate_iter_5a.py`) | `PASS` | `8/8` гейтов (`validation_iter_5a.json`) |
| Калибровка 5A (`calibrate_media_5a.py`) | `PASS` | `9/9` гейтов (`7` codex + `1` banner + `1` budget) |
| `codex_7_assets_audit` | `PASS` | `7/7` файлов `384×384 RGB`; `bytes 29 130…45 596`; `luma_std 26.275…44.948`; `edge_ring 14.211…30.388 < 45` |
| `about_banner_audit` | `PASS` | `930×255 RGB`, аспект `3.647059` (`620/170 ± 0.01`), `83 657 B`, `std 42.65` |
| `assets_budget_5a` | `PASS` | `4 791 601 B` = **`4.5696 MiB`** (`<= 4.65 MiB`, запас `84 277 B`) |
| `registry_36_parity` | `PASS` | `36/36` (`35 ADV_*` + `SYS_MIDI_CHANNEL`), вкладки `8/7/8/7/6`, `0` дублей / пропусков / лишних |
| `drawer_geometry_and_air` | `PASS` | `top_y = 304`, воздух `10.352 px`, `0` пересечений, air `12/10/7/16 px`, `Font Floor >= 10/11.5`, контраст active `9.635…13.301:1`, dim `5.628:1` |
| `advanced_contract_completeness` | `PASS` | spotlight 5 вкладок точен, dim-правила Tab I–IV и Tab III по `BOIL/SUB/FOLD`, динамический Codex Tab III, тексты About |
| `mockup_collages_numeric` | `PASS` | 2 листа `1976×1586`: `std 26.999 / 28.458`, `unique 78 282 / 131 788`, min tile diff `3.913` |
| `phase_a_no_cpp_changes` | `PASS` | `src/dsp`, `src/processor`, `src/ui`, `src/cli`, `CMakeLists.txt` — `0` изменений |
| `user/` read-only | `PASS` | Источники только читались через `PIL.Image.open`; `user/` не изменялся |

**Главный вывод:** 5A полностью закрывает подготовительную фазу для `5B`: 7 полотен Караваджо и `About`-баннер откалиброваны в TrueColor RGB JPEG и укладываются в бюджет `4.5696 MiB`; каноническая геометрия шторки `Advanced` (5 вкладок, `36/36` контролов реестра, 3 info-ячейки, Codex Canvas, spotlight, `AboutOverlay`) зафиксирована в `assets/advanced_layout.json`; RFC `iter_5a_adv_rfc_5b.md` задаёт точный C++20/JUCE 7 контракт `AdvancedDrawer`, `AboutOverlay` и lock-free `MidiCcRouter`; два числовых мокап-листа готовы к визуальной приёмке Заказчика.

---

## 2. Архитектурные и технические решения

### 2.1 Калибровка медиа (`src/scripts/calibrate_media_5a.py`)

- Формат определяется по контейнеру через `PIL.Image.open(...).format`, а не по расширению: все `user/media/codex/*.jpeg` и `05_about_banner.jpeg` фактически являются **PNG RGBA** (`2048×2048` / `3061×1312`).
- Альфа композитится на обсидиан `#0D0B0A` (для исходников `alpha = 255`, результат идентичен прямому RGB, но контракт соблюдён для любых будущих RGBA).
- **Codex:** центральный квадратный кроп (для квадратных `2048×2048` — no-op), `LANCZOS` → `384×384`, сохранение TrueColor RGB JPEG (`quality=84`, `subsampling=0`, `optimize=True`). Аудит после повторного открытия: `mode == "RGB"`, размер `384×384`, `luma_std > 20`, средняя яркость внешнего 10-px ободка `< 45/255`.
- **About-баннер:** целевой аспект `620/170 = 3.647`; исходник `3061×1312` (`2.333`) шире по высоте, поэтому сохраняется полная ширина `3061` и вырезается центральная по Y полоса высотой `839 px` (`y = 236…1074`), затем `LANCZOS` → `930×255` (`150%` HiDPI для `620×170`), JPEG `quality=86`, `subsampling=0`, `optimize=True`.
- Бюджет `assets/` считается по фактическим файлам после записи `advanced_layout.json`; группы: `fonts`, `json`, `codex`, `about_banner`, `legacy_raster`.

### 2.2 7 полотен Караваджо

| Выход (`assets/`) | Источник (`user/media/codex/`, факт. PNG) | Размер | Байт | `luma_std` | `edge_ring_10px` |
| :--- | :--- | :--- | ---: | ---: | ---: |
| `codex_tab1_di_sculpt.jpg` | `10_codex_tab1_di_sculpt.jpeg` | `384×384` | `29 130` | `35.063` | `19.602` |
| `codex_tab2_clank.jpg` | `11_codex_tab2_clank.jpeg` | `384×384` | `45 596` | `40.693` | `28.986` |
| `codex_tab3_boil.jpg` | `12_codex_tab3_boil.jpeg` | `384×384` | `39 726` | `26.275` | `28.974` |
| `codex_tab3_sub.jpg` | `13_codex_tab3_sub.jpeg` | `384×384` | `38 522` | `34.478` | `24.967` |
| `codex_tab3_fold.jpg` | `14_codex_tab3_fold.jpeg` | `384×384` | `39 351` | `40.123` | `29.731` |
| `codex_tab4_register.jpg` | `15_codex_tab4_register.jpeg` | `384×384` | `38 493` | `44.948` | `14.211` |
| `codex_tab5_amp_interface.jpg` | `16_codex_tab5_amp_interface.jpeg` | `384×384` | `42 972` | `33.670` | `30.388` |

Сумма 7 полотен: **`273 790 B`**. Искусственная виньетка не понадобилась: все исходники уже имеют тёмный 10-px ободок (`14.2…30.4 < 45`), поэтому сохранена оригинальная живопись без дополнительного затемнения.

### 2.3 Каноническая геометрия `assets/advanced_layout.json`

Схема `tenebrae.advanced_layout/1` генерируется воспроизводимо из `calibrate_media_5a.py` на основе парсинга `docs/PARAMETER_REGISTRY.md` (имена, типы, диапазоны, defaults, units, physical role).

| Узел | Решение |
| :--- | :--- |
| Контейнер шторки | `[0, 304, 960, 416]`; золотая линия `1 px #8A6D3B` на `y = 304`; тень вверх `10 px` (`294…304`); чистый воздух до запечённых подписей `TIGHT..CORE` (`bottom_y = 293.648`) — **`10.352 px`** (`>= 10`). |
| Полоса вкладок | `5` вкладок `170×36`, `y = 305`, шаг `172` (`gap 2`), диапазон `16…874`; кнопка закрытия `28×28` в `[916, 309]`; подписи `UISans Bold 11.5 px`, все ширины влезают с запасом (`III. BOIL & FUZZ = 87.3 px` при ширине `170`). |
| Сетка карточек | Левая зона `[16, 350, 660, 358]`: `4×2`, карточка `157.5×174`, зазоры `10 px`. Внутри: label `y+12 h16` (`11.5 Bold`), контрол `y+38 h56` (`Ø56` крутилка / селектор), значение `y+101 h17` (`11.5 Regular`), подсказка `y+132 h14` (`10.0`), мини-бар `y+154 h4`. Воздух: top `12`, label→control `10`, control→value `7`, bottom `16` (`>= 7/5/6`). |
| 36 контролов | Tab I `8` карточек; Tab II `7` + info `CLANK READOUT`; Tab III `8`; Tab IV `7` + info `LIVE BRAIN MONITOR`; Tab V `6` + объединённая info-ячейка `MIDI CC LEARN MAP` (`325×174`, `span=2`). Типы: `27 Float` (крутилки), `3 Bool` (тумблеры), `6 Choice` (сегменты/сетка/дропдаун). |
| Codex Canvas | Изображение `[694, 350, 248, 248]`, рамка `#6E5834` `[693, 349, 250, 250]`; подпись `[694, 608, 248, 96]`: заголовок `EBGaramond12-Bold 15 px #D8B878`, 2–3 строки `UISans Regular 11.5 px #C8BCAA`. Tab III: `modes[BOIL/SUB/FOLD]` → `codex_tab3_{boil,sub,fold}.jpg` + свои заголовок/строки. |
| Spotlight | Вуаль `alpha = 0.42`, цвет `#0D0B09`, область `[0, 48, 960, 256]`, круглые вырезы `r = 44 px` вокруг связанных ручек и прямоугольный вырез `[0, 274, 960, 24]` над запечёнными подписями; золотое кольцо `#D8B878` `2 px`. Наборы ручек: I `{TIGHT}`; II `{TIGHT, CLANK, PUSH}`; III `{BOIL, WEIGHT, CORE}`; IV `{TIGHT, CLANK, BOIL, CORE}`; V `{PUSH, CORE}`. |
| Dim-правила | Tab I: `THRESH`/`RELEASE` при `GATE_ENABLE == false`, `DEHUM_VOICE` при `DEHUM_MIX <= 0`; Tab II: `HPF_MANUAL` при `TIGHT_FREQ_LINK == true`; Tab III: `BOIL` → `{SUB_HPF, SUB_OCT_UP, FOLD_SYM}`, `SUB` → `{STARVE_VOLT, SPUTTER_GATE, FOLD_SYM}`, `FOLD` → `{STARVE_VOLT, SPUTTER_GATE, SUB_HPF, SUB_OCT_UP}`; Tab IV monitor при `CORE_REGISTER == RAW`. |
| `AboutOverlay` | Карточка `640×430` по центру (`[160, 145]`), backdrop `alpha 0.72` `#0D0B0A`, фон `#151311`, двойная рамка `#8A6D3B`; баннер `620×170` в `[170, 155]`; `TENEBRAE` `EBGaramond12-Bold 24 px`; подзаголовок, `v0.5.0`, автор, стек `4x HIIR SSE2 · ADAA1 · PolyBLEP · RegisterBrain`, `GNU GPLv3`, ссылка, кнопка `Close` `92×26` в `[434, 518]`. |
| Типографика/контраст | Полы: теги `10.0`, контролы `11.5`, заголовок Codex `15.0`, About title `24.0`; `13` контрастных пар, минимум active `9.635:1`, dim `5.628:1` (`>= 5.5 / 4.5`). |

### 2.4 Числовой валидатор и мокапы (`src/scripts/validate_iter_5a.py`)

- Полностью независимо парсит `PARAMETER_REGISTRY.md` и проверяет `36/36` покрытие с точным порядком карточек по вкладкам.
- Проверяет `0` пересечений карточек/вкладок/кнопки закрытия/Codex/About, выход за границы, воздух, `Font Floor`, ширину каждой подписи/значения/подсказки через реальные метрики `PIL.ImageFont.getlength`, контраст по WCAG и полноту контракта (spotlight, dim, динамический Codex, обязательные тексты About).
- Мокапы строятся из тех же калиброванных ассетов и `advanced_layout.json` (лицевая панель из `bg_tenebrae.jpg`, `pedal_body.png`, `pedal_boil.jpg`, `knob_tenebrae.png`, Top Bar по `layout.json`, шторка/About строго по `advanced_layout.json`): коллажи `mockup_5a_tabs_1_to_3.png` (Tab I, Tab II, Tab III BOIL, Tab III FOLD) и `mockup_5a_tabs_4_5_and_about.png` (Tab IV с монитором, Tab V с CC-картой, About, сетка 7 полотен).

### 2.5 RFC для 5B (`docs/iterations/iter_5a/iter_5a_adv_rfc_5b.md`)

- `AdvancedDrawer`: `220 ms` ease-out cubic, 60 FPS, остановка таймера в покое, `setVisible(isActive)` строго после `addAndMakeVisible`, `ParameterAttachment` + `UndoManager` + `apvts.copyState()`, double-click → значение текущего пресета через `PresetManager::valueForParameter`, плавающий readout, контекстное меню MIDI.
- `MidiCcRouter`: `std::array<std::atomic<int>,128>` (`paramIndex` или `-1`), `std::atomic<int> learnTarget`, `ValueTree MIDI_CC_MAP` вне APVTS, сохранение/восстановление в state плагина и DAW-сессии, `SYS_MIDI_CHANNEL` (`Omni` или `1..16`), `0` аллокаций/мьютексов/`juce::String` в `processBlock`.
- `AboutOverlay`: кликабельный бренд с hover-подчёркиванием, закрытие `Close`/клик вне/`Esc`.
- Зафиксированы обязательные изменения 5B: добавить `assets/advanced_layout.json` в `TENEBRAE_ASSET_FILES`, `VERSION 0.5.0`, `NEEDS_MIDI_INPUT TRUE`/`acceptsMidi() == true`, runbook-инварианты (`fromUTF8`, `TooltipWindow::setOpaque(false)`, `ScopedSaveState` + `Colours::white` перед `drawImage`, сон `RegisterBrain`-монитора в тишине/`RAW`).

---

## 3. Инспекция и метрики

### 3.1 Гейты валидатора (`docs/iterations/iter_5a/plots/validation_iter_5a.json`)

| # | Гейт | Статус | Метрика |
| ---: | :--- | :--- | :--- |
| 1 | `codex_7_assets_audit` | `PASS` | `7/7`; `mode RGB`, `384×384`, `edge 14.211…30.388` |
| 2 | `about_banner_audit` | `PASS` | `930×255 RGB`, аспект `3.647059`, `83 657 B` |
| 3 | `assets_budget_5a` | `PASS` | `4 791 601 B` = `4.5696 MiB` (`<= 4.65`) |
| 4 | `registry_36_parity` | `PASS` | `36/36`, `tab_counts [8,7,8,7,6]`, дублей/пропусков `0` |
| 5 | `drawer_geometry_and_air` | `PASS` | `0` failures, `0` overlaps, `air 12/10/7/16 px` |
| 6 | `advanced_contract_completeness` | `PASS` | `5` spotlight-наборов, `3` режима Tab III, dim-наборы точны |
| 7 | `mockup_collages_numeric` | `PASS` | 2 листа `1976×1586`, `std 26.999 / 28.458` |
| 8 | `phase_a_no_cpp_changes` | `PASS` | `0` изменённых файлов C++/CMake |

### 3.2 Бюджет `assets/`

| Группа | Байт | Доля |
| :--- | ---: | ---: |
| `legacy_raster` (4A/4B PNG/JPEG) | `4 216 018` | `88.00 %` |
| `codex` (7 новых JPEG) | `273 790` | `5.71 %` |
| `about_banner` | `83 657` | `1.75 %` |
| `fonts` (4 TTF) | `150 736` | `3.15 %` |
| `json` (`layout.json` + `advanced_layout.json`) | `67 400` | `1.41 %` |
| **Итого** | **`4 791 601`** | **`4.5696 MiB`** |

Лимит `4.65 MiB = 4 875 878 B`; запас **`84 277 B`** (`0.0804 MiB`).

### 3.3 Геометрия, воздух и контраст

| Параметр | Значение | Требование |
| :--- | :--- | :--- |
| `drawer.bounds` | `[0, 304, 960, 416]` | `top_y = 304` |
| Воздух до подписей верхнего ряда | `10.352 px` (`304 − 293.648`) | `>= 10 px` |
| Вкладки | `5 × [170, 36]`, шаг `172`, `y = 305` | `36 px` высота, `0` overlap |
| Карточка | `157.5 × 174`, зазор `10` | `4×2` в левой зоне `660×358` |
| Крутилка Advanced | `Ø 56 px` | `54…58 px` |
| Воздух карточки | top `12`, label→control `10`, control→value `7`, bottom `16` | `>= 7 / 5 / 6` |
| Codex Canvas | image `[694,350,248,248]`, frame `[693,349,250,250]`, caption `[694,608,248,96]` | без пересечений с левой зоной |
| About | card `[160,145,640,430]`, banner `[170,155,620,170]` | inset `10 px`, центр `(480,360)` |
| Контраст active (мин/макс) | `9.635:1` (info body) … `13.301:1` (card label) | `>= 5.5:1` |
| Контраст dim | `5.628:1` (`#9D8E75` на `#191613`) | `>= 4.5:1` |
| Font Floor | теги `10.0 px`, контролы/подписи `11.5 px`, Codex title `15.0`, About `24.0` | `>= 10 / 11.5` |
| Spotlight | `alpha 0.42`, `hole_radius 44`, вырез подписей `[0,274,960,24]` | верхний ряд видим/кликабелен |

### 3.4 Мокап-коллажи

| Файл | Размер | Байт | `pixel_std` | Уникальных цветов |
| :--- | :--- | ---: | ---: | ---: |
| `docs/iterations/iter_5a/plots/mockup_5a_tabs_1_to_3.png` | `1976×1586` | `1 292 507` | `26.999` | `78 282` |
| `docs/iterations/iter_5a/plots/mockup_5a_tabs_4_5_and_about.png` | `1976×1586` | `1 928 751` | `28.458` | `131 788` |

Средние попиксельные различия соседних экранов: `6.408 / 7.470 / 3.913 / 7.368 / 8.861 / 18.828` (все `> 0.2`, сцены различимы: смена spotlight, картины и dimming).

### 3.5 Артефакты и пути

| Артефакт | Путь |
| :--- | :--- |
| Калибровка JSON | `docs/iterations/iter_5a/plots/calibration_iter_5a.json` |
| Валидация JSON | `docs/iterations/iter_5a/plots/validation_iter_5a.json` |
| Мокапы | `docs/iterations/iter_5a/plots/mockup_5a_tabs_1_to_3.png`, `mockup_5a_tabs_4_5_and_about.png` |
| RFC 5B | `docs/iterations/iter_5a/iter_5a_adv_rfc_5b.md` |
| Скрипты | `src/scripts/calibrate_media_5a.py`, `src/scripts/validate_iter_5a.py` |
| Медиа-ассеты | `assets/codex_*.jpg` (7), `assets/about_banner.jpg` |
| Контракт геометрии | `assets/advanced_layout.json` |
| Временные рендеры | `data/iter_5a/*.png` (gitignored) |

---

## 4. Проблемы, аномалии и Edge Cases

1. **Расширение `.jpeg` ≠ формат.** Все 8 исходников Заказчика — PNG RGBA в контейнере PNG. Калибровщик определяет формат через `PIL.Image.open().format`, композитит альфу на `#0D0B0A`; иначе `Image.convert` по расширению мог бы дать ложные предупреждения/ошибки.
2. **Края полотен уже тёмные.** Исходные `edge_ring_10px` после `384×384` лежат в `14.2…30.4` (порог `< 45`), поэтому искусственная виньетка не добавлялась — сохранена оригинальная фактура Караваджо.
3. **Кадрирование About-баннера.** Исходник `3061×1312` уже целевого аспекта `3.647`; чтобы не потерять забрало/плечи, обрезается только высота по центру (`839 px`) при полной ширине `3061`; аспект результата точный `3.647059`.
4. **Бюджет `assets/` близок к лимиту.** `4.5696 MiB` при лимите `4.65 MiB` (запас `84 277 B`). `advanced_layout.json` в pretty-print занимает `57 767 B`; в 5B новые растровые ассеты не предусмотрены (индикаторы Learn/CC — векторные). При необходимости JSON можно компактить и высвободить ~25–30 KB без потери контракта.
5. **Количество info-ячеек.** Реестровых карточек ровно `36`; info-ячеек три (`Tab II`, `Tab IV`, `Tab V`), причём `MIDI CC LEARN MAP` занимает две ячейки сетки (`span=2`, `325×174`), поэтому `36 + 3`, а не `36 + 4`. Валидаторная классификация исправлена на `36 cards / 3 info`.
6. **Переполнение строки CC Map в мокапе.** При шрифте `10.5 px` строка `CORE_FUZZ_MODE … CC 22` занимала `149.9 px` при ширине половины колонки `143.5 px`. Уменьшено до минимального пола `10.0 px` с отступами `5 px`; добавлен отдельный числовой гейт на ширину каждой привязки.
7. **Divider в About без шрифта.** Элемент `divider` в `about.elements` не содержит `font`; валидатор корректно исключает `divider`/`close` из проверки ширины текста и проверяет только геометрию.
8. **CMake и новые JSON-ассеты.** Текущий `CMakeLists.txt` перечисляет в GLOB `assets/layout.json`, но не `assets/advanced_layout.json` (`*.jpg` уже попадает). Поскольку фаза A запрещает менять `CMakeLists.txt`, требование добавления файла зафиксировано в RFC как первый шаг 5B.
9. **MIDI-вход выключен в текущем плагине.** `acceptsMidi() == false`, `NEEDS_MIDI_INPUT FALSE`. Для реального приёма CC в Ableton в 5B необходимо включить MIDI input; это отражено в RFC и вопросах Архитектору.
10. **Порядок расчёта бюджета.** `calibration_iter_5a.py` сначала пишет `advanced_layout.json`, затем пересчитывает группу `json` и итог, чтобы цифра бюджета не зависела от предыдущего запуска.

---

## 5. Синхронизация SDD и вопросы к Архитектору

### 5.1 Синхронизация

- `docs/SPEC.md` — **`245` строк, ровно `7` разделов**, только As-Is: добавлены 5A медиа-ассеты, `assets/advanced_layout.json`, команды/контракты калибровки и валидации, инварианты `8/8`; боевые `AdvancedDrawer`/`AboutOverlay`/`MidiCcRouter` зафиксированы как **«Не реализовано (5B)»**; бюджет обновлён до `4.5696 MiB` (`<= 4.65`).
- `TODO.md` — блок `5A` удалён; добавлен детальный чеклист `5B` (CMake/версия/MIDI input, `AdvancedDrawer`, Codex Canvas, info-ячейки, `MidiCcRouter`, `AboutOverlay`, `validate_iter_5b.py`/деплой/доки); блоки `6` и блокеры Заказчика сохранены.
- `CHANGELOG.md` — добавлены 6 записей `5A` (калибровка 7 полотен, About-баннер, `advanced_layout.json`, скрипты/валидатор/мокапы, RFC 5B, отчёт/SPEC).
- `user/` не изменялся; `src/dsp/`, `src/processor/`, `src/ui/`, `src/cli/`, `CMakeLists.txt` не изменялись (гейт `phase_a_no_cpp_changes` PASS); Windows-пересборка/деплой в фазе A не выполнялись, т.к. бинарный код не менялся.
- `assets/` обновлён: 7 `codex_*.jpg`, `about_banner.jpg`, `advanced_layout.json`; `layout.json` и 4B-ассеты не тронуты.

### 5.2 Вопросы к Архитектору

1. Подтвердить визуальную приёмку двух мокап-листов (`mockup_5a_tabs_1_to_3.png`, `mockup_5a_tabs_4_5_and_about.png`) и канонической геометрии `assets/advanced_layout.json` (в т.ч. карточки `157.5×174`, `Ø56` крутилка, Codex `248×248`).
2. Подтвердить включение `NEEDS_MIDI_INPUT TRUE` / `acceptsMidi() == true` в 5B (нужно для реального приёма CC в Ableton Live; математика звука не меняется).
3. Подтвердить, что индикаторы Learn и точки привязки CC в 5B остаются векторными (без новых растровых ассетов, бюджет `<= 4.65 MiB`).
4. Подтвердить, что `MidiCcRouter` обновляет параметры через `setValueNotifyingHost` на аудиопотоке по эталону `vst_glitch_knight`, либо потребовать message-thread очередь (изменит контракт §3.2 RFC).
5. Подтвердить, что `MIDI_CC_MAP` хранится как отдельный дочерний `ValueTree` состояния плагина (вне APVTS) и является глобальным для плагина, а не частью пользовательских пресетов.
6. Подтвердить целесообразность компактной сериализации `advanced_layout.json` в 5B, если потребуется дополнительный запас бюджета `assets/`.
