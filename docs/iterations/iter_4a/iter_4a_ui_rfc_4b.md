# Итерация 4B — RFC боевого UI: 4-стадийный аудио-реактивный корпус, 3-слойная крутилка, железо и 14 пресетов

**Проект:** TENEBRAE by FEDOROV  
**Основание:** Итерации 0 (CV-аудит), 3C (замороженное DSP-ядро `v0.3.5`), 4A (ассеты, `layout.json`, мокапы).  
**Фаза:** `A` — документ проектирования; боевой C++/CMake не изменялся.  
**Статус:** готово к реализации в `4B` после утверждения Архитектором.

---

## 1. Контракт ассетов и загрузка

| Ассет | Размер | Формат | Назначение |
| :--- | :--- | :--- | :--- |
| `assets/pedal_body.png` | `1054×972` | RGBA PNG | Очищенный корпус, кроп `365..1682 × 417..1632` + LANCZOS; 150% HiDPI |
| `assets/pedal_boil.jpg` | `1054×972` | RGB JPEG q86 | Полноразмерная стадия `BOIL`, тот же кроп; выровнена к `v1` |
| `assets/pedal_eclipse.jpg` | `1054×972` | RGB JPEG q86 | Полноразмерная стадия `ECLIPSE` |
| `assets/pedal_skull.jpg` | `1054×972` | RGB JPEG q86 | Полноразмерный аудио-реактивный пик (череп) |
| `assets/bg_tenebrae.jpg` | `1440×1080` | RGB JPEG q88 | Фон окна 4:3 |
| `assets/knob_tenebrae.png` | `512×512` | RGBA PNG | Плоско-освещённая чёрная крутилка, центр `(256,256)`, видимый `Ø 492.8 px` |
| `assets/layout.json` | — | JSON | Канонический контракт `960×720` |

**Загрузка в `4B`:**

1. В `CMakeLists.txt` расширить `file(GLOB TENEBRAE_ASSET_FILES ...)` масками `assets/*.jpg` и добавить `assets/layout.json` (сейчас вшиваются только `*.png`/`*.ttf`).
2. `TenebraeAssets` отдаёт JPEG как `const char*`; декодировать один раз в `SpriteMipCache` конструктора редактора, **синхронно до первого `paint()`** (runbook §1.6).
3. Полноразмерные стадии — TrueColor RGB того же кропа и размера, что `pedal_body.png`. Каждая накладывается **целиком** и обрезается по альфа-каналу `pedal_body.png` (`Graphics::drawImage` + `setImageResamplingQuality(highResamplingQuality)`).
4. `layout.json` парсить `juce::JSON::parse` один раз; координаты — `float` в дизайн-пространстве `960×720`.
5. Порядок отрисовки: фон → silhouette-edge glow → полноразмерная стадия (по альфе корпуса) → железо → LED glow → Top Bar.

**Инвариант геометрии:** все три стадии субпиксельно выровнены к `v1` (residual `< 0.1 px`) и используют один кроп, поэтому ни подписи, ни железо, ни силуэт не сдвигаются. Меняется только RGB-освещение всей платы в пределах альфы корпуса.

---

## 2. 4-стадийный и аудио-реактивный визуал

### 2.1 Выбор стадии

| Состояние | Условие | Полноразмерная стадия |
| :--- | :--- | :--- |
| `v1` | `CORE_BOIL_ON=false` | `pedal_body.png` (родной арт корпуса) |
| `boil` | `CORE_BOIL_ON=true` и `CORE_FUZZ_MODE=BOIL` | `pedal_boil.jpg` |
| `eclipse` | `CORE_BOIL_ON=true` и (`CORE_FUZZ_MODE=SUB` или `FOLD`) | `pedal_eclipse.jpg` |
| `skull_peak` | `eclipse` + `reactiveLevel > threshold` + оба канала ON | `pedal_eclipse.jpg` → `pedal_skull.jpg` |

