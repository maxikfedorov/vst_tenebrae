# TODO — Открытые задачи TENEBRAE

> Здесь находятся только незавершённые задачи. Выполненные пункты удаляются и фиксируются в `CHANGELOG.md` и `docs/SPEC.md`.

## Итерация 6 — финальный QA, медиа-витрина, NSIS и релиз `v1.0.0`

- [ ] **Финальный QA:** повторно пройти `44.1..192 kHz × 16..4096`, CPU/Hibernation, Dead-Control `48/48`, `0` MinGW DLL и `3` экспорта; прогнать все валидаторы 1B–5C и живой смоук `v0.5.5` в Ableton Live (2-парный корпус, feathered Spotlight, подсветка слов `FUZZ MODE`, `User` пресеты, MIDI CC Learn).
- [ ] **Витрина и документация:** написать `README.md` (философия, фичи, управление, сборка, установка), добавить `LICENSE` (GNU GPLv3), собрать финальные UI-скриншоты/коллажи из реальных рендеров `tenebrae_ui_snapshot` в `docs/images/`.
- [ ] **Медиа-пайплайн:** обработать `user/media/` (hero/GitHub preview/pedal showcase/studio rig/brand crest/app icon/NSIS wizard/header/vertical poster), видео `user/media/video/vid_knight.mp4` и `vid_pedal.mp4` → постеры/web-превью; всё строго read-only из `user/`, выходы в `assets/`/`docs/images/`/`installer/` латиницей `snake_case`.
- [ ] **Инсталлятор и поставка:** собрать NSIS `Setup.exe`, `Portable.zip`, `SHA256SUMS.txt`, обновить `installer/`; проверить установку/удаление и отсутствие per-user дублей VST3.
- [ ] **Релиз `v1.0.0`:** поднять версию, пересобрать Linux/Windows, выполнить `deploy_vst3.sh --system` со сверкой MD5, поставить тег `v1.0.0`, написать `docs/iterations/iter_6/iter_6_report.md` по 5 секциям и синхронизировать `SPEC.md <= 235` строк / `TODO.md` / `CHANGELOG.md`.
- [ ] **Открытые вопросы для приёмки:** подтвердить у Архитектора A2 `DEHUM_MIX 50%` / `CLANK 30%`; у Заказчика — `input_level_dbu` у рабочей тройки `.nam`, клиппинг DI (`-3…-6 dBFS` запас), эталонный 4x12 IR (Mesa Oversized V30), ультраниз `D1–F#1` и аккорды `E2–E4` в DI, а также живой тест `v0.5.5` в Ableton Live.
