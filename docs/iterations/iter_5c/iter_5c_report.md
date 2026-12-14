# Итерация 5C — Отчёт: 2-парная реактивная логика (`boil_v2`), мягкий feathered Spotlight, подсветка слов `FUZZ MODE`, `User` пресеты и Windows VST3 `v0.5.5`

**Проект:** TENEBRAE by FEDOROV  
**Дата:** 2026-12-14  
**Фаза:** `C` (предрелизная полировка UI, оптимизация скольжения, Windows x64 VST3/Standalone `v0.5.5`)  
**Ветка:** `main`  
**Коммит:** `fix(iter-5c): add boil_v2 2-pair reactive logic, smooth buffered drawer, feathered Spotlight fix, FUZZ word highlight and User presets submenu` (родитель `0c5c284c7acc91e4dc0adb6d1e95288406659efc`)

---

## 1. Executive Summary

| Гейт | Статус | Ключевая цифра / факт |
| :--- | :--- | :--- |
| Валидация 5C (`validate_iter_5c.py`) | `PASS` | **`29/29`** гейтов (`docs/iterations/iter_5c/plots/validation_iter_5c.json`) |
| `boil_v2_calibration_and_2pair_logic` | `PASS` | residual `0.0891 px`; `BOIL_ON && !CLANK_ON` → `boil` в `BOIL/SUB/FOLD` (body diff `0.0`), `CLANK+BOIL` → `eclipse`; пик `boil` diff `5.481`, пик `eclipse` diff `3.559`; asset diff `5.444` |
| `spotlight_changes_per_tab_5_of_5` | `PASS` | 5/5 разных паттернов, min pair diff `1.512`, `Tab IV vs III 2.272`, `Tab V vs III 1.807`; band error `1.42 < 3.0`; quarter-res `240×64`, `3` box passes `r=5` |
| `fuzz_mode_word_highlight_3_states` | `PASS` | active/inactive diff `48.891 / 50.127 / 48.593`; dot diff `>=24.6`; 3 bbox не пересекаются и не задевают крутилку |
| `tab5_stack_order_and_latch_labels` | `PASS` | `Clank → Boil / Boil → Clank / Parallel`: `22 px`, gap `4`, padding `>=29.297 px`; `Momentary / Latch`: padding `6.211 px`, `0` обрезки |
| `drawer_slide_no_resized_buffered` | `PASS` | `170 ms`; `timerCallback()` без `resized()`/`setBounds()`; `setBufferedToImage(true)` во время хода и `false` после; self-test подтверждает оба состояния |
| `user_presets_submenu_self_test` | `PASS` | `Init` / `14 factory` / `User` разделены; save → in User → load → cleanup self-test `true`; factory-список не повреждён |
| `no_modal_loops_in_vst3` | `PASS` | `JUCE_MODAL_LOOPS_PERMITTED=1` только у `tenebrae_ui_snapshot`; `runDispatchLoopUntil` отсутствует в `tenebrae_ui` |
| `assets_budget_le_5p0_mib` | `PASS` | `5 125 504 B` = **`4.8881 MiB`** (`<= 5.0 MiB`); `boil_v2` группа `361 593 B` |
| DSP SSE2 регрессия (8 гейтов) | `PASS` | Null `0.0`; Silence `-1000 dBFS`; HIIR `0.056242 dB`; Dead-Control `48/48`; Multi-SR `25/25`; RTF `0.028209` mono / `0.054029` dual; hibernation `99.87x` |
| UTF-8 / JUCE splash / MIDI / UI runbook | `PASS` | `utf8_violations = []`; `juce_splash = 0`; `rt_safe_midi_contract`, `ui_runbook_contract` PASS |
| `ui_self_test_all` / `midi_cc_end_to_end` | `PASS` | `36/36` Advanced контролов; 25 boolean-полей self-test `true`; MIDI `CC20 → CORE_TIGHT`, snapshot/APVTS `100`, 48 ID |
| Реальные рендеры и коллажи | `PASS` | 22 состояния nonblank; `ui_5c_2pair_and_fuzz_words.png` `1976×1961`; `ui_5c_spotlight_and_tab5.png` `1976×802`; 150% `1440×1080` |
| Windows x64 `v0.5.5` | `PASS` | VST3 `12 041 706 B` MD5 `252b8f0f917287f89a1fde0451d5b066`; Standalone `13 245 528 B` MD5 `a781e2fe3094cdda7fcad02ad36ce250`; `0` MinGW DLL, `3` экспорта, stripped; deploy system MD5 совпал |

