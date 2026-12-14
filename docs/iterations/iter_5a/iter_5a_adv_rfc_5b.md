# Итерация 5A → 5B — RFC-контракт `AdvancedDrawer`, `AboutOverlay`, `MidiCcRouter` и Codex Canvas

**Статус:** Phase A contract (RFC), боевой C++ в 5A не менялся.  
**База:** `assets/advanced_layout.json` (`schema: tenebrae.advanced_layout/1`), `docs/PARAMETER_REGISTRY.md` (36 контролов: `35 ADV_*` + `SYS_MIDI_CHANNEL`).  
**Цель 5B:** боевая реализация 5 вкладок шторки `Advanced`, `AboutOverlay`, MIDI CC Learn и вшивка откалиброванных медиа без изменения DSP-математики `src/dsp/`.

---

## 1. Источники истины и границы 5B

| Артефакт 5A | Назначение в 5B |
| :--- | :--- |
| `assets/advanced_layout.json` | Единственная геометрия шторки, карточек, вкладок, Codex Canvas, `AboutOverlay`, spotlight, dim-правил, типографики и контрастных пар. В C++ никаких магических координат. |
| `assets/codex_*.jpg` (7) | `384×384` RGB JPEG, вшиваются в `TenebraeAssets`; в UI рисуются в `248×248` (150% HiDPI покрыт). |
| `assets/about_banner.jpg` | `930×255` RGB JPEG → рисуется `620×170` в `AboutOverlay`. |
| `docs/PARAMETER_REGISTRY.md` | 36 контролов вкладок: 27 `Float` (крутилки), 3 `Bool` (тумблеры), 6 `Choice` (сегменты/сетка/дропдаун). |
| `src/scripts/calibrate_media_5a.py`, `validate_iter_5a.py` | Воспроизводимая калибровка и числовые гейты (8/8 PASS на 5A). |

**Границы 5B:**
- `src/dsp/` не меняется (математика Полюса A/B, `RegisterBrain` уже отдаёт lock-free телеметрию).
- APVTS остаётся ровно `48` ID. `MIDI_CC_MAP` — **не APVTS-параметр**, а non-audio `ValueTree` состояния плагина.
- Эталон эргономики — `vst_glitch_knight` (`AdvancedDrawer`, `AboutOverlay`, `MidiCcRouter`), но состав вкладок, 36 параметров, геометрия и палитра строго TENEBRAE.
- `CMakeLists.txt` в 5B обязан добавить `assets/advanced_layout.json` в `TENEBRAE_ASSET_FILES` (сейчас GLOB перечисляет только `assets/layout.json`; `*.jpg` уже попадают в GLOB).
- `project(Tenebrae VERSION 0.4.0)` → в 5B поднять до `0.5.0` (совпадает с `AboutOverlay` и manifest-версией `v0.5.0`).
- Проверить MIDI-вход: сейчас `acceptsMidi() == false` и `juce_add_plugin(... NEEDS_MIDI_INPUT FALSE)`. Для реального приёма CC в DAW в 5B перевести `acceptsMidi()` в `true` и `NEEDS_MIDI_INPUT TRUE` (генерация звука не меняется, MIDI используется только роутером).

---

## 2. `AdvancedDrawer` — `src/ui/advanced_drawer.h/.cpp`

### 2.1 Класс и владение

