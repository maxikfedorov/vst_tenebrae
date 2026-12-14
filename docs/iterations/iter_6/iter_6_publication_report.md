# Итоговый отчёт по публикации TENEBRAE v1.0.0

**Проект:** TENEBRAE by FEDOROV  
**Дата публикации:** 2026-12-15  
**Релиз:** `v1.0.0` (первый стабильный релиз)  
**GitHub Release:** https://github.com/maxikfedorov/vst_tenebrae/releases/tag/v1.0.0  
**Ветка:** `main`  
**Тег:** `v1.0.0` (аннотированный; tag object `44660ab67ab6c4f7530d290e24b7436db0fd9656` → commit `8301b1c552faf5703f1b05124f1f468fef00775e`)  
**Коммит кода/сборки:** `ccce97080b50a5c5764b0ff3fa87159e219cbd27` (`release(v1.0.0): finalize Tenebrae v1.0.0 with sequenced spotlight, Pole B unity trim, showcase media, README, GPLv3 and Windows installer`)  
**Коммит документации публикации:** `391e974` (`docs(release): mark v1.0.0 published`), далее — данный отчёт и коллажи.

---

## 1. Executive Summary

| Пункт публикации | Статус | Факт |
| :--- | :--- | :--- |
| GitHub Release `v1.0.0` | `PASS` | Создан: https://github.com/maxikfedorov/vst_tenebrae/releases/tag/v1.0.0 |
| `git push origin main` | `PASS` | `main` синхронизирован с `origin` (`391e974` на момент публикации) |
| Тег `v1.0.0` | `PASS` | `git tag -a v1.0.0 -m "TENEBRAE v1.0.0"` + `git push origin v1.0.0`; удалённый тег `44660ab6…f9656` |
| Ассеты GitHub Release | `PASS` | `Setup.exe` (`9 026 819 B`), `Portable.zip` (`16 572 253 B`), `SHA256SUMS.txt` (`211 B`), `vid_pedal.mp4` (`4 343 841 B`), `vid_knight.mp4` (`7 307 424 B`) |
| Текст релиза | `PASS` | `docs/iterations/iter_6/release_v1_0_0_notes.md` (баннер, фичи, таблица SHA256, примечание по видео) |
| Финальный валидатор | `PASS` | `validate_iter_6.py`: **`44/44`**, ассеты **`4.8914 MiB`** (`<= 5.0 MiB`) |
| Исторические валидаторы | `PASS` | 4A `14/14`, 4B `36/36`, 5B `27/27`, 5C `29/29` |
| Windows x64 сборка | `PASS` | VST3 `12 053 482 B` MD5 `105fabe644e9c763f0149ab927ef237d`; Standalone `13 630 552 B` MD5 `63bf53b569b29ec99a5bb7e9014a8e4e` |
| Системный деплой | `PASS` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`; source/dest MD5 совпал; per-user дубль отсутствует |
| Коллаж состояний педали 2×2 | `PASS` | `docs/iterations/iter_6/plots/ui_pedal_states_2x2.png` (`2948×2342`  `6 806 336` B) |
| Коллаж Advanced 2×2 | `PASS` | `docs/iterations/iter_6/plots/ui_advanced_tabs_2x2.png` (`2948×2342`  `3 227 372` B) |
| SDD синхронизация | `PASS` | `TODO.md` — открытых релизных задач нет; `SPEC.md` `171` строка / `7` разделов; `CHANGELOG.md` содержит `## [1.0.0]` |

**Итог:** `TENEBRAE v1.0.0` опубликован на GitHub Releases с Windows x64 установщиком, портативным архивом и контрольными суммами; исходный код и документация отправлены в `main`, тег `v1.0.0` создан и отправлен. Рабочее дерево перед формированием отчёта чистое.

---

## 2. Опубликованные артефакты и хэши

