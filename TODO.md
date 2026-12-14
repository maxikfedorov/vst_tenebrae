# TODO — Открытые задачи TENEBRAE

> Здесь находятся только незавершённые задачи. Выполненные пункты удаляются и фиксируются в `CHANGELOG.md` и `docs/SPEC.md`.

## Итерация 2B — остаток после базовой реализации

- [ ] Прослушать боевой C++ `A1`/`A2`/`A3` и `B1..B4` в Ableton Live, подтвердить характер и баланс.
- [ ] Подтвердить у Архитектора калибровочное отклонение A2: `DEHUM_MIX = 50%` и `CLANK = 30%` вместо `100%/15%` — без этого `Presence/Clank` на Diezel превышает `0.20`.

## Итерация 4B — боевой лицевой UI (`1590DD`, `3+3`, `REGISTER`, `FUZZ MODE`, Top Bar)

- [ ] `CMakeLists.txt`: добавить `assets/*.jpg` и `assets/layout.json` в `TenebraeAssets`; убрать `-march=x86-64-v3`, оставить `-mfpmath=sse -msse2`; закрепить `RTF @ 96 kHz, full 4x, Mono Sum < 0.032`.
- [ ] `SpriteMipCache`: синхронная загрузка `pedal_body`, 3 полноразмерных `pedal_*.jpg`, `bg_tenebrae`, `knob_tenebrae`; мипы и `highResamplingQuality`; плиты клипуются альфой корпуса.
- [ ] Faceplate: 6 крутилок + статичный Layer 3, `REGISTER` (родная гайка + `sw_lever`), `FUZZ MODE` (3 угла, `0 ms`), 2 футсвича (вариант A), 2 LED с аддитивным гало.
- [ ] Top System Bar: FEDOROV/TENEBRAE, Undo/Redo, A>B, `< Preset* >`, Save, ADVANCED, MIX+Mix Lock, OUT, двойной IN/OUT метр, меню `...` (масштабы, Tooltips, Reactive Artwork, MIDI).
- [ ] Advanced drawer `top_y=304`/`height=416`: 5 вкладок, spotlight верхнего ряда, сохранение состояния.
- [ ] 4-стадийный full-plate кроссфейд (`v1/boil/eclipse/skull_peak`, `380 ms`), silhouette-edge glow `max_alpha=0.14` (`35/180 ms`), аудио-реактивный череп, флаг `Reactive Artwork`, `0%` GUI CPU в тишине.
- [ ] 14 пресетов из `docs/iterations/iter_4a/presets_4b.json`, A/B, Undo/Redo, Mix Lock, MIDI CC Learn.
- [ ] Живой тест в Ableton Live: оба полюса, все 4 стадии, 14 пресетов, `0%` GUI CPU в покое.
- [ ] Windows x64 VST3/Standalone: `0` MinGW DLL, 3 экспорта, strip, системный деплой.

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