```cpp
namespace tenebrae
{
class AdvancedLayoutData;   // парсер assets/advanced_layout.json (по образцу LayoutData)
class AdvancedDrawer : public juce::Component, private juce::Timer
{
public:
    AdvancedDrawer (TenebraeAudioProcessor&, const AdvancedLayoutData&,
                    MidiCcRouter&, PresetManager&);
    ~AdvancedDrawer() override;

    void paint (juce::Graphics&) override;
    void resized() override;
    void mouseDown (const juce::MouseEvent&) override;

    void setDesignScale (float scale);
    void open (bool animate = true);
    void close (bool animate = true);
    void toggle();
    void setOpenImmediate (bool shouldOpen);
    bool isOpen() const noexcept;
    bool isFullyOpen() const noexcept;

    void setActiveTab (int index);          // 0..4
    int getActiveTab() const noexcept;

    void refreshFromState();
    std::function<void()> onOpenStateChanged;
    std::function<void()> onRequestAbout;   // не требуется, About живёт в Editor

private:
    void timerCallback() override;
    void applyBounds();
    void rebuildControlsForTab (int tabIndex);
    void drawTabs (juce::Graphics&);
    void drawCard (juce::Graphics&, const tenebrae::AdvControlSpec&);
    void drawCodexPanel (juce::Graphics&);
    ...
};
}
```

- `AdvancedLayoutData` парсит `assets/advanced_layout.json` из `BinaryData` один раз (как `LayoutData::instance()`), отдаёт типизированные `tabs`, `controls`, `bounds`, `spotlight`, `about`, `typography`, `contrast_pairs`.
- `AdvancedDrawer` добавляется в `PluginEditor` **над** лицевой панелью, но **под** `KnobReadoutOverlay`; `setInterceptsMouseClicks(true, true)` только в области `y >= 304` (прозрачная зона верхнего ряда клики не перехватывает).
- **Spotlight-оверлей** (`SpotlightOverlay`, `setInterceptsMouseClicks(false, false)`) рисует вуаль `alpha = 0.42` на `[0, 48, 960, 256]` с круглыми вырезами `r = 44 px` вокруг `spotlight[]` активной вкладки и прямоугольным вырезом `label_band_cutout = [0, 274, 960, 24]`, чтобы запечённые подписи `TIGHT..CORE` оставались незатемнёнными. Связанные ручки дополнительно получают тонкое золотое кольцо `#D8B878`, `2 px`. Верхний ряд и Top Bar остаются 100 % кликабельными.

### 2.2 Анимация и видимость

- Выдвижение снизу вверх: `progress 0..1`, длительность **`220 ms`**, ease-out cubic `1 - (1 - t)^3`, тик **60 FPS** (`juce::Timer` 16 ms).
- В покое (`progress == targetProgress`) таймер **останавливается** (`stopTimer()`); `0 %` GUI CPU при закрытой шторке и в тишине.
- `resized()` / `applyBounds()`: при `progress == 0` шторка сдвинута на `+416 px` вниз за пределы `960×720`; при `progress == 1` занимает `[0, 304, 960, 416]`.
- **Runbook §1.7:** для вкладок и контролов сначала `addAndMakeVisible(child)`, затем строго `child.setVisible(isActive)` / `setVisible(false)` после пересборки. Скрытые вкладки не перехватывают клики и не рисуются.
- Пересборка контролов при смене вкладки удаляет старые (`OwnedArray::clear()`) и создаёт только контролы активной вкладки; info-ячейки рисуются в `paint()` и не создают компонентов.

### 2.3 Раскладка из `advanced_layout.json`

