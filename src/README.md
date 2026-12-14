# `src/` — карта исходников TENEBRAE

| Каталог | Ответственность | Текущее состояние |
| :--- | :--- | :--- |
| `src/dsp/` | C++20 DSP-ядро без GUI/APVTS/NAM | Реестр `48` параметров; Полюс A: `zdf_svf.h`, `di_sculpt_stage.h`, `clank_stage.h`, `amp_interface.h`, `pole_a_presets.h`; HIIR 2x/4x, hard-bypass, лимитер, гибернация |
| `src/processor/` | Processor, Editor, APVTS adapter | `48` APVTS ID, `TenebraeAudioProcessor`, скелет редактора `960×720` |
| `src/ui/` | LookAndFeel и вшитые шрифты | Палитра и `EBGaramond12`/`UISans` через `BinaryData` |
| `src/cli/` | `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli`, WAV I/O | Реализованы |
| `src/scripts/` | Bootstrap, EDA, synth, NAM bench, Pole A/B prototype, валидация, deploy | `bootstrap_deps.sh`, `reamp_bench.py`, `proto_clank_2a.py`, `proto_boil_register_3a.py`, `validate_iter_3a.py`, `validate_iter_2b.py`, `validate_iter_2a.py`, `validate_iter_1b.py` и прежние скрипты |

Правила: `AGENTS.md` и `docs/runbooks/`. Python запускается только из `.venv`; `user/` не изменяется; NAM никогда не линкуется в plugin.