Переходы — **380 ms** кроссфейд всего кадра (`juce::SmoothedValue` на альфу, без аллокаций). При смене `FUZZ_MODE` состояние переключается немедленно, RGB-кроссфейд длится 380 ms.

### 2.2 Backlit Translucent Glow

- Рисуется **только снаружи** силуэта корпуса: тонкая мягкая кайма `band_px=26`, `max_alpha=0.14`; внутри силуэта альфа строго `0`. Никакого мутного круглого пятна поверх рыцаря/черепа.
- Цвета: `CLANK` — янтарь `#E9AB45`; `BOIL` — оранжевый `#E0662A`; `ECLIPSE` (`CLANK+BOIL`) — алый `#C8241C`.
- Огибающая: **attack 35 ms / decay 180 ms**, one-pole; вход — `std::atomic<float> reactiveLevel`, заполняемый в `processBlock` из peak блока (lock-free, relaxed store).
- В покое и тишине `reactiveLevel < 1e-4` → таймер анимации останавливается, `repaint()` не вызывается: **0% GUI CPU**.

### 2.3 Проявление черепа

- `pedal_skull.jpg` проявляется только при `reactiveLevel` выше порога (`-12 dBFS` по блоку) и обоих включённых каналах.
- Кроссфейд черепа поверх `pedal_eclipse.jpg`: `smoothstep(t0, t1, level)`, `t0=-24 dBFS`, `t1=-8 dBFS`; спад — те же 180 ms.
- Оба слоя используют одну альфу корпуса, поэтому подписи и железо остаются на месте.
- Флаг `Reactive Artwork` в меню `...` отключает и glow, и череп; состояние хранится в `PropertiesFile`.

### 2.4 Бюджет производительности

- Все изображения предзагружены; в `paint()` — только `drawImage` из мипов.
- Таймер 60 FPS запускается только при `level > threshold` или активном 380 ms переходе.
- В тишине: 1 статичный `paint()` после изменения параметра, затем таймер стоит.

---

## 3. Контракт железа

### 3.1 Верхние 6 крутилок

- Видимый диаметр `Ø 72.110 px`, спрайт `74.44 px` (`496/512` полезной площади).
- Центры и зазоры — из `layout.json`; минимальный зазор между соседними ручками `24.321 px`, до запечённых подписей `13.08 px`, до шторки `y=304` `36.66 px`.
- Угол: `-135°..+135°`, значение параметра → угол линейно; `ParameterAttachment` + `convertTo0to1`.
- Слой 3 (`Static Specular Overlay`) рисуется **после** вращаемого спрайта и **не вращается**: конический блик верх-лево, тонкий светлый ободок фаски, глубина низ-право. Белая риска сохраняет контраст.

### 3.2 `REGISTER`

- Родная запечённая хромированная гайка `Ø 46.03 px` (внешний) / `Ø 19.59 px` (bore); `sw_base.png` **не используется** — иначе двойной контур.
- Рычаг `sw_lever_up/center/down.png` размером `80.61 px`, шарнир в центре гайки; `RAW=up`, `SMART=center`, `CHORD=down`.
- Хитбоксы слов `RAW/SMART/CHORD` справа от гайки — из `layout.json`, с padding `4/3 px`.
- 60 FPS пружина останавливается в покое; тень направленная.

### 3.3 `FUZZ MODE`

- 3 белые точки на дуге: `-34.055° / +0.260° / +34.175°` (асимметрия `0.12°`), радиус `≈40.7 px` на холсте.
- Крутилка `Ø 54.85 px`, спрайт `56.62 px`; белая риска бьёт строго в центр каждой точки.
- Строго дискретный перескок `0 ms`, drag `26 px/step`, жёсткие барьеры на краях.

### 3.4 Футсвичи