| Зона | Контракт |
| :--- | :--- |
| Контейнер | `[0, 304, 960, 416]`, фон `#14110D`, верхняя линия `1 px #8A6D3B` на `y = 304`, тень вверх `10 px` (`294..304`), воздух до запечённых подписей `10.352 px`. |
| Вкладки | 5 кнопок `170×36`, `y = 305`, шаг `172` (`gap 2`), подписи `UISans Bold 11.5 px`; активная — фон `#2B1F13`, рамка `#8A6D3B`, золотое подчёркивание `#D8B878`, текст `#F0C76E`; неактивная — фон `#16130F`, текст `#C4B498`. Кнопка закрытия `28×28` в `[916, 309]`. Закрытие также по `Esc` и повторному клику `ADVANCED`. |
| Сетка карточек | Левая зона `[16, 350, 660, 358]`: 4 колонки × 2 ряда, карточка **`157.5×174`**, зазор `10 px`. Внутри: label `y+12` (`11.5 px Bold`), контрол `y+38` (`Ø56` крутилка либо селектор высотой `56`), значение `y+101` (`11.5 px Regular`), подсказка `y+132` (`10 px`), мини-бар `y+154 h=4`. Воздух: сверху `12`, label→контрол `10`, контрол→значение `7`, снизу `16` — все `>=` порогов runbook (`7/5/6`). |
| Правая зона | Codex Canvas: изображение `[694, 350, 248, 248]`, рамка `#6E5834` `1 px` по `[693, 349, 250, 250]`, подпись `[694, 608, 248, 96]`: заголовок `EBGaramond12-Bold 15 px #D8B878`, 2–3 строки `UISans Regular 11.5 px #C8BCAA`. |
| Контролы вкладок | Tab I: `8` карточек; Tab II: `7` карточек + info `CLANK READOUT`; Tab III: `8` карточек; Tab IV: `7` карточек + `LIVE BRAIN MONITOR`; Tab V: `6` карточек + объединённый блок `MIDI CC LEARN MAP` (`2` ячейки, `325×174`). Итого `36/36` реестровых ID. |

### 2.4 Контролы, dim-правила и источники значений

- **Все контролы** используют `juce::AudioProcessorValueTreeState::ParameterAttachment` с `state.undoManager`, `param->convertTo0to1/convertFrom0to1`, `apvts.copyState()` после завершения жеста (`1 жест = 1 шаг Undo`).
- **Double-click** на любой карточке (крутилка, тумблер, сегмент/дропдаун) сбрасывает параметр к значению текущего пресета через `PresetManager::valueForParameter(id, out)` (fallback — registry default), тем же путём `setValueAsCompleteGesture`, что и в `4B-fix3`.
- **Плавающий readout** на hover/drag у крутилок Advanced — использовать существующий `KnobReadoutOverlay` (редакторский слой), не дублировать `setTooltip` на этих ручках.
- **Dim-правила** берутся из JSON:
  - Tab I: `GATE_THRESH`/`GATE_RELEASE` приглушаются при `ADV_GATE_ENABLE == false`; `DEHUM_VOICE` при `ADV_DEHUM_MIX <= 0`.
  - Tab II: `HPF_MANUAL` приглушается при `ADV_TIGHT_FREQ_LINK == true` (показывать фактическую связанную частоту Pre-HPF).
  - Tab III: контекстные наборы `dim_by_fuzz_mode["BOIL"|"SUB"|"FOLD"]` по `CORE_FUZZ_MODE`.
  - Tab IV monitor: при `CORE_REGISTER == RAW` карточка приглушается и показывает `BYPASSED (RAW)`.
- **Dim-цвета:** `#9D8E75` на `#191613` (`5.63:1`, порог `4.5:1`); активный текст `#E8DCC8` / значение `#F4D58D` (`13.3:1` / `12.65:1`).
- **Choice-виджеты:** `toggle` (Bool, 2 сегмента), `segmented` (2 варианта), `grid` (3–4 варианта), `dropdown` (`SYS_MIDI_CHANNEL`, 17 значений). Шрифт контролов не ниже `11.5 px`, подписи/значения — без сжатия и обрезки.
- **Tab II `CLANK READOUT`:** показывает активную частоту Pre-HPF (`LINKED`: `fc = 50 + 500·(CORE_TIGHT/100)^1.42`; `MANUAL`: `ADV_HPF_MANUAL`) и режим `LINKED / MANUAL`.
- **Tab IV `LIVE BRAIN MONITOR`:** 4 полосы `SUB / RIFF / CHORD / LEAD` и `f0 Hz` читаются из существующих `alignas(64)` атомиков `RegisterBrain::telemetry()` (`wSub`, `wRiff`, `wChord`, `wLead`, `f0Hz`). Обновление таймера — **только когда открыта Tab IV и активен сигнал** (`getReactiveLevel() > 1e-4`); иначе таймер спит (`0 %` GUI CPU). При `RAW` — `BYPASSED (RAW)`.
- **Tab V `MIDI CC LEARN MAP`:** список активных привязок `Parameter -> CC#`, кнопки `Clear` (для выбранной строки/параметра) и `Clear All`, подсказка `Right-click any control to Learn CC`.

