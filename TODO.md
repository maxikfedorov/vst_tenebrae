# TODO — Открытые задачи TENEBRAE

> Здесь находятся только незавершённые задачи. Выполненные пункты удаляются и фиксируются в `CHANGELOG.md` и `docs/SPEC.md`.

## Итерация 2B — остаток после базовой реализации

- [ ] Собрать Windows x64 `Tenebrae_VST3`/`Tenebrae_Standalone` и задеплоить (отложено по указанию Заказчика; Linux DSP и NAM-валидация уже зелёные).
- [ ] Прослушать боевой C++ `A1`/`A2`/`A3` в Ableton Live и подтвердить сохранение характера A1.
- [ ] Подтвердить у Архитектора калибровочное отклонение A2: `DEHUM_MIX = 50%` и `CLANK = 30%` вместо `100%/15%` — без этого `Presence/Clank` на Diezel превышает `0.20`.

## Итерация 3B — боевой C++20 Полюс B, `CORE`, `RegisterBrain`

- [ ] Перенести в C++20 `boil_stage.h` (`BOIL` starved rail/sputter, `SUB` register-safe flip-flop + 4-pole HPF/LPF, `FOLD` bounded sine + ADAA1) и `register_brain.h` (4 полосы, SFM/Tilt, YIN, blanking, веса).
- [ ] Интегрировать `CLANK + BOIL + CORE + routing` в единый 4x-домен `tenebrae_engine`, сохранив hard-bypass и `SYS_MIX`.
- [ ] Реализовать `Mono-Sum Single-Channel Fast Path` (дефолт) и подтвердить `RTF < 0.025 @ 96 kHz/4x/stereo`.
- [ ] Пройти `Dead-Control 48/48` (Tab III/IV/V и `SYS_MIDI_CHANNEL` через CC-маршрутизацию).
- [ ] Проверить `B1..B4` через NAM `5150/Diezel/Marshall`, `0` non-finite, `OOD <= 0.15`, отсутствие `<35 Hz` blocking distortion.
- [ ] Собрать Windows x64 `Tenebrae_VST3`/`Tenebrae_Standalone`, проверить `0` MinGW DLL и 3 экспорта, задеплоить и прослушать оба полюса в Ableton Live.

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
