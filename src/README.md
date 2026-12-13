# `src/` — карта исходников TENEBRAE

| Каталог | Назначение | Статус (Итерация 0) |
| :--- | :--- | :--- |
| `src/dsp/` | Чистое C++20 DSP-ядро `tenebrae_dsp` (без GUI и APVTS, плоский POD `ParameterSnapshot`, ноль аллокаций в `processBlock`) | пусто |
| `src/processor/` | `AudioProcessor`, `Editor`, `ParameterLayout`, `Snapshot`, пресеты, `MidiCcRouter` | пусто |
| `src/ui/` | `LookAndFeel`, `SpriteMipCache`, кастомные контролы, `AdvancedDrawer` | пусто |
| `src/cli/` | `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli` | пусто |
| `src/scripts/` | Python-утилиты и EDA/валидация (строго в локальном `.venv`) | `bootstrap_env.sh`, `deploy_vst3.sh`, `make_font_subsets.py`, `eda_pedal_assets.py` |

Правила: см. `AGENTS.md` и `docs/runbooks/`. Боевой C++ код DSP/UI в Итерации 0 не пишется.