### 2.5 Codex Canvas

- `asset` текущей вкладки грузится из `BinaryData` в `juce::Image` заранее (синхронно в конструкторе/при переключении, без пустых кадров).
- Перед `g.drawImage(...)`: `juce::ScopedSaveState` + `g.setColour(juce::Colours::white); g.setOpacity(1.0f);` + `g.setImageResamplingQuality(Graphics::highResamplingQuality)` (runbook §1.5).
- **Tab III динамика:** подписка на изменение `CORE_FUZZ_MODE`: `BOIL → codex_tab3_boil.jpg`, `SUB → codex_tab3_sub.jpg`, `FOLD → codex_tab3_fold.jpg`, вместе с заголовком/описанием из `tabs[2].codex.modes`.

---

## 3. `MidiCcRouter` — `src/processor/midi_cc_router.h/.cpp`

### 3.1 Ответственность и хранение

- Хранит карту `CC (0..127) -> ParamID` и режим Learn.
- **Вне APVTS:** `juce::ValueTree` с типом **`MIDI_CC_MAP`** внутри состояния плагина (не параметр, реестр 48 ID не расширяется). Формат:

```xml
<MIDI_CC_MAP>
  <CC number="1" param="CORE_TIGHT"/>
  <CC number="11" param="CORE_PUSH"/>
</MIDI_CC_MAP>
```

- Персистентность:
  - `getStateInformation` / `setStateInformation` плагина: `MIDI_CC_MAP` добавляется как дочерний узел рядом с APVTS-деревом (или в корневой `ValueTree` состояния), сохраняется/восстанавливается в DAW-сессии.
  - `restoreState()` валидирует `0 <= cc <= 127` и `param` по белому списку 48 ID; неизвестные ID отбрасываются.
  - Дополнительно допускается `PropertiesFile`-кэш для standalone, но источник истины в сессии — ValueTree состояния плагина.

### 3.2 Lock-free аудио-контур

```cpp
class MidiCcRouter
{
public:
    explicit MidiCcRouter (juce::AudioProcessorValueTreeState& apvts);

    /** Вызывается из processBlock. 0 аллокаций, 0 мьютексов, 0 juce::String. */
    void process (const juce::MidiBuffer& midi, int midiChannel) noexcept;

    // Message thread:
    void armLearn (int paramIndex) noexcept;
    void armLearnForId (const juce::String& paramId);
    void cancelLearn() noexcept;
    bool isLearning (int paramIndex) const noexcept;
    int  getLearnParamIndex() const noexcept;
    void clearParam (int paramIndex);
    void clearAll();

    int  getParamIndexForId (const juce::String& paramId) const noexcept;
    juce::String getParamIdForIndex (int index) const;
    int  getCcForParam (int paramIndex) const noexcept;
    int  getParamForCc (int cc) const noexcept;
    int  getMappedCount() const noexcept;
    juce::uint32 getRevision() const noexcept;   // UI-перерисовка карты

    juce::ValueTree createState() const;
    void restoreState (const juce::ValueTree&);

private:
    std::array<std::atomic<int>, 128> ccToParam; // paramIndex или -1
    std::atomic<int> learnTarget {-1};
    std::atomic<int> lastLearnedCc {-1};
    std::atomic<juce::uint32> revision {0};
    std::atomic<bool> pendingStateSync {false};
    std::array<juce::AudioProcessorParameter*, 48> params {};
};
```

