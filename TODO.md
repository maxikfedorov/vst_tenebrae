# TODO — Открытые задачи TENEBRAE

> Здесь находятся только незавершённые задачи. Выполненные пункты удаляются и фиксируются в `CHANGELOG.md` и `docs/SPEC.md`.

## Финальная приёмка и публикация `v1.0.0` (Заказчик)

- [ ] **Приёмка в Ableton Live и проверка установщика:** прослушать `v1.0.0` в Ableton Live (2-парный корпус `v1/boil/boil_v2/eclipse/skull`, последовательный `Spotlight`, `36/36` Advanced, `User` пресеты, MIDI CC Learn), проверить `Setup.exe` (установка/удаление, отсутствие per-user дубля VST3) и `Portable.zip`.
- [ ] **Публикация релиза:** выполнить `git push origin main`, поставить тег `git tag -a v1.0.0 -m "TENEBRAE v1.0.0" && git push origin v1.0.0`, создать GitHub Release `v1.0.0` с `docs/iterations/iter_6/release_v1_0_0_notes.md` и приложить `dist/Tenebrae_v1.0.0_Windows_x64_Setup.exe`, `dist/Tenebrae_v1.0.0_Windows_x64_Portable.zip`, `dist/SHA256SUMS.txt`.
- [ ] **Открытые вопросы акустической приёмки (опционально):** подтвердить у Архитектора A2 `DEHUM_MIX 50%` / `CLANK 30%`; у Заказчика — `input_level_dbu` у рабочей тройки `.nam`, клиппинг DI (`-3…-6 dBFS` запас), эталонный 4x12 IR (Mesa Oversized V30), ультраниз `D1–F#1` и аккорды `E2–E4` в DI.