**Главный вывод:** 5C завершает предрелизную полировку UI: `boil_v2` подключён строго по 2-парной логике без зависимости от `FUZZ MODE`, `SpotlightOverlay` переписан на мягкую feathered-маску и исправлен баг залипания на Tab III, скольжение шторки стало буферизованным `170 ms` без `resized()` в таймере, добавлены подсветка слов `FUZZ MODE`, новые подписи Tab V и подменю `User` пресетов. DSP-математика `src/dsp/` и `user/` не изменялись; все SSE2- и Windows-гейты зелёные.

---

## 2. Архитектурные и технические решения

### 2.1 Калибровка `boil_v2` и координаты слов `FUZZ MODE`

- `src/scripts/calibrate_assets.py`: `VARIANTS` расширен `boil_v2 = user/pedal/pedal_frame_boil_v2.png`; используется та же субпиксельная регистрация к `pedal_frame_v1.png` (исключение центрального рыцаря и label-полос), residual **`0.0891 px < 0.1`**.
- Выходы: `assets/pedal_boil_v2.jpg` (`1054×972`, RGB JPEG `q=86`, `subsampling=0`, `268 289 B`) и `assets/pedal_boil_v2_bloom.png` (`527×486` RGBA, `σ 4 + 14`, `93 304 B`). `pedal_boil_v2.jpg` получает альфу `pedal_body.png` в `SpriteMipCache::loadAll()` так же, как остальные full-plate JPEG.
- Детекция слов `BOIL / SUB / FOLD`: яркостная маска вокруг `FUZZ MODE` (`r 70..165`, `|angle| <= 65°`), исключение 3 белых точек (радиус `9 px`), горизонтальная дилатация `(3,9)`, 3 компоненты сортируются по `x` → `BOIL`, `SUB`, `FOLD`; координаты переводятся `frame_to_canvas()`. В `layout.json` записаны `fuzz_mode_word_rects[3]` и `fuzz_mode_dot_centers[3]`.
- Численные гейты калибровки: `boil_v2_registration_residual_lt_0p1`, `fuzz_mode_word_rects_valid` (3 прямоугольника, попарно без пересечений, не пересекают окружность крутилки, `BOIL` слева, `FOLD` справа), `emissive_bloom_4_states`, `assets_budget_le_5p0mb`.

### 2.2 Чистая 2-парная логика корпуса

- `computeTargetState()`: `!CORE_BOIL_ON → "v1"` (включая clank-only); `CORE_BOIL_ON && !CORE_CLANK_ON → "boil"`; `CORE_BOIL_ON && CORE_CLANK_ON → "eclipse"`. `CORE_FUZZ_MODE` полностью исключён из выбора базовой стадии.
- `paint()`:
  - `v1`: `pedal_body.png` + янтарный underglow/bloom, череп не рисуется;
  - `boil`: `pedal_boil.jpg` + оранжевый underglow/bloom; при `Reactive Artwork == ON` и `smoothstep(-24,-8 dBFS)` (порог `-12 dBFS`) поверх плавно проявляется `pedal_boil_v2.jpg` (alpha = reactive) + `pedal_boil_v2_bloom.png`;
  - `eclipse`: `pedal_eclipse.jpg` + алый underglow/bloom; на пике поверх плавно проявляется `pedal_skull.jpg` + `pedal_emissive_skull.png`.
- `SpriteMipCache`: синхронно загружены `pedal_boil_v2.jpg`, `pedal_boil_v2_bloom.png`, `pedal_boil_v2.jpg` входит в цикл `applyBodyAlpha`.
- Подсветка слов `FUZZ MODE` (`drawFuzzModeWords`): 2 неактивных слова затемняются `#0B0A08` alpha `0.48` (`expanded(2 px)`); активное слово и точка получают радиальный градиент `#E8A848` alpha `0.24 → #E0662A` alpha `0` — буквы не размываются.

### 2.3 Мягкий feathered `SpotlightOverlay` и исправление залипания