- **Вариант A:** родное запечённое хромированное кольцо + `fs_button.png`; `fs_base.png` не используется (нет «двойной гайки»).
- Видимый `Ø 56.05 px`, спрайт `62.80 px`; нажатие `scale 0.955`, `dy +1.1 px`, `brightness 0.84`; pressed-запас до hole `1.08–2.13 px`.
- Внутренний диаметр родного отверстия `51.4–52.4 px`, кнопка перекрывает кромку → **0 чёрных щелей** при нажатии.

### 3.5 LED

- Линзы: `CLANK` янтарь, `BOIL` рубин; радиус линзы `15.18 px`, bezel `22.04 px`.
- `R_bounds = 3 × r_lens = 45.54 px`, `hitTest = r_lens = 15.18 px`, аддитивное ядро + радиальное гало, `alpha = 0` на `0.95 × R_bounds = 43.27 px`.

### 3.6 Top System Bar и Advanced

- `0,0,960,48`, обсидиан `#151311`, нижняя золотая линия `1 px #8A6D3B` + тень `12 px`.
- Текст `#E8DCC8` на `#151311`: контраст `13.68:1`; dim `#A99777` — `6.51:1`.
- `IN/OUT` метр: воздух `6 px` между текстом и полосой.
- **Эталон семейства FEDOROV:** для `4B` взять проверенную геометрию, отступы, шрифты и контраст `Top System Bar` из `/home/maxim/projects/sandbox/vst_glitch_knight/src/ui/` (`top_system_bar.*`, `mini_knob`/`glow_led`/`sprite_mip_cache`), адаптировав палитру под обсидиан `#151311` и золото `#8A6D3B` TENEBRAE. Не изобретать заново сетку бара.
- Корпус: bounds `[157.525, 86.500, 644.951, 595.000]`, `frame_scale=0.4897119`; воздух сверху/снизу `38.5 px`.
- Шторка Advanced: верх `y=304`, высота `416 px`; все 6 крутилок и подписи (`bottom_y=293.648`) остаются видимыми с зазором `10.35 px`; spotlight связанных ручек.

---

## 4. Контракт 14 заводских пресетов

Полные 48-значные снимки — `docs/iterations/iter_4a/presets_4b.json`. Каждый пресет прогнан через `tenebrae_cli` на `synth_riff_A1_48k.wav`; гейт: `non_finite == 0`, `peak_db <= -0.09`, непустой WAV.

| # | Preset | Base | Сценарий MANIFEST | Ключевые overrides | Peak dB |
| ---: | :--- | :--- | :--- | :--- | ---: |
| 1 | Loathe Clank | A1 | Loathe Clank | — | -7.37 |
| 2 | Loathe Clank Bright | A3 | Loathe Clank | `TIGHT 70`, `PUSH 12`, `FIZZ 6500` | -4.80 |
| 3 | Fortin Tight | A2 | Modern Tight Boost | — | -0.12 |
| 4 | Fortin Tight Extreme | A2 | Modern Tight Boost | `TIGHT 95`, `PUSH 16`, `MUD 75` | -0.10 |
| 5 | Bubbling Synth-Fuzz | B1b | Bubbling Synth-Fuzz | — | -4.03 |
| 6 | Bubbling Breakdown | B1 | Bubbling Synth-Fuzz | `BOIL 95`, `WEIGHT 90`, `SPUTTER 70`, `BOIL_GAIN 6` | -7.16 |
| 7 | Sub-Weight Wall | B2 | Sub-Weight Doom | — | -6.34 |
| 8 | Sub-Weight Doom | B2 | Sub-Weight Doom | `WEIGHT 95`, `SUB_OCT 70`, `BOIL_GAIN 10`, `TONE 2600` | -5.22 |
| 9 | Metallic Wavefold | B3 | Metallic Wavefold | — | -0.15 |
| 10 | Metallic Wavefold Lead | B3 | Metallic Wavefold | `PUSH 6`, `TONE 2200`, `LEAD_SMOOTH 85` | -0.10 |
| 11 | Shoegaze Chords | B4 | Shoegaze Chords | — | -1.30 |
| 12 | Shoegaze Cathedral | B4 | Shoegaze Chords | `REGISTER CHORD`, `CHORD_ASSIST 90`, `CORE 65`, `OUT -2` | -3.91 |
| 13 | Singing Lead | A1 | Singing Lead | `REGISTER SMART`, `LEAD_SMOOTH 90`, `CLANK 45`, `PUSH 8` | -5.13 |
| 14 | JCM800 Crusher | B3 | JCM800 Crusher | `AMP Crunch`, `TONE 3000`, `FIZZ 4000`, `PUSH 5` | -0.10 |