- `paramIndex` — индекс в фиксированном массиве 48 APVTS-параметров (построен на message thread в конструкторе из `apvts.processor.getParameters()` / `kParamSpecs`), поэтому аудиопоток не трогает строки и `HashMap`.
- `process()`:
  1. Читает `midiChannel` (`0 = Omni` или `1..16`) из уже снятого `SYS_MIDI_CHANNEL` (raw atomic load / `ParameterSnapshot`).
  2. Для каждого `MidiMessage::isController()` с совпавшим каналом:
     - если `learnTarget >= 0`: атомарно пишет `ccToParam[cc] = learnTarget`, `lastLearnedCc = cc`, сбрасывает `learnTarget = -1`, инкрементит `revision`, ставит `pendingStateSync = true` и вызывает `triggerAsyncUpdate()` (без аллокаций в аудиопотоке; сохранение состояния делает message thread);
     - иначе: `paramIndex = ccToParam[cc].load(relaxed)`; если `>= 0` — обновляет параметр через `params[paramIndex]->setValue(cc/127.0f)` / `setValueNotifyingHost`.
- Никаких `juce::String`, `std::vector`, мьютексов и файлового I/O в `processBlock`.

### 3.3 Right-click меню на любом контроле

Контекстное меню (`juce::PopupMenu`) добавляется на:
- 6 лицевых крутилок (`RotaryKnob`), `FUZZ MODE`, `REGISTER`, оба футсвича, `MIX`, `OUT`;
- все 36 контролов `Advanced` (крутилки, тумблеры, сегменты, дропдауны).

Пункты:
1. `Learn MIDI CC…` — `router.armLearn(index)`; контрол получает подсветку ожидания (`LEARN`, пульсирующая рамка `#F0C76E`), при приходе CC — привязка создаётся и подсветка снимается; `Esc` отменяет Learn.
2. `Clear CC#XX` (активен, если привязка есть) — `router.clearParam(index)`.
3. `Reset to Preset Value` — тот же сброс к значению текущего пресета, что и double-click.

Индикация привязанных контролов: маленькая рубиновая точка `4 px` в углу контрола. `CORE_FUZZ_MODE`, `CORE_REGISTER`, `CORE_CLANK_ON`, `CORE_BOIL_ON` — дискретные: CC `0..127` маппится в индекс/порог (`>= 64` для Bool).

---

## 4. `AboutOverlay` — `src/ui/about_overlay.h/.cpp`

- **Точка входа:** кликабельный бренд `FEDOROV / TENEBRAE` в `TopSystemBar` (`rect = [12, 10, 84, 28]`), `mouseEnter/mouseExit` + лёгкое золотое подчёркивание при hover; клик открывает `AboutOverlay` поверх редактора (`setAlwaysOnTop(true)`, `toFront(true)`).
- **Геометрия и контент** строго из `assets/advanced_layout.json → about`:
  - затемнение всего окна `960×720` цветом `#0D0B0A`, `alpha = 0.72`;
  - карточка `640×430` по центру (`[160, 145]`), фон `#151311`, скругление `8 px`, двойная золотая рамка `#8A6D3B` (внешняя `1.2 px`, внутренняя `0.8 px` с `alpha 0.4`, inset `6 px`);
  - баннер `about_banner.jpg` `620×170` в `[170, 155]` (отступ `10 px`), рамка `1 px #6E5834`;
  - `TENEBRAE` — `EBGaramond12-Bold 24 px #E8D5AA`; подзаголовок `Pre-Amp DI Sculptor & Synth Fuzz` — `UISans Regular 12.5 px #C4B498`; разделитель `#3A3020`;
  - строки: `Version v0.5.0 · Maxim Fedorov (FEDOROV Audio)`, `4x HIIR SSE2 · ADAA1 · PolyBLEP · RegisterBrain`, `GNU GPLv3 · github.com/fedorov/tenebrae` — `UISans Regular 11.5 px #C8BCAA` / `#D8B878`;
  - кнопка `Close` `92×26` в `[434, 518]`.
- **Закрытие:** клик по `Close`, клик вне карточки, `Esc` (`keyPressed` при видимом оверлее); `onDismiss` возвращает фокус редактору.
- **Отрисовка изображения:** `ScopedSaveState` + `g.setColour(Colours::white)` + `highResamplingQuality` перед `drawImage`.

