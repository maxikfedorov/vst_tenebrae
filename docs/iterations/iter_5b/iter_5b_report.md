# Итерация 5B — Отчёт: боевая шторка `AdvancedDrawer` (5 вкладок, 36 контролов, 7 полотен Караваджо), `SpotlightOverlay`, `AboutOverlay`, RT-safe `MidiCcRouter` и Windows VST3 `v0.5.0`

**Проект:** TENEBRAE by FEDOROV  
**Дата:** 2026-12-14  
**Фаза:** `B` (боевой C++20 / JUCE 7, Windows x64 VST3/Standalone `v0.5.0`)  
**Ветка:** `main`  
**Коммит:** `feat(iter-5b): implement AdvancedDrawer (5 tabs, 7 Caravaggio codex plates), AboutOverlay and RT-safe MidiCcRouter` (родитель `903cf138dc2dc5eddd0df3e74dab4f4eb61e22a7`)

---

## 1. Executive Summary

| Гейт | Статус | Ключевая цифра / факт |
| :--- | :--- | :--- |
| Валидация 5B (`validate_iter_5b.py`) | `PASS` | **`27/27`** гейтов (`validation_iter_5b.json`) |
| DSP SSE2: Null / Silence / HIIR | `PASS` | `0.0` / `-1000 dBFS` / `0.056242 dB` (`< 0.5`) |
| DSP SSE2: Dead-Control / Multi-SR | `PASS` | `48/48` / `25/25`, `0` NaN/Inf |
| CPU SSE2 @ 96 kHz, full 4x | `PASS` | Mono `0.028257` (`< 0.032`), Dual `0.053842` (`< 0.07`); hibernation `105.61x` |
| `ui_self_test_all` | `PASS` | `36/36` контролов Advanced (set + 1 Undo + redo + preset reset); таймеры шторки и Brain-монитора спят; пресеты/A-B/Mix Lock/skull wake |
| `midi_cc_end_to_end` | `PASS` | Learn `CORE_TIGHT = CC20`, snapshot `100` за `0 ms`, APVTS `100`, state round-trip, фильтр канала, APVTS ровно `48` ID |
| Геометрия 5B | `PASS` | Карточки `157.5×162`, сетка `y=358..692` (air `17/28 px`), Codex-карточка `252×334` (`236×236` inset `8`, caption `80 px`), About `640×404`; `0` overlaps; min button padding `8.062 px` |
| Реальные рендеры (`tab1..5`, `about`, `150%`) | `PASS` | 13 состояний непустые, `status_utf8 = v0.5.0`, `fonts = 3`; 5 вкладок + 3 режима Tab III + About уникальны (`min drawer diff 0.666`) |
| Spotlight / вкладки / Codex / dimming | `PASS` | Верхний ряд и Top Bar не затронуты (`outside ADVANCED diff 0.0`), active underline `340` золотых px только на активной вкладке, Tab III dimming `660→230 / 591→258 / 187→433`, Codex `BOIL/SUB/FOLD` diffs `27.55 / 32.90` |
| AboutOverlay | `PASS` | Card diff `32.79`, banner diff `38.08`, backdrop corner `[14,13,11]` vs base `[20,18,16]` |
| 150% HiDPI | `PASS` | `1440×1080`, `48 441` уникальный цвет, `pixel_std 26.06`; zoom-кроп карточки в коллаже |
| Бюджет `assets/` | `PASS` | `4 763 274 B` = **`4.5426 MiB`** (`<= 4.65 MiB`); компактный `advanced_layout.json` `29 440 B` |
| UTF-8 / JUCE splash / контракты | `PASS` | `0` raw non-ASCII строк; `JUCE_DISPLAY_SPLASH_SCREEN=0` / `JUCE_REPORT_APP_USAGE=0`; `0` зелёных px; SSE2 без AVX2 |
| Windows x64 `v0.5.0` | `PASS` | `0` MinGW DLL, `3` экспорта (`ExitDll`, `GetPluginFactory`, `InitDll`), stripped |
| Windows deploy | `PASS` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`, source/dest MD5 `ca20d81fe7fd7c70c7c754cf6b70542d`, per-user дубль отсутствует |

**Главный вывод:** 5B реализует боевую шторку `Advanced` (5 вкладок, `36/36` контролов реестра, 7 полотен Караваджо, 3 живые info-ячейки), `SpotlightOverlay`, `AboutOverlay` и RT-safe `MidiCcRouter` строго по обновлённому контракту `assets/advanced_layout.json`. DSP-математика `src/dsp/` не менялась; SSE2-регрессия и Windows-деплой зелёные.

---

## 2. Архитектурные и технические решения

### 2.1 Приёмка вёрстки 5A и компактный контракт

- `src/scripts/calibrate_media_5a.py` обновлён: `assets/advanced_layout.json` сохраняется компактно (`separators=(",",":")`) — **`29 440 B`** вместо `57 767 B` (экономия `28 327 B`), бюджет `assets/` снижен до **`4.5426 MiB`**.
- **Вкладки без тяжёлых рамок:** `y=305..341` (`h=36`); активная вкладка — золотая нижняя линия `2 px #D8B878` + вертикальный gradient-прожектор `#D8B878` alpha `0.18 -> 0.0` высотой `28 px`; неактивные — только текст `#C4B498`; тонкие разделители `#2E271C` alpha `0.45`; закрытие — векторный крест без коробки.
- **Карточки `157.5×162`, сетка `4×2` (`y=358..692`):** `gap 10`, общая высота `334 px`; чистый воздух `17 px` сверху (от полосы вкладок) и `28 px` снизу. Внутри карточки: label `y+12` (`11.5 Bold`), контрол `y+40 h56` (`Ø56` крутилка или селектор), значение `y+101` (`12.0 Regular #F4D58D`) и мини-бар `h=4` только у Float; воздух `top 12`, `label→control 12`, `control→value 8`, `bottom >=14`.
- **Bool/Choice без дублирования:** удалены нижние строки значения и диапазона; внутри только заголовок, крупные кнопки (`OFF/ON`, `2x/4x`, `P90/Single/Bass VI`, `5150/Diezel/Marshall/Flat`, `C>B/B>C/Parallel`, `Mono Sum/Dual Mono` стеком, dropdown `SYS_MIDI_CHANNEL`) с минимальным горизонтальным padding **`8.062 px`** и одна короткая не-дублирующая подсказка (`10.5 px`).
- **`CLANK READOUT`:** 3 строки без переносов — `Pre-HPF: 237 Hz` (`12.0 Bold` золото), `Mode: LINKED (TIGHT 50%)` (`10.5`, ширина `135.2 <= 137.5`), `Slope: 6 dB/oct · TPT` (`10.5`); формула убрана.
- **Tab V `MIDI CC LEARN MAP`:** имена из `param_display_names` (`TIGHT`, `CLANK`, `PUSH`, `BOIL`, `FUZZ MODE`, `SYS MIX`), кнопки `Clear` / `Clear All`, выбор строки, подсказка `Right-click any control to Learn CC`.
- **Codex Canvas:** единая обсидиановая карточка `[692,358,252,334]`, выровненная по верху/низу с сеткой; картина `236×236` в `[700,366]` (inset `8`), рамка `1 px #6E5834`; зона подписи `[700,606,236,80]` с заголовком `EBGaramond12-Bold 15.5 px` и 2–3 строками `UISans Regular 12.0 px` (line-height `15.5`), вертикально отцентрированными (центр `~646`).
- **`AboutOverlay`:** карточка `640×404` (`[160,158]`), баннер `620×170` (`[170,168]`), поля сжаты, зазор `license → Close` — `26 px`, нижний отступ `31 px`.

