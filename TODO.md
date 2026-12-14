# TODO — Открытые задачи TENEBRAE

> Здесь находятся только незавершённые задачи. Выполненные пункты удаляются и фиксируются в `CHANGELOG.md` и `docs/SPEC.md`.

## Итерация 2B — остаток после базовой реализации

- [ ] Прослушать боевой C++ `A1`/`A2`/`A3` и `B1..B4` в Ableton Live, подтвердить характер и баланс.
- [ ] Подтвердить у Архитектора калибровочное отклонение A2: `DEHUM_MIX = 50%` и `CLANK = 30%` вместо `100%/15%` — без этого `Presence/Clank` на Diezel превышает `0.20`.

## Итерация 5B — боевые `AdvancedDrawer`, `AboutOverlay`, `MidiCcRouter`

- [ ] Вшить `assets/advanced_layout.json` в `TenebraeAssets`, поднять версию до `0.5.0`, включить MIDI input (`NEEDS_MIDI_INPUT TRUE`, `acceptsMidi() == true`).
- [ ] Реализовать `AdvancedDrawer` + `SpotlightOverlay`: 5 вкладок, 36 контролов строго из `advanced_layout.json`, выдвижение `220 ms` ease-out с остановкой таймера в покое, `ParameterAttachment` + `UndoManager`, double-click → значение текущего пресета, плавающий readout.
- [ ] Реализовать Codex Canvas: 7 полотен из `BinaryData`, рамка `#6E5834`, заголовок/описание; Tab III (`BOIL/SUB/FOLD`) динамически меняет полотно по `CORE_FUZZ_MODE`.
- [ ] Реализовать info-ячейки: `CLANK READOUT` (Pre-HPF Гц + LINKED/MANUAL), `LIVE BRAIN MONITOR` (4 полосы + f0 из атомиков `RegisterBrain`, сон при `RAW`/тишине), `MIDI CC LEARN MAP`.
- [ ] Реализовать `MidiCcRouter`: lock-free `CC -> paramIndex` (`128` атомиков, `0` аллокаций в `processBlock`), `MIDI_CC_MAP` в `ValueTree` состояния плагина вне APVTS, `SYS_MIDI_CHANNEL`, right-click меню (`Learn MIDI CC…`, `Clear CC#XX`, `Reset to Preset Value`).
- [ ] Реализовать `AboutOverlay` (`640×430`, баннер `about_banner.jpg`, `v0.5.0`, закрытие по `Close`/вне/`Esc`) и кликабельный бренд с hover-подчёркиванием в Top Bar.
- [ ] Добавить `validate_iter_5b.py` и режимы `tenebrae_ui_snapshot` (`--drawer-tab`, `--about`, `--midi-learn`), прогнать 4A/4B/5B, пересобрать и задеплоить Windows x64, синхронизировать `SPEC.md`/`TODO.md`/`CHANGELOG.md` и написать отчёт 5B.

## Итерация 6 — финальный QA, медиа-витрина, NSIS и релиз `v1.0.0`

- [ ] Пройти `44.1..192 kHz × 16..4096`, CPU/Hibernation аудит и подтвердить `0` MinGW DLL.
- [ ] Подготовить `README.md`, `LICENSE`, UI-скриншоты, NSIS `Setup.exe`, `Portable.zip`, `SHA256SUMS.txt` и тег `v1.0.0`.

## Блокер Заказчика — входные данные

- [ ] Перезаписать или подтвердить клиппинг DI: `66` сэмплов на полной шкале, пики трёх файлов `0.00 dBFS`; желателен запас `-3…-6 dBFS`.
- [ ] Добавить `metadata.input_level_dbu` (и желательно `output_level_dbu`) в выбранную рабочую тройку `.nam` либо подтвердить fallback-политику для `null`.
- [ ] Удалить или игнорировать корневой дубль `user/nam profiles/_t.nam`, совпадающий с Diezel Herbert `(Ch 2-) EOB bal`.
- [ ] Подтвердить эталонный 4x12 IR из `user/nam profiles/Cab/` (Mesa Oversized 4x12 V30) либо заменить его.
- [ ] Подтвердить, что полученные DI покрывают ультраниз `D1–F#1` и диссонансные аккорды `E2–E4`; при пробеле — дозаписать эталон.