---

## 5. Обязательные правила runbook для 5B

1. **UTF-8:** все не-ASCII строки только через `juce::String::fromUTF8` (`·`, `—`, `→`, `×`, `…`); автотест `utf8_source_audit` = `0` нарушений по всему `src/`.
2. **Тултипы:** `TooltipWindow` с `setOpaque(false)`; не вешать `setTooltip` на контролы с плавающим readout (крутилки/`MIX`/`OUT`), чтобы не было двойных подсказок.
3. **Альфа перед блитами:** `ScopedSaveState` + `Colours::white` + `setOpacity(1.0f)` перед `drawImage*` (Codex, баннер About, существующие спрайты).
4. **Порядок видимости:** `addAndMakeVisible()` → только потом `setVisible(isActive)` (вкладки Advanced, оверлеи).
5. **`0 %` GUI CPU в тишине:** 60 FPS таймеры (выдвижение шторки, `RegisterBrain`-монитор, анимация черепа) спят, когда нет движения/сигнала; `RegisterBrain`-полосы обновляются только при открытой Tab IV и `reactive > 1e-4`.
6. **HiDPI:** геометрия в дизайн-координатах `960×720`, масштаб `85..150%` через `setDesignScale` без `setTransform`; Codex `384×384` покрывает `248 px @ 150%`.
7. **Undo/A-B/Presets:** 1 жест = 1 шаг Undo; double-click = значение текущего пресета; A/B и `Mix Lock` не ломаются при открытой шторке.
8. **DSP-инварианты:** `processBlock` без аллокаций/мьютексов/`juce::String`; `ParameterSnapshot` остаётся `std::array<float,48>`; `MidiCcRouter` не аллоцирует в аудиоконтуре.

---

## 6. План интеграции 5B (файлы)

| Файл | Изменение |
| :--- | :--- |
| `CMakeLists.txt` | `VERSION 0.5.0`; добавить `assets/advanced_layout.json` во вшиваемые ассеты; `NEEDS_MIDI_INPUT TRUE`. |
| `src/ui/advanced_layout.*` | Парсер `BinaryData::advanced_layout_json` в типизированные структуры (аналог `layout_loader.*`). |
| `src/ui/advanced_drawer.*` | Контейнер, вкладки, карточки, info-ячейки, Codex Canvas, spotlight, анимация 220 ms. |
| `src/ui/adv_controls.*` | `AdvMiniKnob` (спрайт `knob_tenebrae.png` Ø56), `AdvTogglePill`, `AdvSegmented`, `AdvGrid`, `AdvDropdown`; контекстное меню MIDI; подсветка Learn. |
| `src/ui/about_overlay.*` | Модальная карточка About. |
| `src/ui/spotlight_overlay.*` | Even-odd вуаль с вырезами вокруг связанных ручек + золотые кольца. |
| `src/processor/midi_cc_router.*` | Lock-free карта 128 CC → 48 индексов, Learn, ValueTree `MIDI_CC_MAP`. |
| `src/processor/plugin_processor.*` | Владеет `MidiCcRouter`; `processBlock` вызывает `router_.process(midiMessages, midiChannel)`; `acceptsMidi() == true`; `getStateInformation/setStateInformation` включают `MIDI_CC_MAP`. |
| `src/processor/plugin_editor.cpp` | Инстанцирует `AdvancedDrawer`, `SpotlightOverlay`, `AboutOverlay`; бренд в `TopSystemBar` открывает About; right-click меню на лицевых контролах; `setVisible` после `addAndMakeVisible`. |
| `src/ui/top_system_bar.*` | Кликабельный бренд с hover-подчёркиванием, `onBrandClicked`; кнопка `ADVANCED` открывает/закрывает шторку; индикация Learn. |
| `src/ui/rotary_knob.*`, `toggle_switch_3way.*`, `footswitch_button.*` | Callback `onContextMenu(paramId)`; индикатор привязанного CC; double-click остаётся пресетным. |
| `src/cli/tenebrae_ui_snapshot.cpp` | Новые режимы: `--drawer-tab N`, `--drawer-fuzz-mode M`, `--about`, `--midi-learn <ID> <CC>`, `--brain-mock`; JSON-метрики; self-test на 36 контролов и сохранение/восстановление `MIDI_CC_MAP`. |
| `src/scripts/validate_iter_5b.py` | Числовые гейты 5B (см. §7). |
| `docs/SPEC.md`, `TODO.md`, `CHANGELOG.md`, `docs/iterations/iter_5b/iter_5b_report.md` | Синхронизация As-Is и отчёт по 5 секциям. |