### 2.2 RT-safe `MidiCcRouter` (`src/processor/midi_cc_router.*`)

- Исправлен контракт RFC §3.2: **`setValueNotifyingHost()` не вызывается из аудиопотока**.
- Аудиопоток (`processBlock` → `MidiCcRouter::process(midi, midiChannel, snapshot)`):
  - фильтр канала `SYS_MIDI_CHANNEL` (`0 = Omni`, `1..16`);
  - `std::array<std::atomic<int>,128> ccToParam` (`-1` или `0..47`), `atomic<int> learnTarget`, `revision`;
  - `learn`: атомарно пишет привязку, сбрасывает `learnTarget`, вызывает `triggerAsyncUpdate()`;
  - значение CC: `pendingCcNorm[idx] = cc/127`, `pendingCcDirty[idx] = true`, мгновенно обновляет `ParameterSnapshot::values[idx]` (с точной денормализацией Float linear/log-skew, Choice round, Bool `>=0.5`) — **задержка 0 блоков**, затем `triggerAsyncUpdate()`.
- Message thread (`handleAsyncUpdate()`): пробегает `pendingCcDirty[48]`, вызывает `params[i]->setValueNotifyingHost(norm)` (синхронизация UI/автоматизации DAW без блокировки аудиопотока), уведомляет UI через `onChanged`.
- `MIDI_CC_MAP` (`ValueTree`, `<CC number=".." param=".."/>`) добавляется в `getStateInformation()` и вынимается/валидируется в `setStateInformation()` **вне APVTS**; APVTS сохраняет ровно `48` ID; карта глобальна для инстанса и переживает смену пресетов.
- Меню на всех `48` контролах: `Learn MIDI CC…`, `Clear CC#XX`, `Reset to Preset Value`; `Esc` отменяет Learn; рубиновая точка `4 px` при назначенном CC; `LEARN`-подсветка ожидания.

