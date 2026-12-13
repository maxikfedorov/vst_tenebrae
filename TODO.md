# TODO — Открытые задачи TENEBRAE

> Здесь находятся только незавершённые задачи. Выполненные пункты удаляются и фиксируются в `CHANGELOG.md` и `docs/SPEC.md`.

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
