# История Pole B Unity Trim: от статического trim в `BoilStage` до кнопки `out_trim` в Top System Bar

**Проект:** TENEBRAE by FEDOROV  
**Итерация:** 6 (`v1.0.0`, релиз опубликован)  
**Дата:** 2026-12-15  
**Коммиты:** код и релизная сборка — `ccce97080b50a5c5764b0ff3fa87159e219cbd27`; данный отчёт — отдельный docs-коммит (`main`, дерево чистое)  
**Статус:** реализовано, проверено, задеплоено в `C:\Program Files\Common Files\VST3\Tenebrae.vst3`; релиз опубликован: тег `v1.0.0` и GitHub Release https://github.com/maxikfedorov/vst_tenebrae/releases/tag/v1.0.0.

---

## 1. Executive Summary и хронология

| Этап | Что сделано | Ключевые цифры / артефакты |
| :--- | :--- | :--- |
| 0. До Итерации 6 | Pole B trim отсутствовал; существовали только stack trim `-0.5 / +2.2 / +0.9 dB` (`3C`) | При переключении `BOIL` на синтах/басу/чистом треке скачок `+4…+11 dB` |
| 1. Итерация 6, первый trim | В `BoilStage::configure()` добавлен статический параметрический output-trim по режиму и `CORE_BOIL` | `BOIL 0…-4.5 dB`, `SUB 0…-2.5 dB`, `FOLD 0…-7.5 dB`; без AGC/компрессора; `stack spread 0.0174 dB`; 14 пресетов finite |
| 2. Запрос Заказчика | «Трим можно отключить?» — предложено отключение, затем дана спецификация кнопки справа от `OUT` | Иконка `assets/icon_trim.png` из `user/pedal/icon_trim.png`, 14×14 в кнопке, состояние `poleBUnityTrim` default `true` |
| 3. Реализация toggle | Кнопка `out_trim` в `TopSystemBar`, `std::atomic<bool>` в `TenebraeEngine`, `ValueTree`-свойство вне APVTS, 48 ID сохранены | ON `#F0C76E` / OFF `#7A6E5C`; OFF → `poleBTrimDb = 0`; пресеты/A-B не сбрасывают |
| 4. Первый визуальный рендер | Сгенерирован `ui_trim_toggle_preview.png`; пресет-область `186 → 158 px`; кнопка сначала `22×22` | ON/OFF diff, цвета иконки подтверждены численно |
| 5. Правка размера | По замечанию Заказчика кнопка приведена к размеру замка: **`22×28`** | `mix_lock [702,10,22,28]`, `out_trim [800,10,22,28]` — идентичные `[w,h]` |
| 6. Валидация и деплой | Linux/Windows пересобраны, `validate_iter_6.py` — `44/44`, пакеты и системный деплой обновлены | VST3 MD5 `105fabe644e9c763f0149ab927ef237d`; `Setup.exe` / `Portable.zip` SHA256 обновлены |

---

## 2. От статического trim к отключаемой кнопке

### 2.1 Исходная предпосылка

В Итерации 6 была поставлена задача убрать скачок громкости Полюса B при включении футсвича `BOIL` без динамического AGC/компрессора. Требовался строго статический параметрический output-trim:

- `BOIL`: `0.0 dB` при `CORE_BOIL = 0%` → **`-4.5 dB`** при `100%`;
- `SUB`: `0.0 dB` → **`-2.5 dB`**;
- `FOLD`: `0.0 dB` → **`-7.5 dB`**.

Реализация в `src/dsp/boil_stage.h`:

```cpp
const double poleBTrimDb = unityTrim
                               ? ((mode_ == 0) ? 4.5 : (mode_ == 1) ? 2.5 : 7.5)
                               : 0.0;
gainLin_ = detail::exp10Db(gainDb_ - b_ * poleBTrimDb);
```

где `b_ = CORE_BOIL / 100` (`0…1`), `gainDb_ = ADV_BOIL_GAIN`. Первый вариант был жёстко включён (`unityTrim` ещё не было): `gainLin_ = exp10Db(gainDb_ - b_ * 4.5/2.5/7.5)`. `STACK_TRIM_DB = {-0.5, +2.2, +0.9}` перепроверен, spread `0.0174 dB`.

### 2.2 Первая фиксация `v1.0.0`

- Валидатор `validate_iter_6.py` получил гейты `dsp_poleB_trim_toggle_removes_attenuation` (позже, после добавления переключателя) и изначально проверял статический trim, 14 пресетов, RMS и NAM smoke.
- Измеренное RMS на `synth_riff_A1_48k.wav` (`--trim 1`): `A1 -26.092`, `B1 -27.879` (`-1.787 dB`), `B3 -18.053` (`+8.039 dB`) dBFS.
- Первая релизная сборка `v1.0.0` была задеплоена, но затем Заказчик спросил, можно ли отключить trim, и дал отдельную спецификацию кнопки.

### 2.3 Переход к отключаемому состоянию