| Артефакт | Размер | Хэш | Где |
| :--- | ---: | :--- | :--- |
| `Tenebrae_v1.0.0_Windows_x64_Setup.exe` | `9 026 819 B` | SHA256 `0e31b9d1892acb373e14c3629f6c2889aafa16fe33858671c2c2f028df62caa7` | GitHub Release asset |
| `Tenebrae_v1.0.0_Windows_x64_Portable.zip` | `16 572 253 B` | SHA256 `9b03b301be8fae65f7f69419edaf9ac2bfffc43fd9a9cf21cc9e4406c8c92c11` | GitHub Release asset |
| `SHA256SUMS.txt` | `211 B` | — (`sha256sum -c` PASS) | GitHub Release asset |
| `Tenebrae.vst3` (bundle payload) | `12 053 482 B` | MD5 `105fabe644e9c763f0149ab927ef237d` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3\Contents\x86_64-win\Tenebrae.vst3` |
| `Tenebrae.exe` | `13 630 552 B` | MD5 `63bf53b569b29ec99a5bb7e9014a8e4e` | `build_win/.../Standalone/Tenebrae.exe`; `.rsrc` с 7-слойным `.ico` |

Проверки Windows-бинарников: `0` зависимостей от MinGW DLL (`libgcc` / `libstdc++` / `libwinpthread`), ровно `3` экспорта (`ExitDll`, `GetPluginFactory`, `InitDll`), `0` debug-секций (stripped), PE32+ x86-64. NSIS лог `.temp/release_nsis.log` — `0` warnings. `.ico` — 7 BGRA DIB-слоёв (`16/24/32/48/64/128/256`, без PNG-внутри-ICO); BMP — 24-bit `BI_RGB` (`164×314` и `150×57`).

> Видео `vid_pedal.mp4` (`10.027 s`, `1280×720`, `4 343 841 B`) и `vid_knight.mp4` (`10.027 s`, `1280×720`, `7 307 424 B`) приложены к GitHub Release `v1.0.0`; в Git они по-прежнему не добавлялись (`user/media/` read-only и в `.gitignore`). Для inline-воспроизведения в README и описании релиза добавлены лёгкие autoplay-превью (оформлены как атмосферные главы «The Rite in Motion»: «The Altar» и «The Vigil») `docs/images/vid_pedal_preview.webp` (`742 528 B`, 120 кадров) и `docs/images/vid_knight_preview.webp` (`2 149 992 B`, 120 кадров) со ссылкой на полный MP4.

---

## 3. Финальные метрики продукта

| Группа | Метрика | Значение |
| :--- | :--- | ---: |
| DSP SSE2 | Null Test / Silence / HIIR ripple | `0.0` / `-1000 dBFS` / `0.056242 dB` |
| DSP SSE2 | Dead-Control / Multi-SR × Block | `48/48` / `25/25` |
| DSP SSE2 | CPU RTF @ 96 kHz Mono / Dual | `0.028731` / `0.056547` |
| DSP SSE2 | Hibernation speedup | `107.90×` |
| Pole B trim | Stack order RMS spread | `0.0174 dB` |
| Pole B trim | ON→OFF RMS gain (`B1 / B2 / B3`) | `+3.6245 / +1.5306 / +3.5269 dB` |
| Presets | 14 factory: `non_finite` / max peak | `0` / `-0.100124 dBFS` |
| NAM smoke | 4 amps × `B1/B3`: non-finite / OOD | `0` / `0` (8/8 OK) |
| UI | Advanced self-test / MIDI CC / User presets | `36/36` / PASS / PASS |
| UI | Sequenced drawer/Spotlight | open `170 ms slide → 300 ms smoothstep fade`; close `240 ms fade → 170 ms slide` |
| UI | Trim toggle (`out_trim`) | `22×28` идентична `mix_lock`; ON `#F0C76E` / OFF `#7A6E5C`; состояние вне APVTS, 48 ID |
| Ассеты | `assets/` итог | `36` файлов, `5 128 988 B` = `4.8914 MiB` |

---

## 4. Коллажи 2×2

Все панели получены реальными offscreen-рендерами `tenebrae_ui_snapshot` при `150%` (`1440×1080`, HiDPI native, PNG lossless) без vision-анализа; численная проверка — `docs/iterations/iter_6/plots/collages_v1_publication.json`.

Отдельные рендеры всех 8 панелей (`1440×1080`, `150%`, PNG lossless) сохранены в `docs/iterations/iter_6/plots/renders/`:

