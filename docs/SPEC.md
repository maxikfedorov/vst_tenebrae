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
| `docs/iterations/` | RFC DSP, каркаса 1B и NAM-стенда. |
| `docs/reports/` | Отчёты и строгие JSON-артефакты проверок. |
| `docs/runbooks/` | Toolchain, DSP/NAM и JUCE UI инварианты. |
| `TODO.md` | Только незавершённые задачи. |
| `CHANGELOG.md` | Только выполненные изменения. |
| `assets/` | `4` шрифта и `11` PNG-спрайтов. |
| `cmake/` | MinGW toolchain и `Windows.h` case-shim. |
| `requirements.txt` | Python-зависимости. |
| `src/scripts/` | Bootstrap, EDA, synth-генератор, font subsets, Windows deploy. |
| `src/dsp/` | Пусто; C++ DSP не реализован. |
| `src/processor/` | Пусто; processor/APVTS не реализованы. |
| `src/ui/` | Пусто; UI не реализован. |
| `src/cli/` | Пусто; CLI не реализованы. |
| `installer/` | Пусто; NSIS не реализован. |
| `data/test_inputs/` | Локальные DI/IR и шесть синтетических WAV; WAV игнорируются Git. |
| `external/NeuralAmpModelerCore/` | Локальный shallow clone NAM v0.7.0; Git игнорирует каталог. |
| `user/` | Read-only исходники Заказчика. |

## 3. Внешние контракты и точки входа

| Точка | Вход | Выход |
| :--- | :--- | :--- |
| `src/scripts/bootstrap_env.sh` | `requirements.txt` | Локальный `.venv` и проверка импортов. |
| `src/scripts/eda_pedal_assets.py` | `user/pedal/`, `user/pinterest/`, `assets/`, WAV | `iter_0_eda.json`, `iter_0_env.json`, контактный лист. |
| `src/scripts/make_test_inputs.py` | Константы генератора | Шесть WAV и `iter_1a_synth_inputs.json`. |
| `src/scripts/make_font_subsets.py` | Системные EB Garamond/Liberation Sans | Четыре TTF в `assets/`. |
| `src/scripts/deploy_vst3.sh` | `Tenebrae.vst3` bundle | Системный Windows VST3 или debug per-user путь. |
| `docs/PARAMETER_REGISTRY.md` | Архитектурный контракт | Стабильные ID, диапазоны, defaults и роли. |
| `docs/iterations/iter_1A_skeleton_nam_spec.md` | Контракт 1B | CLI synopsis, калибровка, телеметрия, target graph. |

- Синтетические WAV: RIFF/WAVE, `48 kHz`, mono, IEEE float32, без timestamped `PEAK` chunk.
- Мигрированные DI/IR: `44.1 kHz`, stereo, `22.0 s`.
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

## 5. Конфигурация и внешние интеграции

| Компонент | Фактическое состояние |
| :--- | :--- |
| Python | `.venv`, Python `3.10.12`. |
| Python packages | numpy `2.0.2`, scipy `1.14.1`, matplotlib `3.9.4`, soundfile `0.13.1`, Pillow `11.3.0`, fontTools `4.65.0`. |
| Host toolchain | cmake `3.22.1`, ninja `1.10.1`, g++ `11.4.0`, MinGW-w64 posix GCC `10`, binutils `2.38`, makensis `3.08-2`. |
| NAM | v0.7.0, commit `a17870c3b0dfc0a3a49dc053d6f34d6bd2e7a018`, MIT; submodules не инициализированы. |
| JUCE | Не подключён. |
| HIIR | Не подключён. |
| NAM profiles | В репозитории отсутствуют. |
| Live DI | В репозитории отсутствуют. |
| Windows target | Bundle не собран; deploy-скрипт проверен только синтаксически и через `--help`. |

- `.gitignore` исключает зависимости, окружения, сборки, временные данные и бинарные тестовые входы.
- `user/pedal/` и `user/pinterest/` версионируются; пользовательские NAM/DI-бинарники исключены.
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
.venv/bin/python src/scripts/make_test_inputs.py
.venv/bin/python -m py_compile src/scripts/eda_pedal_assets.py src/scripts/make_test_inputs.py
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