Заказчик предложил сделать trim отключаемым и выдал контракт:

- кнопка с иконкой `assets/icon_trim.png` из `user/pedal/icon_trim.png`, 14×14 px внутри кнопки;
- справа от крутилки `OUT` в `TopSystemBar`, зеркально `Mix Lock` рядом с `MIX`;
- состояние `poleBUnityTrim` (default `true`) передавать в `TenebraeEngine` через lock-free `std::atomic<bool>`;
- сохранять в `ValueTree` состояния плагина **вне APVTS** (48 ID не менять);
- не сбрасывать при смене пресетов;
- ON: иконка золотая `#F0C76E`; OFF: приглушённая `#7A6E5C`, `BoilStage` работает без выходного ослабления (чистый буст в усилитель).

---

## 3. Реализация переключателя

### 3.1 DSP и RT-безопасность

| Файл | Изменение |
| :--- | :--- |
| `src/dsp/boil_stage.h` | `configure(..., int factor, bool unityTrim = true)`; при `unityTrim == false` `poleBTrimDb = 0.0`, `gainLin_` больше не ослабляется |
| `src/dsp/tenebrae_engine.h` | `alignas(64) std::atomic<bool> poleBUnityTrim_{true}`; методы `setPoleBUnityTrimEnabled(bool)` / `isPoleBUnityTrimEnabled()` |
| `src/dsp/tenebrae_engine.cpp` | `boil_.configure(lastSnapshot_, brain_.controls(), factor, poleBUnityTrim_.load(std::memory_order_relaxed))` |
| `src/processor/plugin_processor.h/.cpp` | `poleBUnityTrim_` (bool в processor) + проброс в `engine_`; запись/чтение свойства `poleBUnityTrim` в `ValueTree`; удаление свойства перед `apvts_.replaceState()` |

`processBlock` остаётся без аллокаций/мьютексов; `std::atomic<bool>` читается в аудио-потоке. При смене пресета `PresetManager::apply()` затрагивает только APVTS-параметры, `poleBUnityTrim_` не меняется; A/B также не сбрасывает.

### 3.2 Top System Bar и иконка

- `src/ui/top_system_bar.h/.cpp`: новый `BarButton::Kind::Trim` (`trimBtn`, `menuBtn`), tooltip с описанием ON/OFF, клик вызывает `processor.setPoleBUnityTrimEnabled(!processor.isPoleBUnityTrimEnabled())`.
- `assets/icon_trim.png`: добавление в `SpriteMipCache`; генерация в `src/scripts/calibrate_assets.py::build_trim_icon()` из `user/pedal/icon_trim.png` (`2048×2048` RGBA → glyph в `256×256` RGBA, `3 347 B`, отображается 14×14 px). Tint выполняется по альфа-маске: `#F0C76E` (ON) / `#7A6E5C` (OFF).
- Иконка вшивается через `BinaryData` (glob `assets/*.png` в CMake пересобирает ассеты автоматически).
- `tenebrae_ui_snapshot --trim 0|1` и `tenebrae_cli --trim 0|1` добавлены для численных/визуальных проверок; в JSON снапшота добавлено поле `poleB_unity_trim`.

### 3.3 Геометрия Top Bar

Первоначально кнопка была сделана `22×22` (`[800,13,22,22]`). Заказчик после просмотра рендера указал: **«по размеру только идентично замочку»**. В финальном варианте:

| Элемент | Rect (design 960×48) | Примечание |
| :--- | :--- | :--- |
| `preset` | `[294, 10, 158, 28]` | уменьшена с `186` до `158 px` |
| `next` | `[460, 10, 22, 28]` | сдвинут влево на `28 px` |
| `save` | `[490, 10, 28, 28]` | |
| `div_preset` | `[528, 14, 1, 20]` | |
| `advanced` | `[538, 10, 76, 28]` | |
| `div_adv` | `[624, 14, 1, 20]` | |
| `mix_label` / `mix_knob` | `[634,16,24,16]` / `[666,10,28,28]` | |
| `mix_lock` | `[702, 10, 22, 28]` | эталон размера |
| `out_label` / `out_knob` | `[732,16,24,16]` / `[764,10,28,28]` | |
| **`out_trim`** | **`[800, 10, 22, 28]`** | идентично `mix_lock` по `[w,h]`; `y=10`, высота `28`; иконка 14×14 центрирована |
| `meter` | `[831, 10, 86, 28]` | |
| `menu` | `[934, 10, 20, 28]` | без изменений |

`calibrate_assets.py` проверяет гейт `trim_button_22x22_right_of_out` (фактически проверяет `out_trim[2:] == mix_lock[2:]`, `out_trim.x == out_knob.right + 8`, `out_trim.y == out_knob.y`, зазор до `meter >= 8`).

### 3.4 Визуальная проверка