### 2.3 `AdvancedDrawer`, `AdvControlComponent`, `SpotlightOverlay`, `AboutOverlay`

- `AdvancedLayoutData` парсит `BinaryData::advanced_layout_json` один раз; C++ не содержит магических координат 5B.
- `AdvancedDrawer`: выдвижение снизу вверх `220 ms` ease-out cubic (`1-(1-t)^3`) на 60 FPS; `stopTimer()` в покое; `setVisible` строго после `addAndMakeVisible`; дочерние контролы пересоздаются только для активной вкладки; `SpotlightOverlay` (клик-прозрачный) рисует even-odd вуаль `alpha 0.42` с круглыми вырезами `r=44`, вырезом подписей `[276,298]` и золотыми кольцами `r=40`, `2 px`.
- `AdvControlComponent`: `ParameterAttachment` + `UndoManager` + `apvts.copyState()`; Float-крутилка рисует `knob_tenebrae.png` через `SpriteMipCache` и отдаёт плавающий readout в редакторский `KnobReadoutOverlay`; double-click сбрасывает к текущему пресету через `PresetManager::valueForParameter` (fallback — default); dim-правила читаются из JSON и обновляются по listener'ам APVTS; Tab III динамически меняет Codex и dim-набор по `CORE_FUZZ_MODE`; Tab IV читает `RegisterBrain::telemetry()` атомики и обновляет таймер только при открытой вкладке и `reactive > 1e-4`, при `RAW` рисует `BYPASSED (RAW)`.
- `AboutOverlay`: открывается кликом по бренду `FEDOROV / TENEBRAE` (hover-подчёркивание), закрывается `Close` / кликом вне / `Esc`; изображения рисуются через `ScopedSaveState` + `Colours::white` + `highResamplingQuality`.
- `TopSystemBar`: `ADVANCED` реально открывает/закрывает шторку и подсвечивается активным; `TooltipWindow` создаётся с `setOpaque(false)`; `Esc`: Learn cancel → About → Drawer.
- `SpriteMipCache` расширен 7 codex-полотнами и `about_banner.jpg`; `CMakeLists.txt`: `VERSION 0.5.0`, `assets/advanced_layout.json` в `TENEBRAE_ASSET_FILES`, `NEEDS_MIDI_INPUT TRUE`, `acceptsMidi() == true`; SSE2-флаги сохранены.

### 2.4 Валидатор и коллажи

- `tenebrae_ui_snapshot` расширен флагами `--drawer-tab`, `--drawer-fuzz-mode`, `--about`, `--brain-mock`, `--midi-mock`, `--midi-self-test`; `--self-test` прогоняет 36 контролов, MIDI end-to-end и сон таймеров.
- `src/scripts/validate_iter_5b.py`: 27 числовых гейтов, 2 сводных листа реальных JUCE-рендеров: `ui_5b_tabs_1_to_3.png` (Tab I, II, III BOIL, III FOLD) и `ui_5b_tabs_4_5_and_about.png` (Tab IV с мок-телеметрией, Tab V с CC-картой, About, 150% zoom-кроп карточки).

---

## 3. Инспекция и метрики

### 3.1 Гейты (`docs/iterations/iter_5b/plots/validation_iter_5b.json`)

