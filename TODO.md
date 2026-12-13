# TODO — Открытые задачи TENEBRAE

> Здесь находятся только незавершённые задачи. Выполненные пункты удаляются и фиксируются в `CHANGELOG.md` и `docs/SPEC.md`.

## Итерация 1B — каркас, APVTS, Linux-валидаторы и NAM-стенд

- [ ] Подключить `external/JUCE` tag `7.0.12` (`4f43011b96eb0636104cb3e433894cda98243626`) и проверить лицензионный режим проекта.
- [ ] Подключить header-only HIIR v1.50 (`51ec3c01a1762a42f37539f60d95f5ef515b0f4d`), оставить только SSE2-путь, `alignas(16)`, без AVX/AVX2/AVX-512.
- [ ] Инициализировать `NeuralAmpModelerCore` v0.7.0 (`a17870c3b0dfc0a3a49dc053d6f34d6bd2e7a018`) и submodules Eigen (`bc3b39870ecb690a623a3f49149a358b95c5781d`) / AudioDSPTools (`0827c6c2fc0deced568536142ea86f189e0b98a1`) только для Linux.
- [ ] Создать `CMakeLists.txt` с изолированным графом `tenebrae_dsp`, `TenebraeAssets`, `tenebrae_ui`, `TenebraePlugin`, `Tenebrae_VST3`, `Tenebrae_Standalone`, `tenebrae_cli`, `tenebrae_ui_snapshot`, `nam_reamp_cli`.
- [ ] Реализовать APVTS ровно по `docs/PARAMETER_REGISTRY.md`: `48` уникальных ID, один `SYS_MIDI_CHANNEL`, без UI-state и без дублей.
- [ ] Реализовать non-APVTS state: `UI_SCALE`, `TOOLTIPS`, `MIX_LOCK`, `MIDI_CC_MAP`, `A/B`.
- [ ] Собрать минимальный `tenebrae_dsp`: плоский POD `ParameterSnapshot`, HIIR 2x/4x, hard-bypass и нулевые аллокации в processing.
- [ ] Собрать сквозной каркас `Tenebrae_VST3` и `Tenebrae_Standalone`; проверить Windows static link, strip и три VST3-экспорта.
- [ ] Реализовать `tenebrae_cli` с режимами `null`, `silence`, `phase-mix`, `dead-control`, `multi-sr-block`, `hibernation`.
- [ ] Реализовать `tenebrae_ui_snapshot` с offscreen-рендером `960×720` и числовым layout-отчётом без vision.
- [ ] Реализовать `nam_reamp_cli` по `docs/iterations/iter_1a/iter_1a_skeleton_and_nam_spec.md`: stereo→mono, Lanczos A12, `validate_nam_file`, `Reset()`/`prewarm()`, калибровка, strict/fallback и OOD JSON.
- [ ] Реализовать `src/scripts/reamp_bench.py`: три NAM-профиля, 4x12 IR, физический 4x waveshaper fallback, метрики и `PASS/FAIL/BLOCKED`.
- [ ] Подтвердить `Null Test == 0.0` при `CORE_CLANK_ON=false && CORE_BOIL_ON=false` после `8 ms`.
- [ ] Подтвердить `Silence Sweep < -120 dBFS`, 50/50 phase ripple `< 0.5 dB`, `Dead-Control 100%`, `Multi-SR × Block` и `Hibernation >= 3x`.
- [ ] Собрать Windows x64 VST3/Standalone, проверить `objdump`, выполнить системный deploy `Tenebrae.vst3` и тест загрузки в Ableton Live.
- [ ] Оформить отчёт `docs/iterations/iter_1b/iter_1b_report.md`, обновить `docs/SPEC.md`, `TODO.md`, `CHANGELOG.md` и сделать атомарный коммит.

## Итерация 2A / 2B — DSP Полюс A (`CLANK` + `DI Sculpt` + `Amp Interface` + `Safety`)

- [ ] Спроектировать и откалибровать через NAM-стенд: Stage 0 (DC/Trim/Gate), De-Humbucker RLC, асимметричный Clank-шейпер, Post-Clip Fizz LPF, in-line Pick-Attack, `PUSH`, `Amp Interface`, `Zero-Idle Hibernation` и `SafetyLimiter`.
- [ ] Перенести в боевой C++20, прогнать валидацию и послушать в Ableton Live.

## Итерация 3A / 3B — DSP Полюс B (`BOIL / SUB / FOLD` + `CORE`) и `REGISTER BRAIN`

- [ ] Спроектировать и откалибровать через NAM-стенд: Starved Voltage-Sag Fuzz (`BOIL`), Analog Sub-Octave Fuzz (`SUB`), Lockhart Wavefolder (`FOLD`), фазово-согласованный `CORE` и порядок стека.
- [ ] Провести CPU-бенчмарк Lockhart+ADAA1 против `sin(k·pi·tanh(g·x))` по `ns/sample`, RMS error, THD и aliasing.
- [ ] Реализовать и откалибровать `Register Brain` на 4 регистрах: ультраниз, низ, аккорды, лид.
- [ ] Перенести в C++20, пройти 100% `Dead-Control Audit`, проверить 6 Benchmark Scenarios через 5150 / Diezel / Marshall.

## Итерация 4A / 4B — лицевой UI (`1590DD`, `3+3`, `REGISTER`, `FUZZ MODE`, Top Bar)

- [ ] Подготовить боевой ассет платы: `alpha<8→0`, порог альфы `128`, проверить сокеты и запечённые подписи.
- [ ] Откалибровать плату `702.5×648.0 px`, крутилки `Ø168 px` в координатах фрейма, тумблер, галетник, футсвичи, аддитивные LED и Top Bar с золотой линией/тенью.
- [ ] Реализовать боевой лицевой UI, Undo/Redo, A>B, Mix Lock, заводские пресеты и Windows VST3.

## Итерация 5A / 5B — `Advanced`, Codex-иллюстрации и MIDI CC Learn

- [ ] Реализовать 5 вкладок `Advanced` при высоте шторки не более `~435 px`, spotlight верхнего ряда, `MidiCcRouter`, `Codex Miniature` и расширенный пресет-пак.

## Итерация 6 — финальный QA, медиа-витрина, NSIS и релиз `v1.0.0`

- [ ] Пройти `44.1..192 kHz × 16..4096`, CPU/Hibernation аудит и подтвердить `0` MinGW DLL.
- [ ] Подготовить `README.md`, `LICENSE`, UI-скриншоты, NSIS `Setup.exe`, `Portable.zip`, `SHA256SUMS.txt` и тег `v1.0.0`.

## Блокер Заказчика — входные данные

- [ ] Перезаписать или подтвердить клиппинг DI: `66` сэмплов на полной шкале, пики трёх файлов `0.00 dBFS`; желателен запас `-3…-6 dBFS`.
- [ ] Добавить `metadata.input_level_dbu` (и желательно `output_level_dbu`) в выбранную рабочую тройку `.nam` либо подтвердить fallback-политику для `null`.
- [ ] Удалить или игнорировать корневой дубль `user/nam profiles/_t.nam`, совпадающий с Diezel Herbert `(Ch 2-) EOB bal`.
- [ ] Подтвердить эталонный 4x12 IR из `user/nam profiles/Cab/` (Mesa Oversized 4x12 V30) либо заменить его.
- [ ] Подтвердить, что полученные DI покрывают ультраниз `D1–F#1` и диссонансные аккорды `E2–E4`; при пробеле — дозаписать эталон.