- Превью: `docs/iterations/iter_6/plots/ui_trim_toggle_preview.png` (`1500×1240`, `748 854 B`).
- Численно: crop кнопки `[800,10,22,28]` при 100% — diff ON vs OFF `23.447`; bright RGB ON `(152.68, 125.37, 73.10)`, OFF `(99.85, 85.27, 63.56)` (в 150% рендере кропы lock/ON/OFF совпадают — `(33×42)` при `scale=150%`).
- После замены `22×22 → 22×28` превью перегенерировано; `ui_front_clank.webp`, `ui_front_eclipse.webp`, `ui_advanced_register.webp` также пересобраны через `prepare_release_media.py` с новой кнопкой.

---

## 4. Проверка и метрики

| Проверка | Результат |
| :--- | :--- |
| `tenebrae_ui_snapshot --self-test` | `poleB_trim_default_on = true`, `poleB_trim_toggle_off = true`, `poleB_trim_survives_preset = true`, `poleB_trim_state_roundtrip = true`, `poleB_trim_ok = true`; общий `pass = true`, `36/36` Advanced, drawer/Spotlight sequence `true` |
| `validate_iter_6.py` | **`44/44 PASS`** |
| `validate_iter_4a / 4b / 5b / 5c` | `14/14`, `36/36`, `27/27`, `29/29` |
| DSP trim ON vs OFF, `B1` (`BOIL`) | RMS `-27.879 → -24.2545 dB` (`+3.6245 dB`), peak `-7.213 → -7.066 dBFS`, `non_finite = 0` |
| DSP trim ON vs OFF, `B2` (`SUB`) | RMS `-20.0734 → -18.5428 dB` (`+1.5306 dB`), peak `-7.132 → -6.344 dBFS`, `non_finite = 0` |
| DSP trim ON vs OFF, `B3` (`FOLD`) | RMS `-18.0533 → -14.5264 dB` (`+3.5269 dB`), peak `-2.028 → -0.150 dBFS`, `non_finite = 0` |
| Бюджет `assets/` | `36` файлов, `5 128 988 B` = **`4.8914 MiB`** (`<= 5.0 MiB`); `icon_trim.png` `3 347 B` |
| APVTS contract | ровно `48` ID, без новых параметров; `poleBUnityTrim` только в `ValueTree` |
| Windows build | VST3 `12 053 482 B` MD5 `105fabe644e9c763f0149ab927ef237d`; Standalone `13 630 552 B` MD5 `63bf53b569b29ec99a5bb7e9014a8e4e`; `0` MinGW DLL; 3 экспорта; `.rsrc`; stripped |
| System deploy | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`; source/dest MD5 `105fabe644e9c763f0149ab927ef237d`; per-user дубль отсутствует |
| `dist/Tenebrae_v1.0.0_Windows_x64_Setup.exe` | `9 026 819 B`, SHA256 `0e31b9d1892acb373e14c3629f6c2889aafa16fe33858671c2c2f028df62caa7`, NSIS `0` warnings |
| `dist/Tenebrae_v1.0.0_Windows_x64_Portable.zip` | `16 572 253 B`, SHA256 `9b03b301be8fae65f7f69419edaf9ac2bfffc43fd9a9cf21cc9e4406c8c92c11`, `sha256sum -c` PASS |

---

## 5. Проблемы, решения и текущее состояние

1. **Trim не слышен на `Init` / `Loathe Clank`.** По умолчанию (и в большинстве CLANK-пресетов) `CORE_BOIL_ON = 0`, Полюс B отсутствует в тракте, поэтому trim физически не влияет на громкость. Для проверки нужен пресет/состояние с включённым `BOIL` (`Bubbling Synth-Fuzz`, `Sub-Weight Wall`, `Metallic Wavefold`) или ручное включение футсвича `BOIL`; при ON→OFF ожидается рост `+3.6 / +1.5 / +3.5 dB RMS` для B1/B2/B3.
2. **Размер кнопки.** Первый рендер использовал `22×22`; после замечания «идентично замочку» кнопка приведена к `22×28` (`[800,10,22,28]`), проверка сравнивает размеры с `mix_lock`.
3. **Иконка без PNG-слоёв/цветовая тонировка.** Исходный `user/pedal/icon_trim.png` — `2048×2048` RGBA; в ассет сохранён нормализованный `256×256` белый glyph по альфа-каналу, а цвет задаётся в `BarButton::drawTintedIcon` (`#F0C76E` ON / `#7A6E5C` OFF), поэтому иконка читается на тёмном фоне и не зависит от исходного оттенка.
4. **Сохранение вне APVTS.** `poleBUnityTrim` добавлен в корневой `ValueTree` рядом с `uiScale/tooltips/reactiveArtwork/mixLocked` и удаляется из копии перед `apvts_.replaceState()`; старые состояния без свойства получают default `true`.
5. **Статус релиза.** Локальный коммит `ccce97080b50a5c5764b0ff3fa87159e219cbd27` (`release(v1.0.0): ...`) содержит все изменения кода/сборки; тег `v1.0.0` и GitHub Release опубликованы: https://github.com/maxikfedorov/vst_tenebrae/releases/tag/v1.0.0.