---

## 7. План проверки 5B

1. **Сборка:** Linux `tenebrae_ui_snapshot` + `tenebrae_cli`, Windows `Tenebrae_VST3`/`Tenebrae_Standalone`, `0` MinGW DLL, `3` экспорта, strip, `--system` deploy + MD5.
2. **DSP-регрессия:** `validate_iter_4b.py` (`36/36`) без изменений; `Null 0.0`, `Dead-Control 48/48`, `CPU < 0.032/0.07`, `Hibernation >= 3x`.
3. **36 контролов:** каждый из `35 ADV_* + SYS_MIDI_CHANNEL` присутствует ровно на своей вкладке, управляет APVTS, делает `1` шаг Undo, сбрасывается double-click в значение пресета.
4. **MIDI CC Learn:** `--self-test` симулирует CC → привязка → изменение параметра → `MIDI_CC_MAP` в state round-trip; `0` привязок к несуществующим ID; `processBlock` без аллокаций (проверка по коду/счётчикам).
5. **UI-рендеры (`--drawer-tab 0..4`, `--about`):** геометрия совпадает с `assets/advanced_layout.json`; вкладки, карточки, Codex, About не перекрываются; `0` обрезаний текста; Font Floor; контраст; spotlight; динамика Tab III (`BOIL/SUB/FOLD`); Tab IV монитор; Tab V карта CC.
6. **Ресурсы:** `0 %` GUI CPU при закрытой шторке и в тишине (таймеры стоят); бюджет `assets/` `<= 4.65 MiB` (5A: `4.5696 MiB`).
7. **Ассеты:** `codex_7` (`384×384 RGB`, края `< 45`) и `about_banner` (`930×255 RGB`, аспект `3.647`) читаются из `BinaryData` без пустого первого кадра.
8. **Документы:** `docs/SPEC.md <= 245` строк, ровно 7 разделов; отчёт 5 секций; Windows MD5 совпадает при deploy; `user/` не изменён.

---

## 8. Вопросы к Архитектору

1. Подтвердить визуальную приёмку мокапов 5A (`mockup_5a_tabs_1_to_3.png`, `mockup_5a_tabs_4_5_and_about.png`) и канонической геометрии `assets/advanced_layout.json`.
2. Подтвердить `NEEDS_MIDI_INPUT TRUE` / `acceptsMidi() == true` в 5B (нужно для реального CC в Ableton Live; на звук не влияет).
3. Подтвердить, что `LED`-индикация/подсветка Learn и точки привязки CC в 5B остаются векторными (без новых растровых ассетов, бюджет `<= 4.65 MiB`).
4. Подтвердить, что `MidiCcRouter` пишет параметры через `setValueNotifyingHost` на аудиопотоке по эталону `vst_glitch_knight` (без очереди и аллокаций), либо потребовать message-thread очередь — это изменит контракт §3.2.
5. Подтвердить, что раскладка `MIDI_CC_MAP` в состоянии плагина как отдельного дочернего `ValueTree` (вне APVTS) согласована с DAW-сессиями и пресетами (пользовательские пресеты в 4B не содержат CC-карту — она глобальная для плагина).