- **Причина бага Tab III:** `AdvancedDrawer::setActiveTab()` перестраивал контролы, но не уведомлял редактор, а `updateDrawerVisibilityState()` вызывался только при open/close. Добавлен `std::function<void(int)> onActiveTabChanged`, редактор в callback синхронно вызывает `spotlightOverlay->setActiveTab(tab)` и обновляет enabled/visible.
- **Feather-маска:** `label_band_cutout` удалён из `advanced_layout.json`, `AdvancedLayoutData` и `SpotlightOverlay`. На смене вкладки строится `juce::Image` `240×64` (четверть области `[0,48,960,256]`): для каждой активной ручки вычисляется вертикально-овальная виньетка (`rx=46`, `ry=66`, центр `knob.center.y + 12`), объединяется `max()`, затем 3 прохода разделимого box blur `r=5` quarter px (эффективно σ≈`5.5` quarter ≈ `22 px` на холсте). Альфа вуали = `0.42 · (1 - cutout)`, цвет `#0D0B09`; в `paint()` изображение растягивается на `veilBounds` с `highResamplingQuality`.
- Тонкие кольца: `1.5 px`, `#D8B878`, alpha `0.85`, радиус `40 px`; верхний ряд и Top Bar остаются кликабельными (`setInterceptsMouseClicks(false, false)`).

### 2.4 Оптимизация скольжения `AdvancedDrawer`

- `applyLayoutSize()` выполняется один раз (конструкция / смена масштаба / смена вкладки), `updateSlidePosition()` двигает окно только через `setTopLeftPosition(0, currentY)`.
- `timerCallback()` больше не вызывает `resized()`/`setBounds()`/`applyBounds()`; длительность `170 ms`, ease-out cubic `1-(1-t)^3`.
- На время скольжения `setSlideBuffered(true)` включает `setBufferedToImage(true)`; по завершении (или `setOpenImmediate`) — `false`. В `PluginEditor::paint()` при активном ходе и `visibilityProgress > 0.55` тяжёлые underglow/bloom временно не перерисовываются.

### 2.5 Подписи Tab V и подменю `User`

- `calibrate_media_5a.py`: `ADV_STACK_ORDER` → `widget="segmented"`, `layout="stack"`, `seg_labels=["Clank → Boil","Boil → Clank","Parallel"]`, `control_rect` высотой `74 px` (`3×22 + 2×4`), padding `>=29.3 px`; `ADV_BOIL_LATCH` → `seg_labels=["Momentary","Latch"]`, расширенный `control_rect` (`x+3`, ширина `151.5`) для padding `6.211 px` при шрифте `11.5 Bold`; `adv_controls.cpp` использует `spec.segLabels` в toggle-ветке и readout.
- `TopSystemBar::PresetBox::showPopup()` переопределён: `Init` → separator → `14` заводских → separator → `addSubMenu("User", userMenu)`; если пользовательских нет — неактивный `(No user presets)`; выбор пункта вызывает `processor.loadPreset(index)` и `bar.refreshState()`. `PresetManager` получил `firstUserIndex()`, `factoryPresetCount()`, `isUserPreset()`, `removeUserPreset()`. Стрелки `<`/`>` по-прежнему листают `Init → Factory → User` за счёт порядка вектора `presets`.

### 2.6 Сборка, версия и валидатор

- `CMakeLists.txt`: `project(Tenebrae VERSION 0.5.5)`; `JUCE_MODAL_LOOPS_PERMITTED=1` удалён из `tenebrae_ui` и оставлен только в `target_compile_definitions(tenebrae_ui_snapshot PRIVATE)`. `adv_controls.cpp` использует hook `setAdvSelfTestWaitHook`, который `tenebrae_ui_snapshot` заполняет `runDispatchLoopUntil()`; production-библиотека не вызывает modal loop API.
- `tenebrae_ui_snapshot`: добавлены `--boil-on 0|1`, `--clank-on 0|1`, статус `v0.5.5`, новые поля self-test (`drawer_slide_*`, `user_preset_*`).
- `validate_iter_5c.py`: 29 гейтов + 2 коллажа (`ui_5c_2pair_and_fuzz_words.png`, `ui_5c_spotlight_and_tab5.png`); бюджеты исторических валидаторов 4A/4B/5A обновлены до `<=5.0 MiB`.
- `AboutOverlay` отображает версию из `advanced_layout.json` (`Version v0.5.5 · Maxim Fedorov (FEDOROV Audio)`).

---

## 3. Инспекция и метрики

### 3.1 Калибровка `boil_v2` и слов `FUZZ MODE`

