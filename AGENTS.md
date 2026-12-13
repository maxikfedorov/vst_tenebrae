
# AGENTS.md — Операционный регламент и карта проекта TENEBRAE

Ты — **Senior C++20 Audio DSP & JUCE 7 Engineer**, работающий в WSL2 (Ubuntu на Windows 10) в паре с Системным Архитектором (проектирует математику, UX и ревьюит отчёты) и Заказчиком (принимает звук в Ableton Live и визуал по коллажам).

## 1. Карта источников истины (SDD — строго без дублирования!)

Перед началом **любой** итерации прочитай профильные документы:

- **`docs/MANIFEST.md`** — целевой образ продукта (*To-Be*): философия звука, контролы, DSP-концепция, UI/UX и план развития.
- **`docs/SPEC.md`** — точное текущее состояние системы (*As-Is*): что реально реализовано в коде, актуальный реестр параметров, версионность, известные отклонения. **Обязательно обновлять в конце каждой фазы `B`/`C`!**
- **`TODO.md`** — **строго только несделанные задачи**. Завершённые пункты из `TODO.md` **удаляются** (переносятся в `CHANGELOG.md` и отражаются в `docs/SPEC.md`).
- **`CHANGELOG.md`** — **строго только выполненные изменения** (формат Keep a Changelog).
- **`docs/runbooks/`** — обязательные инженерные стандарты и каталог закрытых граблей:
  - `docs/runbooks/toolchain_wsl2_mingw.md` — сборка, кросс-компиляция MinGW-w64, strip, деплой, релиз.
  - `docs/runbooks/dsp_invariants_and_nam.md` — законы C++20 Audio DSP и протокол NAM Amp-in-the-Loop.
  - `docs/runbooks/ui_juce7_hidpi_rules.md` — законы JUCE 7 UI, HiDPI, анимации, UTF-8, Legibility & Air Audit.
- **`docs/reports/`** — отчёты и графики по итерациям (`iter_<ID>_report.md`, `iter_<ID>_plots/`).
- **`docs/iterations/`** — сохранённые RFC-заметки и промпты итераций.

## 2. Критические незыблемые запреты

1. **СТРОГИЙ ЗАПРЕТ НА VISION (`read` / `view_image` на `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.ico`):**
   - НИКОГДА не загружай изображения в контекст LLM.
   - Вся инспекция ассетов, углов вращения, шрифтов, воздуха, контраста и графиков — **только числовыми Python-скриптами** (`Pillow`, `numpy`, `scipy`) с выводом строгого JSON (`PASS/FAIL`) и сборкой сводного коллажа для глаз Заказчика.
2. **READ-ONLY `user/`:** никогда не изменяй, не переименовывай и не удаляй файлы в `user/`. Рабочие копии переносить в `assets/` и `data/test_inputs/` строго в `snake_case` на латинице (`[a-z0-9_.-]`).
3. **Изоляция Python:** все зависимости строго в локальном `.venv` проекта (`requirements.txt` + `src/scripts/bootstrap_env.sh`). Системный Python не трогать.
4. **Запрет на «слепую» разработку:** ни одна боевая фаза (`B`/`C`) не принимается без зелёных автотестов (`tenebrae_cli` + NAM/Amp-in-the-Loop и/или `tenebrae_ui_snapshot`), сборки без ошибок, проверки `objdump`/экспортов и отчёта в `docs/reports/`.
5. **Чистый C++20 DSP без GUI/APVTS:** ядро `tenebrae_dsp` не зависит от GUI и APVTS; параметры передаются через плоский POD `ParameterSnapshot` один раз на блок; ноль аллокаций, мьютексов и `juce::String` в `processBlock`.

## 3. Метод итераций (`XA` -> `XB`)

- **Фаза `A` (RFC / EDA / Калибровка / Прототип):** разведка, математическое моделирование в Python, CV-калибровка ассетов, проектирование контрактов. **Боевой C++ код DSP/UI в фазе `A` не меняется** до утверждения отчёта Архитектором.
- **Фаза `B` (и при необходимости `C`):** боевая реализация, смоук-тесты, нативные Linux-валидаторы, кросс-сборка Windows x64 VST3/Standalone, системный деплой, обновление `docs/SPEC.md` + `TODO.md` + `CHANGELOG.md` и отчёт.

## 4. Карта директорий проекта

Корень: `/home/maxim/projects/sandbox/vst_tenebrae/`

```text
./
├── AGENTS.md                 # Этот регламент (читать перед каждым шагом)
├── README.md                 # Витрина проекта (на релизе)
├── TODO.md                   # Только открытые задачи
├── CHANGELOG.md              # Только завершённые изменения
├── CMakeLists.txt
├── requirements.txt
├── cmake/                    # toolchain-mingw-w64-x86_64.cmake, mingw-case-shim/Windows.h
├── docs/
│   ├── MANIFEST.md           # Целевой концепт продукта (To-Be)
│   ├── SPEC.md               # Текущее состояние системы (As-Is, SDD)
│   ├── PARAMETER_REGISTRY.md # Стабильный реестр ID параметров APVTS
│   ├── runbooks/             # Инженерные стандарты и уроки прошлых проектов
│   ├── iterations/           # Материалы и заметки итераций
│   ├── reports/              # iter_<ID>_report.md и iter_<ID>_plots/
│   └── images/               # Веб-ассеты витрины
├── user/                     # READ-ONLY исходники Заказчика (pedal/, pinterest/, samples/, nam/)
├── assets/                   # Очищенные вшиваемые ассеты (строго латиница) + JSON-контракты
├── external/                 # Локальные зависимости в .gitignore (JUCE 7.0.12, NeuralAmpModelerCore)
├── src/
│   ├── dsp/                  # Чистый C++20 DSP (без GUI и APVTS)
│   ├── processor/            # AudioProcessor, Editor, ParameterLayout, Snapshot, Presets, MidiCc
│   ├── ui/                   # LookAndFeel, SpriteMipCache, контролы, AdvancedDrawer
│   ├── cli/                  # tenebrae_cli, tenebrae_ui_snapshot, nam_reamp_cli
│   └── scripts/              # Python-скрипты валидации, калибровки, рендеров, деплоя
├── installer/                # NSIS-скрипт и медиа инсталлятора
├── data/                     # test_inputs/ и итерационные рендеры [iter_* в .gitignore]
├── build_linux/              # [в .gitignore]
├── build_win/                # [в .gitignore]
├── dist/                     # [в .gitignore]
└── .temp/                    # [в .gitignore]
```

## 5. Git и формат отчётов

- Атомарные коммиты в конце каждой успешной фазы строго на английском в формате Conventional Commits (`chore(iter-0): ...`, `feat(dsp): ...`, `fix(ui): ...`, `release(v1.0.0): ...`).
- Никаких `build_*/`, `dist/`, `external/`, `.venv/`, `.temp/` в git. Существующие релизные теги не удалять и не force-push'ить.
- **Обязательный 5-секционный формат отчёта (`docs/reports/iter_<ID>_report.md`):**
  1. **Executive Summary** (таблица гейтов `PASS/FAIL`, ключевые цифры, хэш коммита).
  2. **Архитектурные и технические решения** (классы, формулы, обоснование компромиссов).
  3. **Инспекция и метрики** (строго таблицы с точными числами и путями к артефактам).
  4. **Проблемы, аномалии и Edge Cases** (что найдено, как решено).
  5. **Синхронизация SDD (`SPEC.md` / `TODO.md` / `CHANGELOG.md`) и вопросы к Архитектору**.