| Группа | Гейты | Статус |
| :--- | :--- | :--- |
| DSP SSE2 (8) | `sse2_null_test_zero`, `sse2_silence_lt_minus120`, `sse2_hiir_phase_comb_lt_0p5`, `sse2_dead_control_48_48`, `sse2_multi_sr_block_25_25`, `sse2_cpu_rtf_mono_lt_0p032`, `sse2_cpu_rtf_dual_lt_0p07`, `sse2_hibernation_ge_3x` | `8/8 PASS` |
| Исходники/сборка (5) | `utf8_source_audit_zero`, `juce_splash_disabled`, `build_contract_5b`, `ui_runbook_contract`, `rt_safe_midi_contract` | `5/5 PASS` |
| Ассеты/геометрия (2) | `assets_budget_5b_le_4p65`, `advanced_layout_geometry_5b` | `2/2 PASS` |
| UI self-test/MIDI (2) | `ui_self_test_all`, `midi_cc_end_to_end` | `2/2 PASS` |
| Рендеры/визуал (10) | `all_renders_nonblank`, `tab_states_visually_unique`, `spotlight_and_tabs_visuals`, `drawer_cards_and_context_dimming`, `codex_canvas_visuals`, `info_cells_visuals`, `about_overlay_visuals`, `scale_150_first_frame`, `no_juce_splash_pixels`, `mockup_collages_numeric` | `10/10 PASS` |

### 3.2 DSP и ассеты

| Метрика | Значение | Порог |
| :--- | ---: | :--- |
| Null `max_abs_diff` | `0.0` | `== 0` |
| Silence worst peak | `-1000 dBFS` | `< -120` |
| HIIR phase comb | `0.056242 dB` | `< 0.5` |
| Dead-Control | `48/48` | `48/48` |
| Multi-SR × Block | `25/25`, `0` NaN/Inf | `25` |
| RTF 96 kHz 4x Mono / Dual | `0.028257` / `0.053842` | `< 0.032` / `< 0.07` |
| Hibernation speedup | `105.61x` | `>= 3x` |
| Бюджет `assets/` | `4 763 274 B` = `4.5426 MiB` | `<= 4.65 MiB` |
| `advanced_layout.json` | `29 440 B` (compact) | экономия `28 327 B` |
| Группы ассетов | `legacy 4 216 018`, `codex 273 790`, `about 83 657`, `fonts 150 736`, `json 39 073` | — |

### 3.3 Self-test и MIDI

| Проверка | Результат |
| :--- | :--- |
| 36 контролов Advanced (set / Undo / redo / preset reset) | `36/36 PASS` (`advanced_failure = ""`) |
| Таймеры в покое | `drawer_timer_sleep = true`, `drawer_animation_active = false`; `brain_silent_sleep = true`, `brain_monitor_woke = true`, `brain_monitor_slept = true` |
| MIDI Learn → Snapshot → APVTS | `CORE_TIGHT = CC 20`; snapshot `100`; APVTS `100`; `midi_48_params = true` |
| `MIDI_CC_MAP` round-trip (2 инстанса) | `true`; `params_48 = true` |
| Фильтр канала (`Omni`, ch 1/2) | `midi_channel_filter = true` |
| Старые 4B-инварианты | Undo/Redo, A/B, Mix Lock, `Init`, preset reset, skull wake — все `true`; `preset_count = 15` |

### 3.4 Геометрия и реальные рендеры

| Метрика | Значение |
| :--- | :--- |
| Шторка / воздух до подписей | `top_y = 304`, air `10.352 px` |
| Воздух сетки | сверху `17 px` (`358 − 341`), снизу `28 px` (`720 − 692`) |
| Карточка `157.5×162` | min air `top 12 / label→control 12 / control→value 8 / bottom 14` |
| Кнопки Bool/Choice | min horizontal padding `8.062 px` (`Marshall` в сетке `62.75 px`) |
| Codex canvas | card `[692,358,252,334]`, image `[700,366,236,236]`, frame `[699,365,238,238]`, caption `[700,606,236,80]` |
| Подпись Codex (реальный рендер) | `center_y` `645.0…646.5` при центре зоны `646`; `1 439…1 997` ярких px |
| About | card `[160,158,640,404]`, banner `[170,168,620,170]`, gap `license→Close 26 px`, bottom gap `31 px` |
| Уникальность состояний | min pairwise diff `0.666` (`t4mock` vs `t4raw`); все остальные `> 2.0` |
| Codex `BOIL/SUB/FOLD` | image diffs `27.551` / `32.898` |
| Tab III dimming (bright px, BOIL/SUB/FOLD) | card 0 `660/230/230`, card 1 `591/258/258`, card 2 `187/433/187`, card 3 `193/507/193`, card 4 `276/276/680`, cards 5–7 стабильны |
| Spotlight / вкладки | Top Bar outside ADVANCED `diff 0.0`; ADVANCED active `diff 26.718`; top region diffs `15.96…16.34`; `t1` vs `t2` `1.172`; underline gold px `[340,0,0,0,0]` и т.п. |
| Info cells | brain mock vs silent `3.699`, mock vs raw `10.394`; CC map mock vs empty `4.574`, `2 245` ярких px |
| About visual | card diff `32.79`, banner diff `38.084`, corner `[14,13,11]` vs base `[20,18,16]` |
| 150% | `1440×1080`, `48 441` уникальный цвет, `pixel_std 26.06`, `drawer_controls 36` |
| Splash green px | `0` |

