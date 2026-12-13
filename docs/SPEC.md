# TENEBRAE — текущая системная спецификация (As-Is)

**Область:** фактическое содержимое репозитория и рабочие контракты.

**Ветка:** `main`.

**C++ runtime:** не реализован.

## 1. Назначение и границы системы

TENEBRAE — проект pre-amp DI Sculptor и synth-fuzz для гитарного DI перед хайгейн-усилителем. Репозиторий содержит SDD-контур, числовой аудит ассетов, контракты параметров/DSP и детерминированные тестовые входы. Боевые C++ DSP, processor, UI, CLI и сборочный граф отсутствуют. Внешние NAM-исходники присутствуют только как локальная Linux-разведка и не входят в продукт.

## 2. Карта модулей

| Путь | Ответственность |
| :--- | :--- |
| `AGENTS.md` | Операционный регламент, SDD-правила, запреты, формат итераций. |
| `docs/MANIFEST.md` | Целевой продукт и UX. |
| `docs/SPEC.md` | Текущее состояние репозитория. |
| `docs/PARAMETER_REGISTRY.md` | Контракт `48` APVTS ID; runtime-реализации нет. |
| `docs/iterations/` | Подкаталоги итераций: отчёт `iter_<ID>_report.md`, графика в `plots`, RFC/спецификации и материалы. |
| `docs/runbooks/` | Toolchain, DSP/NAM и JUCE UI инварианты. |
| `TODO.md` | Только незавершённые задачи. |
| `CHANGELOG.md` | Только выполненные изменения. |
| `assets/` | `4` шрифта и `11` PNG-спрайтов. |
| `cmake/` | MinGW toolchain и `Windows.h` case-shim. |
| `requirements.txt` | Python-зависимости. |
| `src/scripts/` | Bootstrap, EDA ассетов и входов, synth-генератор, font subsets, Windows deploy. |
| `src/dsp/` | Пусто; C++ DSP не реализован. |
| `src/processor/` | Пусто; processor/APVTS не реализованы. |
| `src/ui/` | Пусто; UI не реализован. |
| `src/cli/` | Пусто; CLI не реализованы. |
| `installer/` | Пусто; NSIS не реализован. |
| `data/test_inputs/` | Локальные DI/IR и шесть синтетических WAV; WAV игнорируются Git. |
| `user/gtr audio/` | `8` DI-записей Заказчика; read-only, игнорируются Git. |
| `user/nam profiles/` | `527` `.nam` и `10` cab IR (`169` активных профилей, `358` в `_trash`); read-only, игнорируется Git. |
| `external/NeuralAmpModelerCore/` | Локальный shallow clone NAM v0.7.0; Git игнорирует каталог. |
| `user/` | Read-only исходники Заказчика. |

## 3. Внешние контракты и точки входа

| Точка | Вход | Выход |
| :--- | :--- | :--- |
| `src/scripts/bootstrap_env.sh` | `requirements.txt` | Локальный `.venv` и проверка импортов. |
| `src/scripts/eda_pedal_assets.py` | `user/pedal/`, `user/pinterest/`, `assets/`, WAV | `iter_0_eda.json`, `iter_0_env.json`, контактный лист. |
| `src/scripts/make_test_inputs.py` | Константы генератора | Шесть WAV и `iter_1a_synth_inputs.json`. |
| `src/scripts/eda_user_inputs.py` | `user/gtr audio/`, `user/nam profiles/` | `iter_1a_user_inputs.json`; файлы `user/` не изменяются. |
| `src/scripts/make_font_subsets.py` | Системные EB Garamond/Liberation Sans | Четыре TTF в `assets/`. |
| `src/scripts/deploy_vst3.sh` | `Tenebrae.vst3` bundle | Системный Windows VST3 или debug per-user путь. |
| `docs/PARAMETER_REGISTRY.md` | Архитектурный контракт | Стабильные ID, диапазоны, defaults и роли. |
| `docs/iterations/iter_1a/iter_1a_skeleton_and_nam_spec.md` | Контракт 1B | CLI synopsis, калибровка, телеметрия, target graph. |