- педаль: `pedal_v1_clank_loathe.png`, `pedal_boil_bubbling_breakdown.png`, `pedal_boil_peak_boil_v2.png`, `pedal_eclipse_peak_skull.png`;
- Advanced: `advanced_tab1_di_sculpt.png`, `advanced_tab3_boil_fold.png`, `advanced_tab4_register_brain.png`, `advanced_tab5_amp_midi.png`.

### 4.1 Состояния лицевой панели педали — `ui_pedal_states_2x2.png`

![TENEBRAE v1.0.0 pedal states 2x2](plots/ui_pedal_states_2x2.png)

| Метрика | Значение |
| :--- | ---: |
| Файл | `docs/iterations/iter_6/plots/ui_pedal_states_2x2.png` |
| Размер | `2948×2342` |
| Вес | `6 806 336 B` |
| `std` / уникальных цветов | `35.462` / `321 723` |

Панели:
1. **CLANK only — `Loathe Clank`** (`v1`, янтарный корпус, BOIL OFF);
2. **BOIL only — `Bubbling Breakdown`** (`boil`, плита `pedal_boil.jpg`, FUZZ MODE = BOIL);
3. **BOIL only peak** (`boil`, `reactive = 1` → `pedal_boil_v2.jpg` + `pedal_boil_v2_bloom.png`);
4. **CLANK + BOIL peak** (`eclipse`, `reactive = 1` → `pedal_eclipse.jpg` + `pedal_skull.jpg` + `pedal_emissive_skull.png`).

### 4.2 Advanced drawer — `ui_advanced_tabs_2x2.png`

![TENEBRAE v1.0.0 Advanced tabs 2x2](plots/ui_advanced_tabs_2x2.png)

| Метрика | Значение |
| :--- | ---: |
| Файл | `docs/iterations/iter_6/plots/ui_advanced_tabs_2x2.png` |
| Размер | `2948×2342` |
| Вес | `3 227 372 B` |
| `std` / уникальных цветов | `26.948` / `129 463` |

Панели:
1. **I. DI SCULPT & GATE** — `Loathe Clank`, карточки Stage-0/RLC/Codex;
2. **III. BOIL & FUZZ** — `Metallic Wavefold`, режим `FOLD` (Codex FOLD + карточки);
3. **IV. REGISTER BRAIN** — `Shoegaze Chords`, `--brain-mock` (живой монитор весов и `f0`);
4. **V. AMP & MIDI** — `Bubbling Synth-Fuzz`, `--midi-mock` (карта MIDI CC, Amp Profile/Stack Order).

---

## 5. Синхронизация SDD, примечания и итог

- `TODO.md` — открытых релизных задач нет; оставлены только опциональные акустические уточнения (не блокируют релиз).
- `docs/SPEC.md` — `171` строка (`<= 235`), ровно `7` разделов, As-Is `v1.0.0`, включая trim toggle, `icon_trim.png`, обновлённые хэши и `44/44`.
- `CHANGELOG.md` — секция `## [1.0.0] - 2026-12-14` содержит полное резюме продукта и записи Итерации 6 (включая `Pole B Unity Trim` toggle).
- `docs/iterations/iter_6/iter_6_report.md` — основной 5-секционный отчёт Итерации 6; `iter_6_pole_b_trim_history.md` — отдельная история trim → кнопка; данный файл — итог публикации.
- `docs/iterations/iter_6/plots/validation_iter_6.json` — `44/44 PASS`; `prepare_release_media.json` — все гейты `true`; `collages_v1_publication.json` — метрики обоих коллажей.
- **Примечание по trim в Ableton:** кнопка `out_trim` влияет только на Полюс B (`BOIL/SUB/FOLD`); на пресетах с выключенным `BOIL` (`Init`, `Loathe Clank`) изменения громкости нет по построению. Проверять на `Bubbling Synth-Fuzz` / `Sub-Weight Wall` / `Metallic Wavefold` или с включённым футсвичем `BOIL`.
- **Статус:** релиз `v1.0.0` опубликован и доступен пользователям; дальнейшие изменения — только через новые коммиты/патч-релизы.
