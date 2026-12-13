
# TODO — Открытые задачи TENEBRAE

> **Правило:** здесь находятся **только незавершённые задачи**. После выполнения задача удаляется из `TODO.md` и переносится в `CHANGELOG.md` + `docs/SPEC.md`.

## Итерация 1A / 1B — Каркас, реестр APVTS, `tenebrae_cli` и NAM Amp-in-the-Loop стенд

- [ ] Спроектировать финальный реестр `APVTS` (`docs/PARAMETER_REGISTRY.md`) без дублей и UI-мусора.
- [ ] Подключить `JUCE 7.0.12` и собрать сквозной каркас (`tenebrae_dsp`, `TenebraeAssets`, `tenebrae_ui`, `Tenebrae_VST3/Standalone`, `tenebrae_cli`, `tenebrae_ui_snapshot`).
- [ ] Инициализировать сабмодули `NeuralAmpModelerCore` (`Dependencies/eigen`, `Dependencies/AudioDSPTools`) и собрать `nam_reamp_cli` (обёртка над `tools/render.cpp`: калибровка `input_level_dbu`, ресемплинг `44.1 -> 48 кГц`, fallback на физический 4x waveshaper).
- [ ] Собрать Python-стенд `reamp_bench.py` (3 `.nam` усилителя + IR + fallback waveshaper + психоакустические метрики).
- [ ] Пройти `Null Test == 0.0`, `Silence Sweep < -120 dBFS`, `Multi-SR x Block`, проверить деплой пустого `Tenebrae.vst3` в Ableton Live.

## Итерация 2A / 2B — DSP Полюс A (`CLANK` + `DI Sculpt` + `Amp Interface` + `Safety`)

- [ ] Спроектировать и откалибровать через NAM-стенд: Stage 0 (DC/Trim/Gate), De-Humbucker RLC, асимметричный Clank-шейпер (2x/4x phase-matched oversampling), Post-Clip Fizz LPF, in-line Pick-Attack, `PUSH`, `Amp Interface`, `Zero-Idle Hibernation` и `SafetyLimiter`.
- [ ] Перенести в боевой C++20, прогнать валидацию и послушать в Ableton Live.

## Итерация 3A / 3B — DSP Полюс B (`BOIL / SUB / FOLD` + `CORE`) и `REGISTER BRAIN`

- [ ] Спроектировать и откалибровать через NAM-стенд: Starved Voltage-Sag Fuzz (`BOIL`), Analog Sub-Octave Fuzz (`SUB`), Soft Wavefolder (`FOLD`), фазово-согласованный `CORE` кроссовер, порядок стека (`Clank->Boil` / `Boil->Clank` / `Parallel`).
- [ ] Реализовать и откалибровать `Register Brain` (`RAW / SMART / CHORD` на `BACF + Spectral Tilt + SPL-DET`) на 4 регистрах (ультраниз, низ, аккорды, лид).
- [ ] Перенести в C++20, пройти 100% `Dead-Control Audit`, проверить звук на 6 Benchmark Scenarios через 5150 / Diezel / Marshall.

## Итерация 4A / 4B — Лицевой UI (`1590DD`, `3+3` крутилки, `REGISTER`, `FUZZ MODE`, `Top System Bar`)

- [ ] Подготовить боевой ассет платы из `user/pedal/pedal_frame_v1.png`: обнулить матовый шум (`alpha < 8 -> 0`), порог альфы `128` (не `253`), проверить сокеты и запечённые подписи (см. `docs/reports/iter_0_report.md`).
- [ ] Откалибровать `pedal_body`, 6 чёрных ручек (диаметр референса `~168 px` в координатах фрейма против сокета `71 px`), `REGISTER` (база + 3 рычага + пружина), дискретный `FUZZ MODE`, 2 футсвича, LED и `Top System Bar` (`960×720`, воздух и читаемость из 6A).
- [ ] Реализовать боевой лицевой UI + Undo/Redo + A>B + Mix Lock + заводские пресеты + Windows VST3.

## Итерация 5A / 5B — Выдвижная шторка `Advanced` (5 вкладок), Codex-иллюстрации и MIDI CC Learn

- [ ] Спроектировать и реализовать 5 вкладок `Advanced` (макс. высота шторки `~435 px` при `960×720`), even-odd spotlight на верхний ряд `3+3`, `MidiCcRouter`, `Codex Miniature` (1:1 иллюстрации) и расширенный пресет-пак.

## Итерация 6 — Финальный QA, медиа-витрина, NSIS-инсталлятор и релиз `v1.0.0`

- [ ] Полный Multi-SR × Block Fuzz (`44.1..192 kHz` × `16..4096`), CPU/Hibernation аудит, 0 MinGW DLL.
- [ ] Подготовить `README.md`, `LICENSE` (GPLv3), UI-скриншоты, NSIS `Setup.exe`, `Portable.zip`, `SHA256SUMS.txt` и тег `v1.0.0`.

## Блокер Заказчика (входные данные)

- [ ] Положить в `user/nam/` 3 калиброванных профиля: `5150`, `Diezel`, `Marshall` (`.nam`, желательно `48 кГц`, с заполненным `metadata.input_level_dbu`) + опциональный эталонный 4x12 IR.
- [ ] Положить в `user/samples/` недостающие эталонные DI для 4-регистрового теста: ультраниз `D1–F#1` (`36–46 Гц`, Drop E / D) и широкие диссонансные аккорды в середине (`E2–E4`, `maj7` / `add9` / `sus2`).
