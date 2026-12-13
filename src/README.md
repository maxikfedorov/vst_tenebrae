# `src/` — карта исходников TENEBRAE

| Каталог | Ответственность | Текущее состояние |
| :--- | :--- | :--- |
| `src/dsp/` | C++20 DSP-ядро без GUI/APVTS | Не реализовано |
| `src/processor/` | Processor, Editor, APVTS adapter, presets, MIDI routing | Не реализовано |
| `src/ui/` | LookAndFeel, sprite cache, controls, Advanced drawer | Не реализовано |
| `src/cli/` | `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli` | Не реализовано |
| `src/scripts/` | Python/bootstrap/deploy и числовая валидация | `bootstrap_env.sh`, `deploy_vst3.sh`, `make_font_subsets.py`, `eda_pedal_assets.py`, `make_test_inputs.py` |

Правила: `AGENTS.md` и `docs/runbooks/`. Python запускается только из `.venv`; `user/` не изменяется.