| Метрика | Значение |
| :--- | ---: |
| `pedal_frame_boil_v2.png` registration `dx / dy / residual` | `+0.0627 / -0.0633 / 0.0891 px` |
| `assets/pedal_boil_v2.jpg` | `1054×972`, RGB JPEG q86, `268 289 B` |
| `assets/pedal_boil_v2_bloom.png` | `527×486`, RGBA, `93 304 B`, hot pixels `32 727`, peak alpha `224` |
| `pedal_boil.jpg` vs `pedal_boil_v2.jpg` mean abs diff | `5.444` |
| `fuzz_mode_word_rects` (`BOIL / SUB / FOLD`, `960×720`) | `[682.496,335.763,24.486,9.794]` / `[721.183,326.459,22.037,9.305]` / `[757.422,335.763,27.914,9.794]` |
| `fuzz_mode_dot_centers` | `[709.134,350.721]`, `[732.046,343.347]`, `[754.735,350.651]` |
| Word/knob clearance | `0` пересечений между словами и с окружностью `FUZZ MODE` (`Ø54.848`) |

### 3.2 2-парная логика (реальные рендеры)

| Состояние | `editor_state` | body diff vs reference |
| :--- | :--- | ---: |
| `BOIL_ON=1, CLANK_ON=0, fuzz=0/1/2` | `boil` / `boil` / `boil` | `0.0` / `0.0` / `0.0` |
| `CLANK_ON=1, BOIL_ON=0, fuzz=0` | `v1` | `0.0` vs `base` |
| `BOIL_ON=1, CLANK_ON=1, fuzz=0/1/2` | `eclipse` / `eclipse` / `eclipse` | `0.0` / `0.0` / `0.0` |
| `boil` vs `eclipse` base | — | `7.458` |
| `boil_peak` vs `boil_base` | пик `boil_v2` | `5.481` |
| `eclipse_peak` vs `eclipse_base` | пик `skull` | `3.559` |
| `boil_peak` vs `eclipse_peak` | — | `8.779` |

### 3.3 Spotlight, слова `FUZZ MODE`, Tab V

| Метрика | Значение |
| :--- | ---: |
| Spotlight pair diffs (`t1__t2`, `t1__t3`, `t1__t4`, `t1__t5`, `t2__t3`, `t2__t4`, `t2__t5`, `t3__t4`, `t3__t5`, `t4__t5`) | `1.512`, `2.597`, `2.014`, `2.102`, `4.051`, `1.793`, `2.270`, `2.272`, `1.807`, `2.763` |
| Uniform arena (`x 0..80, y 250..290`) max error vs predicted veil | `1.42` (`< 3.0`, полоса отсутствует) |
| `BOIL / SUB / FOLD` active mean luma vs inactive | `99.35 vs 50.46` / `102.46 vs 52.33` / `98.20 vs 49.60` |
| Word active/inactive min abs diff | `48.891` / `50.127` / `48.593` |
| Dot crop min diff (active vs inactive) | `25.278` / `28.877` / `24.616` |
| Tab V `STACK ORDER` row height / gap / min padding | `22.0 px` / `4.0 px` / `29.297 px` |
| Tab V `BOIL LATCH` segment width / min padding | `73.75 px` / `6.211 px` |
| Tab V rendered bright px (`stack 0/1/2`, `latch 0/1`) | `422 / 125 / 99`, `149 / 244` |

### 3.4 Валидация 5C, ассеты, DSP, коллажи

| Метрика | Значение |
| :--- | ---: |
| `validate_iter_5c.py` | **`29/29 PASS`** |
| Null / Silence / HIIR phase comb | `0.0` / `-1000 dBFS` / `0.056242 dB` |
| Dead-Control / Multi-SR × Block | `48/48` / `25/25` (`0` NaN/Inf) |
| RTF 96 kHz 4x Mono / Dual | `0.028209` / `0.054029` (`<0.032` / `<0.07`) |
| Hibernation speedup | `99.87x` (`>=3x`) |
| `assets/` итог | `5 125 504 B` = **`4.8881 MiB`** (`<= 5.0 MiB`) |
| Группы ассетов | `legacy 4 216 018`, `boil_v2 361 593`, `codex 273 790`, `about 83 657`, `fonts 150 736`, `json 39 710` |
| `advanced_layout.json` | `29 641 B` (compact) |
| `ui_5c_2pair_and_fuzz_words.png` | `1976×1961`, `3 570 737 B`, std `32.786`, `207 130` цветов |
| `ui_5c_spotlight_and_tab5.png` | `1976×802`, `781 705 B`, std `27.392`, `58 497` цветов |
| 150% HiDPI | `1440×1080`, `44 163` уникальных цветов; `drawer_controls 36` |
| About overlay card diff | `32.835`; `status_utf8 = TENEBRAE v0.5.5 · Live UI · 48 APVTS` |
| Self-test поля | `drawer_slide_buffered/unbuffered_after/buffer_ok = true`; `user_preset_saved/in_user_menu/loaded/factory_intact/cleaned = true` |