- Синтетические WAV: RIFF/WAVE, `48 kHz`, mono, IEEE float32, без timestamped `PEAK` chunk.
- Мигрированные DI/IR: `44.1 kHz`, stereo, `22.0 s`.
- Входы Заказчика: `8` DI WAV (`48 kHz`, `24 bit`, stereo, `25.0 s`) и `527` `.nam` (`48 kHz`, v0.7.0, `SlimmableContainer`) + `10` mono cab IR.
- `nam_reamp_cli`, `tenebrae_cli`, `tenebrae_ui_snapshot` и plugin entry points не реализованы.
- `deploy_vst3.sh` по умолчанию использует `C:\Program Files\Common Files\VST3\Tenebrae.vst3`.

## 4. Ключевые сущности и схемы данных

| Сущность | Схема |
| :--- | :--- |
| Parameter registry | `ID`, `Display Name`, `Type`, `Range`, `Taper`, `Default`, `Unit`, `Smoothing`, `UI Location`, `Physical Role`. |
| APVTS contract | `10 CORE_*` + `3 SYS_*` + `35 ADV_*`; `SYS_MIDI_CHANNEL` имеет один экземпляр. |
| Non-APVTS state | `UI_SCALE`, `TOOLTIPS`, `MIX_LOCK`, `MIDI_CC_MAP`, `A/B`. |
| EDA JSON | `schema`, `generated_by`, `vision_used`, `inventory`, `frame`, `reference`, `hardware_sockets`, `labels`, `leds_and_diff`, `background`, `migrated_sprites`, `test_inputs`, `gates`. |
| Synth JSON | `schema_version`, `generator`, `deterministic`, `format`, `environment`, `files`, `gate_summary`, `all_pass`. |
| C++ data schemas | Не реализованы. |

Факты ассетов:

- `pedal_frame_v1.png`: RGBA `2048×2048`; `6` чистых сокетов `Ø71.3 px`; эталонная крутилка `Ø168 px`.
- Подписи верхнего ряда запечены в `y 813..839`; LED-линзы запечены негорящими.
- Матовый остаток вне силуэта: `37 591 px`; `alpha=253`: `667 px`.
- Холст: `960×720`; Top Bar `48 px`; плата `702.5×648.0 px`; масштаб `0.534653`.
- Контракт UI: крутилка `~89.8 px`; золотая линия и тень под Top Bar; аддитивное свечение LED.
- `background_v1.jpeg` — PNG `2336×1752`, ровно `4:3`.

Факты входов Заказчика (`iter_1a_user_inputs.json`):

- Все `8` WAV: RIFF, PCM tag `1`, `2` канала, `48 000 Hz`, `24 bit`, block align `6`, `1 200 000` кадров, RIFF/data-размеры согласованы.
- Младший байт `24`-битных сэмплов ненулевой в `99.37–99.61%` случаев — это истинные `24 bit`, а не `16 bit` с padding.
- Пики: `-6.09…0.00 dBFS`; RMS `-28.70…-22.31 dBFS`; DC `|offset| < 5e-5`; центроид `230–672 Hz`.
- Нижняя отслеженная периодичность: `34.51–99.17 Hz`; энергия `<120 Hz`: `0.16–16.37%`.
NAM-библиотека:

- `527` файлов: `358` в `_trash`, `169` активных (`45` Amp, `123` Amp+Cab, `1` корневой `_t.nam`).
- Активные семейства: `Diezel 57`, `Peavey 6505 51`, `Friedman 32`, `Marshall 16`, `Peavey 5150 12`, `Other 1`.
- Все: version `0.7.0`, architecture `SlimmableContainer`, `48 000 Hz`; JSON валиден у 527 из 527.
- `input_level_dbu` присутствует у 147 из 527 (111 из 169 активных); `output_level_dbu` — у 111 из 527.
- `_t.nam` побайтово дублирует `user/nam profiles/Amp/Diezel Herbert/Diezel Herbert ~ (Ch 2-) EOB bal [18dBu] ~ kenazmusic ~ t57816.nam`.
- Рекомендуемая amp-only тройка: `Peavey 5150 ~ Green`, `Diezel Herbert ~ (Ch 2-) EOB bal`, `Marshall JCM800 2203 ~ P5 B5 M5 T5 MV5 G5`; у всех трёх `input_level_dbu` отсутствует.
- IR: `10` mono WAV (`5` файлов `44.1 kHz`, `5` файлов `48 kHz`); `9` PCM `24 bit`, `1` IEEE float32; есть Mesa Oversized 4x12.