### 3.5 Коллажи и артефакты

| Файл | Размер | Байт | `pixel_std` | Уникальных цветов |
| :--- | :--- | ---: | ---: | ---: |
| `docs/iterations/iter_5b/plots/ui_5b_tabs_1_to_3.png` | `1976×1586` | `1 305 747` | `25.931` | `74 920` |
| `docs/iterations/iter_5b/plots/ui_5b_tabs_4_5_and_about.png` | `1976×1586` | `1 426 871` | `24.916` | `77 412` |

Артефакты: `docs/iterations/iter_5b/plots/validation_iter_5b.json`; реальные рендеры `data/iter_5b/*.png|json` (gitignored); прошивка `build_win/` (gitignored).

### 3.6 Windows x64 `v0.5.0`

| Артефакт | Размер | MD5 | Дополнительно |
| :--- | ---: | :--- | :--- |
| `Tenebrae.vst3` | `11 688 426 B` | `ca20d81fe7fd7c70c7c754cf6b70542d` | `PE32+ DLL x86-64 stripped`; `0` MinGW DLL; экспорты `ExitDll`, `GetPluginFactory`, `InitDll` |
| `Tenebrae.exe` | `12 893 272 B` | `3fb63976ee5c44c78c1b2dbab4ab1fed` | `PE32+ GUI x86-64 stripped` |
| Deploy | — | source = dest `ca20d81f…` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`; per-user дубль отсутствует |

---

## 4. Проблемы, аномалии и Edge Cases

1. **Неверный порядок аргументов `juce::AffineTransform`.** Первая версия компонентов использовала порядок `(s,0,0,s,tx,ty)`, тогда как JUCE принимает row-major `(mat00,mat01,mat02,mat10,mat11,mat12)`. В результате шторка/карточки/About рисовались за пределами кадра (наложение давало почти нулевой diff). Обнаружено числовой проверкой `base vs t1`; исправлено во всех 4 новых файлах (`scale,0,tx, 0,scale,ty`); повторные рендеры показали diff `26.26` в области шторки, карточки `483…808` ярких px.
2. **RT-safety MIDI.** Исходный RFC §3.2 предполагал `setValueNotifyingHost` на аудиопотоке; заменено на двухуровневую схему `atomic snapshot + pendingCc* + AsyncUpdater`. Статический гейт `rt_safe_midi_contract` проверяет, что в теле `MidiCcRouter::process()` нет `setValueNotifyingHost`, а он присутствует только в `handleAsyncUpdate()`.
3. **Хвост фильтров в self-test тишины.** Один блок нулей (`512` сэмплов) оставляет IIR-хвост выше `-80 dB`, из-за чего Brain-монитор не засыпал. Self-test теперь подаёт 64 нулевых блока (`~0.68 s`), после чего `getReactiveLevel() == 0`; проверены `brain_silent_sleep`, `wake` и повторный `sleep`.
4. **Ожидаемые отличия Top Bar.** При изменении `CORE_FUZZ_MODE`/`CORE_REGISTER` появляется dirty-звезда `*`, а при `--midi-mock` на `MIX` появляется рубиновая точка CC; гейт сравнивает только состояния без правок параметров, а активная подсветка `ADVANCED` учитывается отдельно (`26.718`).
5. **Padding «Marshall» в сетке.** Минимальный горизонтальный padding `8.062 px` у `Marshall` в ячейке `62.75 px` при `11.5 Bold`; порог `>= 8 px` пройден с запасом `0.062 px`, зафиксирован в метриках.
6. **`CLANK READOUT` без переносов.** Строка `Mode: LINKED (TIGHT 50%)` при `10.5 px` имеет ширину `135.2 px` против внутренней `137.5 px` (`padding 10 px`) — помещается без сжатия; тест проверяет каждую из 3 строк.
7. **MIDI-фильтр канала.** `SYS_MIDI_CHANNEL` — `Choice(0..16)`, поэтому тест канала `2` использует нормализованное значение `2/16 = 0.125`; самотест подтверждает игнор CC на канале `1` и обновление на канале `2`.
8. **`JUCE_MODAL_LOOPS_PERMITTED=1`.** Понадобился для `runDispatchLoopUntil()` в self-test контролов (`adv_controls.cpp` внутри `tenebrae_ui`); на продакшн-путь не влияет.
9. **Порог CPU и фоновая сборка.** При параллельной Windows-сборке `RTF mono` мог кратковременно превысить `0.032` из-за конкуренции за CPU; финальный прогон на свободной машине дал `0.028257` (`< 0.032`), гейт оставлен строгим.
10. **5A-мокапы исторические.** Геометрия 5A (`174 px`, `248×248`, About `430`) намеренно заменена приёмкой 5B; авторитетным контрактом и валидатором является `validate_iter_5b.py` / обновлённый `calibrate_media_5a.py`.
11. **`src/dsp/`.** Изменён только read-only accessor `TenebraeEngine::registerTelemetry()` в заголовке; DSP-алгоритмы и `processBlock`-математика не менялись.

---

## 5. Синхронизация SDD и вопросы к Архитектору

### 5.1 Синхронизация

- `docs/SPEC.md` — **`201` строка** (`<= 235`), ровно `7` разделов, только As-Is: `v0.5.0`, `AdvancedDrawer`/Codex/About/MIDI CC Learn реализованы, компактный `advanced_layout.json` (`29 440 B`), бюджет `4.5426 MiB`, `27/27` гейтов, Windows MD5 `ca20d81f…`.
- `TODO.md` — блок `5B` удалён; оставлена только **Итерация 6** (финальный QA, `README.md`/`LICENSE`/скриншоты, медиа-пайплайн с видео/постерами, NSIS `Setup.exe`, `Portable.zip`, `SHA256SUMS.txt`, релиз `v1.0.0`, открытые вопросы приёмки).
- `CHANGELOG.md` — добавлены записи `5B` (`Added` 9 пунктов, `Changed` 2, `Fixed` 1): компоненты, геометрия, Codex/info, Spotlight/About, RT-safe MIDI, CMake/flags, `validate_iter_5b.py`, Windows сборка/деплой.
- `user/` не изменялся; `src/dsp/` математика не менялась; Windows `v0.5.0` собран и задеплоен в системный VST3.
- Артефакты 5B: `src/ui/{advanced_layout,advanced_drawer,adv_controls,spotlight_overlay,about_overlay}.*`, `src/processor/midi_cc_router.*`, `src/scripts/validate_iter_5b.py`, `docs/iterations/iter_5b/`.

### 5.2 Вопросы к Архитектору

1. Подтвердить визуальную приёмку реальных рендеров/коллажей `ui_5b_tabs_1_to_3.png` и `ui_5b_tabs_4_5_and_about.png`, а также живого деплоя `v0.5.0`.
2. Подтвердить, что `triggerAsyncUpdate()` из аудиопотока (по требованию 5B) достаточен для RT-safety, либо ужесточить до lock-free SPSC-очереди без `AsyncUpdater`.
3. Подтвердить, что `MIDI_CC_MAP` остаётся глобальной для инстанса (не входит в пресеты) и сохраняется в `ValueTree` состояния плагина.
4. Подтвердить компактный формат `assets/advanced_layout.json` (`29 440 B`) и бюджет `assets/` `4.5426 MiB` (`<= 4.65 MiB`) как финальный для 5B/6.
5. Подтвердить, что `JUCE_MODAL_LOOPS_PERMITTED=1` в `tenebrae_ui` допустим для офлайн self-test и не требует выноса тестового ожидания из библиотеки.
6. Подтвердить объём Итерации 6 (`README.md`, `LICENSE`, медиа-пайплайн `user/media/`, NSIS `Setup.exe`, `Portable.zip`, `SHA256SUMS.txt`, тег `v1.0.0`) и необходимость обновления исторического `validate_iter_5a.py` под новую геометрию 5B.