### 3.5 Windows x64 `v0.5.5`

| Артефакт | Размер | MD5 | Дополнительно |
| :--- | ---: | :--- | :--- |
| `Tenebrae.vst3` | `12 041 706 B` | `252b8f0f917287f89a1fde0451d5b066` | `PE32+ DLL x86-64 stripped`; `0` MinGW DLL; экспорты `ExitDll`, `GetPluginFactory`, `InitDll`; `JUCE_MODAL_LOOPS_PERMITTED` отсутствует в production-таргетах |
| `Tenebrae.exe` | `13 245 528 B` | `a781e2fe3094cdda7fcad02ad36ce250` | `PE32+ GUI x86-64 stripped` |
| Deploy (`deploy_vst3.sh --system`) | — | source = dest `252b8f0f917287f89a1fde0451d5b066` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`; per-user дубль отсутствует |

Артефакты: `docs/iterations/iter_5c/plots/validation_iter_5c.json`, `docs/iterations/iter_5c/plots/ui_5c_2pair_and_fuzz_words.png`, `docs/iterations/iter_5c/plots/ui_5c_spotlight_and_tab5.png`, `docs/iterations/iter_4a/plots/calibration_iter_4a.json`; реальные рендеры — `data/iter_5c/*.png|json` (gitignored).

---

## 4. Проблемы, аномалии и Edge Cases

1. **Потерянный `alpha` в `measure_hardware()`.** Первый прогон `calibrate_assets.py` упал с `NameError: alpha` при детекции слов `FUZZ MODE`: функция использовала `lum`/`rgb`, но не извлекала альфа-канал. Добавлено `alpha = frame[..., 3]`; детекция дала ровно 3 компоненты слов и 3 точки, гейт `fuzz_mode_word_rects_valid` зелёный.
2. **Пограничный residual `boil_v2`.** Субпиксельная регистрация `pedal_frame_boil_v2.png` дала `0.0891 px` — формально близко к порогу `0.1`, но гейт пройден; зафиксировано честно, без подгонки.
3. **Padding `Momentary` в стандартной карточке.** При шрифте `11.5 Bold` (`61.33 px`) и стандартной ширине `129.5 px` padding был бы `0.71 px < 6 px`. Для `ADV_BOIL_LATCH` расширен `control_rect` до `151.5 px` (`x+3`), что дало `6.211 px`; остальные карточки не затронуты.
4. **`STACK ORDER` не помещался в `56 px`.** Три строки по `22 px` + два зазора по `4 px` требуют `74 px`; `control_rect` для `ADV_STACK_ORDER` увеличен до `74 px`, `hint` остался ниже (`y+134`), пересечений нет.
5. **Залипание Spotlight.** Причина была не в маске, а в отсутствии уведомления редактора при `setActiveTab()`; исправлено callback `onActiveTabChanged` + синхронный `setActiveTab` у overlay. Численный гейт проверяет все 5 вкладок попарно, включая `Tab IV != Tab III`, `Tab V != Tab III`.
6. **Резкая полоса над подписями.** Удалён `label_band_cutout = [0,276,960,22]`; вместо жёсткого `Path` строится quarter-res feather-маска. Гейт проверяет отсутствие ключа в JSON/исходниках и отклонение реального рендера от предсказанной равномерной вуали в области без ручек (`1.42 < 3.0`); область `y>=294` исключена из проверки, т.к. её затемняет тень шторки.
7. **`resized()` в таймере скольжения.** Старый `applyBounds()` вызывал `setBounds()`+`layoutControls()` каждый кадр; заменено на одноразовую раскладку и `setTopLeftPosition()`. `setBufferedToImage(true)` включается только на время скольжения, затем сбрасывается, чтобы hover/контролы работали напрямую; self-test проверяет оба состояния.
8. **Modal loops в production VST3.** Простое удаление `JUCE_MODAL_LOOPS_PERMITTED=1` из `tenebrae_ui` сломало бы `runDispatchLoopUntil()` в self-test контролов. Введён hook `setAdvSelfTestWaitHook`: библиотека по умолчанию использует `juce::Thread::sleep`, а `tenebrae_ui_snapshot` подставляет modal loop; статический гейт проверяет, что макрос есть только у snapshot-таргета.
9. **Бюджет ассетов.** Новые `pedal_boil_v2.jpg` (`268 289 B`) + `pedal_boil_v2_bloom.png` (`93 304 B`) и рост `advanced_layout.json` до `29 641 B` подняли итог до `4.8881 MiB`; утверждённый лимит `5.0 MiB` пройден с запасом `0.1119 MiB`. Исторические валидаторы 4A/4B/5A обновлены под новый лимит, чтобы не ловить ложные FAIL.
10. **Порядок вкладок в self-test.** `runControlSelfTest` проходит все 5 вкладок через `setActiveTab`, теперь каждый переход также обновляет feathered-маску Spotlight; это не влияет на 36/36 проверок контролов и подтверждает отсутствие утечек/зависаний overlay.
11. **`src/dsp/` и `user/`.** `src/dsp/` не изменялся; `user/` только читался (`pedal_frame_boil_v2.png` через `PIL.Image.open`), никакие файлы не переименовывались и не изменялись.
12. **Пользовательский пресет в self-test.** Чтобы не засорять `PropertiesFile`, self-test сохраняет `5C Self Test`, проверяет появление в `User`, загрузку значения `CORE_TIGHT=63`, неизменность 14 factory-пресетов и удаляет тестовый пресет через `removeUserPreset()`; `user_preset_cleaned = true`.

---

## 5. Синхронизация SDD и вопросы к Архитектору

### 5.1 Синхронизация

- `docs/SPEC.md` — **`202` строки** (`<= 235`), ровно `7` разделов, только As-Is: `v0.5.5`, 2-парная логика, `pedal_boil_v2`/bloom, координаты слов, feathered Spotlight, buffered drawer `170 ms`, Tab V labels, `User` submenu, отсутствие modal loops в VST3, `29/29` гейтов, `4.8881 MiB`.
- `TODO.md` — оставлена только **Итерация 6 — релиз `v1.0.0`** (финальный QA, `README`/`LICENSE`/скриншоты, медиа-пайплайн, NSIS, Portable.zip, SHA256SUMS, тег `v1.0.0`, открытые вопросы приёмки; живой смоук обновлён на `v0.5.5`).
- `CHANGELOG.md` — добавлены записи 5C (`Added` 10, `Changed` 3, `Fixed` 3): `boil_v2`+bloom, bbox слов, 2-парная логика, подсветка слов, feathered Spotlight, buffered slide, Tab V labels, `User` submenu, CMake/self-test hook, `validate_iter_5c.py`, обновление контракта/бюджетов; Windows-строка добавлена после сборки/деплоя.
- `user/` read-only; `src/dsp/` математика не менялась; `docs/iterations/iter_5c/iter_5c_report.md` содержит 5 секций; `git status` чистый после коммита.

### 5.2 Вопросы к Архитектору

1. Подтвердить визуальную приёмку коллажей `ui_5c_2pair_and_fuzz_words.png` (2-парные пики + 3× кропы подсветки слов) и `ui_5c_spotlight_and_tab5.png` (Tab IV/V с feathered Spotlight и новыми подписями).
2. Подтвердить параметры feather-маски (`240×64`, 3 box passes `r=5`, эллипсы `rx=46 / ry=66`, offset `12 px`) и колец `1.5 px` alpha `0.85` как финальный визуальный контракт 5C.
3. Подтвердить, что `TRIGGER`-логика 2-парного корпуса (2-парный reactivity: `BOIL only` не показывает череп ни в одном режиме `FUZZ MODE`, `CLANK + BOIL` показывает `skull`) соответствует ожидаемому UX для живого теста в Ableton.
4. Подтвердить поведение `User` submenu: `Init` и 14 factory всегда сверху/в списке, `User` хранит пользовательские пресеты в `PropertiesFile`, `Save` сразу добавляет пресет в `User` и делает его активным; удаление пользовательских пресетов из UI пока не добавлялось (только API `removeUserPreset` для self-test).
5. Подтвердить, что `JUCE_MODAL_LOOPS_PERMITTED=1` только у `tenebrae_ui_snapshot` и hook `setAdvSelfTestWaitHook` достаточны для production-сборки VST3 без modal loops.
6. Подтвердить переход к Итерации 6 (`v1.0.0`): `README.md`, `LICENSE`, медиа-пайплайн `user/media/`, NSIS `Setup.exe`, `Portable.zip`, `SHA256SUMS.txt`, тег `v1.0.0` и финальный QA `v0.5.5` в Ableton Live.