**UI-контракт пресетов:** `< Preset* >`, `Save`, `A > B`, `Undo/Redo`, `Mix Lock`; `SYS_MIX` не создаёт второй параметр; A/B — два полных снимка в plugin `ValueTree` (не APVTS).

---

## 5. Обязательный блок `4B`: откат AVX2 и лимит CPU

Решение Архитектора по итогам 3C:

1. В `CMakeLists.txt` убрать `-march=x86-64-v3` **полностью** (и для Linux, и для MinGW) и оставить строго `-O3 -fno-math-errno -ffp-contract=fast -mfpmath=sse -msse2`.
2. Причина: безопасность стека/совместимость MinGW-w64 в DAW; AVX2 больше не является обязательным требованием.
3. Зафиксировать новый CPU-лимит: `RTF @ 96 kHz, full 4x, Mono Sum < 0.032` (вместо `< 0.025`). `Dual Mono < 0.07`.
4. Переписать `docs/SPEC.md`, `TODO.md`, `CHANGELOG.md` и отчёт `4B` по факту откатa; повторить `validate_iter_3c.py`/`tenebrae_cli --multi-sr-test` на SSE2-сборке.
5. Не менять DSP-математику и HIIR-домен; меняются только флаги сборки и лимит приёмки.

### 5.1 Чеклист реализации `4B`

- [ ] CMake: `*.jpg`, `layout.json` в `TenebraeAssets`; откат AVX2 → SSE2.
- [ ] `SpriteMipCache`: синхронная загрузка `pedal_body` + 3 полноразмерных стадии + knob/bg + мипы ≥ 1× физического 150%; альфа корпуса клипует стадии.
- [ ] Faceplate: 6 крутилок + Layer 3, `REGISTER`, `FUZZ MODE`, 2 футсвича, 2 LED по `layout.json`.
- [ ] Top Bar: FEDOROV/TENEBRAE, Undo/Redo, A>B, пресеты, Save, ADVANCED, MIX+Lock, OUT, IN/OUT метр, меню.
- [ ] Advanced drawer `y=304` с 5 вкладками, spotlight, сохранение размера/состояния.
- [ ] 4-стадийный полноразмерный кроссфейд + silhouette-edge glow (`max_alpha=0.14`) + череп + флаг `Reactive Artwork`.
- [ ] 14 пресетов, A/B, Undo/Redo, Mix Lock, MIDI CC.
- [ ] Живой тест в Ableton: оба полюса, все 4 стадии, 14 пресетов, 0% GUI CPU в тишине.
- [ ] Windows VST3/Standalone: `0` MinGW DLL, 3 экспорта, strip, системный деплой.

---

## 6. Вопросы к Архитектору

1. Подтвердить откат `-march=x86-64-v3 → -mfpmath=sse -msse2` и лимит `RTF < 0.032`.
2. Подтвердить выбор варианта A для футсвичей и варианта B для `REGISTER` (без `fs_base`/`sw_base`).
3. Подтвердить удаление `fs_base.png` и `sw_base.png` из `assets/` ради бюджета `≤ 3.8 MB` (они не используются выбранной посадкой).
4. Подтвердить порог черепа `-12 dBFS` и цвета glow.
5. Подтвердить 14 пресетов и их overrides; при необходимости Заказчик даст живой эталон.