## 5. Конфигурация и внешние интеграции

| Компонент | Фактическое состояние |
| :--- | :--- |
| Python | `.venv`, Python `3.10.12`. |
| Python packages | numpy `2.0.2`, scipy `1.14.1`, matplotlib `3.9.4`, soundfile `0.13.1`, Pillow `11.3.0`, fontTools `4.65.0`. |
| Host toolchain | cmake `3.22.1`, ninja `1.10.1`, g++ `11.4.0`, MinGW-w64 posix GCC `10`, binutils `2.38`, makensis `3.08-2`. |
| NAM | v0.7.0, commit `a17870c3b0dfc0a3a49dc053d6f34d6bd2e7a018`, MIT; submodules не инициализированы. |
| JUCE | Не подключён. |
| HIIR | Не подключён. |
| NAM profiles | `527` `.nam`; активных `169`; покрытие `Diezel`, `Peavey 5150`, `Peavey 6505`, `Marshall`, `Friedman`. |
| NAM calibration | `input_level_dbu` у 147 из 527; у рекомендуемой тройки отсутствует. |
| Cab IR | `10` mono WAV, `44.1` и `48 kHz`; есть Mesa Oversized 4x12. |
| Customer DI | `8` WAV в `user/gtr audio/`; 48 kHz / 24 bit / stereo; `66` сэмплов на полной шкале. |
| Windows target | Bundle не собран; deploy-скрипт проверен только синтаксически и через `--help`. |

- `.gitignore` исключает зависимости, окружения, сборки, временные данные и все WAV/NAM/AIFF/FLAC внутри `user/`.
- `user/pedal/` и `user/pinterest/` версионируются; `user/gtr audio/` и `user/nam profiles/` не версионируются.
- Имена файлов и каталогов Заказчика не `snake_case`; переименование запрещено из-за read-only правила.
- DI-каналы не побитово идентичны, но коррелируют `1.000000` с максимальной разницей `2–3 LSB`.
- `66` сэмплов DI достигают полной шкалы; это локальная особенность входов, а не ошибка чтения.
- `pedal_reference.jpeg` и `background_v1.jpeg` являются PNG-контейнерами.

## 6. Инварианты и жёсткие ограничения

- Vision-анализ изображений запрещён; инспекция выполняется только численно.
- `user/` не изменяется.
- Python используется только через `.venv`.
- Боевой C++ и сборочный граф в текущем состоянии отсутствуют.
- NAM не является зависимостью plugin; Linux-only контракт зафиксирован документально.
- Контракт hard-bypass: оба канала выключены → после `8 ms` `out[n]=in[n]` побитово и `Null Test == 0.0`; runtime не реализован.
- Контракт DSP: один HIIR-домен, ADAA1 в `double`, Zero-Point Law, ZDF SVF, `RTF < 0.025 @ 96 kHz`; runtime не реализован.
- Шрифты `EBGaramond12` неполны по части математических символов; числовые readouts используют `UISans`.
- Плата требует очистки `alpha<8→0` и порога непрозрачности `128` до UI-использования.
- Top Bar без разделителя имеет контраст `1.42:1`; разделитель включён в UI-контракт.
- Синтетический генератор не добавляет время генерации в WAV или JSON.

## 7. Команды запуска и проверки

```bash
bash src/scripts/bootstrap_env.sh
.venv/bin/python src/scripts/eda_pedal_assets.py
.venv/bin/python src/scripts/eda_user_inputs.py
.venv/bin/python src/scripts/make_test_inputs.py
.venv/bin/python -m py_compile src/scripts/eda_pedal_assets.py src/scripts/eda_user_inputs.py src/scripts/make_test_inputs.py
bash -n src/scripts/bootstrap_env.sh src/scripts/deploy_vst3.sh
bash src/scripts/deploy_vst3.sh --help
git -C external/NeuralAmpModelerCore rev-parse HEAD
wc -l docs/SPEC.md
git status --short
```

Ожидаемые проверки:

- `make_test_inputs.py`: `58/58 PASS`, шесть идентичных SHA256 при повторном запуске.
- `eda_pedal_assets.py`: JSON и контактный лист создаются; известные `FAIL` описаны в отчёте.
- `docs/SPEC.md`: не более `250` строк и ровно семь разделов.
- `git status --short`: пусто после коммита.
