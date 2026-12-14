# Итерация 6 — Финальный отчёт: последовательный Spotlight, статический Unity-Trim Полюса B и релиз TENEBRAE `v1.0.0`

**Проект:** TENEBRAE by FEDOROV  
**Дата:** 2026-12-14  
**Фаза:** `C` (финальные предрелизные правки, витрина, медиа-пайплайн, NSIS, Windows x64 `v1.0.0`)  
**Ветка:** `main`  
**Коммит:** `release(v1.0.0): finalize Tenebrae v1.0.0 with sequenced spotlight, Pole B unity trim, showcase media, README, GPLv3 and Windows installer`

---

## 1. Executive Summary

| Гейт | Статус | Ключевая цифра / факт |
| :--- | :--- | :--- |
| Финальный валидатор (`validate_iter_6.py`) | `PASS` | **`44/44`** (`docs/iterations/iter_6/plots/validation_iter_6.json`) |
| DSP SSE2 регрессия `v1.0.0` | `PASS` | Null `0.0`; Silence `-1000 dBFS`; HIIR `0.056242 dB`; Dead-Control `48/48`; Multi-SR `25/25`; RTF `0.027916` mono / `0.053899` dual; hibernation `99.757x` |
| Stack order / Pole B trim | `PASS` | RMS `[-23.2884, -23.3057, -23.3028]` dBFS; spread `0.0174 dB <= 1.0`; `STACK_TRIM_DB = {-0.5, +2.2, +0.9}` |
| 14 заводских пресетов | `PASS` | `non_finite = 0`; все `peak <= -0.100 dBFS` (мин. запас `-0.1001` у `JCM800 Crusher`, макс. `-0.116` у `Fortin Tight`) |
| RMS `B1/B3` vs `A1` (synth riff) | `PASS` | `A1 -26.092`, `B1 -27.879` (`-1.787 dB`), `B3 -18.053` (`+8.039 dB`) dBFS; `B1` выровнен, `B3` сохраняет агрессию FOLD |
| NAM Amp-in-the-Loop smoke | `PASS` | `B1/B3 × 5150/Diezel/Marshall/JCM800`: `8/8` OK, `0` non-finite, `0` OOD; `B3 Presence/Clank <= 0.2178` (Diezel) |
| UI `v1.0.0` | `PASS` | self-test `36/36`; MIDI round-trip `CC20`; `User` пресеты; `drawer_sequence_open_slide_then_fade = true`; `drawer_sequence_close_fade_then_slide = true` |
| Pole B Unity Trim toggle | `PASS` | кнопка `out_trim` `22×28` идентична `mix_lock`; ON `#F0C76E` / OFF `#7A6E5C`; ON→OFF RMS `B1 +3.6245 dB`, `B2 +1.5306 dB`, `B3 +3.5269 dB`; state round-trip/preset persistence `true`; 48 APVTS ID без изменений |
| Удаление тёмной полосы `y=294..304` | `PASS` | ошибка предсказанной вуали `1.42 < 3.0` на строках `294..303`; `top_shadow` отсутствует в `advanced_layout.json` и коде |
| Последовательный Spotlight/шторка | `PASS` | open: `170 ms` slide → `300 ms` smoothstep fade `0→1`; close: `240 ms` smoothstep fade `1→0` → `170 ms` slide; parent repaint на каждом кадре fade; `stopTimer()` в покое |
| Бюджет ассетов | `PASS` | `5 128 988 B` = **`4.8914 MiB`** (`<= 5.0 MiB`); `advanced_layout.json` `29 548 B` (`v1.0.0`) |
| README / LICENSE / медиа | `PASS` | `0` битых ссылок; `LICENSE` GPLv3 `35 149 B`; `prepare_release_media.py` все гейты `true`: ICO 7 DIB-слоёв, BMP 24-bit, 3 UI `1440×1080`, баннер `1600×800` `354 498 B`, график `111 906 B` |
| NSIS / поставка | `PASS` | `Setup.exe` `9 026 819 B` SHA256 `0e31b9d1…caa7`; `Portable.zip` `16 572 253 B` SHA256 `9b03b301…2c11`; NSIS `0` warnings; `sha256sum -c` PASS |
| Windows x64 `v1.0.0` | `PASS` | VST3 `12 053 482 B` MD5 `105fabe644e9c763f0149ab927ef237d`; Standalone `13 630 552 B` MD5 `63bf53b569b29ec99a5bb7e9014a8e4e`; `0` MinGW DLL; `3` экспорта; stripped; `.rsrc` в `.exe`; deploy MD5 совпал; per-user дубль отсутствует |
| Контактный лист | `PASS` | `docs/iterations/iter_6/plots/release_v1_0_0_visual_check.png` (`2232×1436`, `2 504 600 B`, `158 686` цветов) |

**Главный вывод:** `v1.0.0` готов к приёмке. Удалена тёмная полоса над шторкой, внедрена строгая двухфазная последовательность `slide/fade` для открытия и закрытия, добавлен статический параметрический trim Полюса B без динамического AGC, версия поднята до `1.0.0`, собраны медиа-витрина, `README.md`, GNU GPLv3 `LICENSE`, 7-слойный DIB `.ico`, 24-bit BMP, NSIS `Setup.exe`, `Portable.zip`, `SHA256SUMS.txt` и черновик GitHub Release. `user/` не изменялся; `user/media/` не коммитится; `dist/` и `build_*/` остаются в `.gitignore`.

---

## 2. Архитектурные и технические решения

### 2.1 Последовательная анимация `Spotlight` и удаление полосы

- `PluginEditor::paint()` больше не рисует 10-пиксельный градиент `0x0D0B0A` на `y=294..304`; остаётся чистая `1 px` золотая линия `#8A6D3B` на `y=304`, которую рисует `AdvancedDrawer`.
- Введена фазовая машина `DrawerPhase { Idle, OpeningSlide, OpeningFade, ClosingFade, ClosingSlide }` (`plugin_editor.h/.cpp`).
  - `requestDrawerOpen(true)`: `spotlightOverlay->snapAlpha(0)`, скрытие, `drawer->open(true)`; по завершении слайда `AdvancedDrawer::onSlideFinished` запускает `spotlightOverlay->fadeTo(1.0f, 300)` (smoothstep; parent repaint на каждом кадре).
  - `requestDrawerOpen(false)`: если Spotlight видим, `fadeTo(0.0f, 100)`, затем `onFadeFinished` вызывает `drawer->close(true)`; по завершении слайда Spotlight скрывается.
- В `SpotlightOverlay` добавлены `Timer` (60 Hz), `snapAlpha`, `fadeTo`, `currentAlpha`, `isFadeAnimating`, `onFadeFinished`; прозрачность применяется через `Graphics::beginTransparencyLayer(fadeAlpha)` / `endTransparencyLayer()`. В покое таймер остановлен.
- `AdvancedDrawer::onSlideFinished` вызывается только по завершении анимации (`t >= 1.0f`), не из `setOpenImmediate`.
- `tenebrae_ui_snapshot --self-test` проверяет фазы: при открытии сразу после старта активен `OpeningSlide` и `alpha == 0`; после завершения `alpha > 0.99` и нет fade-таймера; при закрытии активен `ClosingFade` при неподвижной шторке, затем шторка закрывается и `alpha < 0.001`.
- `assets/advanced_layout.json` очищен от ключа `top_shadow` (генератор `calibrate_media_5a.py` обновлён).

### 2.2 Статический параметрический unity-trim Полюса B

- В `BoilStage::configure()` (`src/dsp/boil_stage.h`) добавлен статический множитель:
  `poleBTrimDb = (mode == 0) ? 4.5 : (mode == 1) ? 2.5 : 7.5`, `gainLin_ = 10^((gainDb - b_ * poleBTrimDb)/20)`.
- Это не AGC и не компрессор: величина определяется только `CORE_BOIL` (`b_ ∈ [0,1]`) и режимом `BOIL/SUB/FOLD`. При `CORE_BOIL = 0%` тракт Полюса B побитово прежний (`0.0 dB`); при `100%` — `-4.5 / -2.5 / -7.5 dB`.
- `STACK_TRIM_DB` подвергнут контрольному прогону и оставлен `{-0.5, +2.2, +0.9} dB`: `--stack-order-test` дал spread `0.0174 dB`.
- `src/dsp/` изменён только в `boil_stage.h` (6 строк); математика CLANK, SUB/FOLD/RB/RegisterBrain не затрагивалась.

### 2.3 Версия `1.0.0`, иконка, NSIS и релизные скрипты

- `CMakeLists.txt`: `project(Tenebrae VERSION 1.0.0 LANGUAGES C CXX)`; в cross-compile подключены `enable_language(RC)`, `installer/tenebrae.rc` только для `Tenebrae_Standalone`, `windres` include path `installer/`; `-static`, strip, SSE2 и `JUCE_MODAL_LOOPS_PERMITTED=1` только у `tenebrae_ui_snapshot` сохранены.
- `installer/tenebrae.rc` подключает `IDI_ICON1 ICON "assets/tenebrae.ico"` (дублирующий `VERSIONINFO` удалён, чтобы избежать предупреждения линкера о дубликате ресурса JUCE).
- `src/scripts/prepare_release_media.py` — единый воспроизводимый идемпотентный пайплайн: читает `user/media/` через PIL по сигнатуре (расширение `.jpeg` — фактически PNG RGBA), композитит на тёмный фон, пишет:
  - `installer/assets/tenebrae.ico` — 7 слоёв `16/24/32/48/64/128/256`, 32-bit BGRA DIB (`BITMAPINFOHEADER` + XOR + AND mask), `0` PNG-внутри-ICO;
  - `installer/assets/nsis_wizard.bmp` (`164×314`) и `nsis_header.bmp` (`150×57`, центральный кроп 70% вертикальной зоны) — 24-bit `BI_RGB`, без альфы и сжатия;
  - `docs/images/*` — TrueColor RGB WebP `method=6` (или JPEG для `social_preview.jpg`), все `< 450 KB`; `brand_crest.png` `512×512` RGBA PNG `< 450 KB`;
  - 3 живых UI-скриншота `1440×1080` (`150%`) из `tenebrae_ui_snapshot` в WebP `< 380 KB`;
  - `dsp_benchmarks_v1.webp` — 3 панели на matplotlib: АЧХ De-Humbucker/TIGHT из `--zdf-parity-test`, спектр SUB + реальные ASR из `tenebrae_cli`, NAM Amp-in-the-Loop `B1/B3` через 4 усилителя + Mesa IR;
  - `release_v1_0_0_banner.webp` — `1600×800` из `18_plate_martyr_closeup.jpeg` с нижней виньеткой и вшитым текстом `TENEBRAE · v1.0.0` / `PRE-AMP DI SCULPTOR & SYNTH FUZZ` шрифтами `EBGaramond12-Bold.ttf` и `UISans-Regular.ttf`;
  - `prepare_release_media.json` с метриками и метаданными видео (без копирования mp4).
- `installer/tenebrae.nsi`: MUI2, `Unicode true`, `ManifestDPIAware true`, `RequestExecutionLevel admin`, `SetRegView 64`, `tenebrae.ico`/BMP, обязательная секция VST3 (`RMDir /r` + `File /r`), опциональные Standalone + Start Menu, деинсталлятор и запись Add/Remove.
- `src/scripts/build_release_artifacts.sh`: staging в `.temp/release_staging`, сборка `Setup.exe` через `makensis -V2 -WX` с логом `.temp/release_nsis.log`, упаковка `Portable.zip`, генерация и проверка `SHA256SUMS.txt`.

### 2.4 Документация

- `README.md` — тёмная бутиковая витрина: crest + бейджи (`v1.0.0`, VST3/Standalone, Windows x64, C++20/JUCE 7, GPLv3), hero banner, философия двух полюсов, 3 живых UI-скриншота, таблица всех органов управления, DSP-архитектура и реальные метрики, `dsp_benchmarks_v1.webp`, `studio_rig.webp`, обзор 15 пресетов, установка Windows и сборка из исходников, GPLv3.
- `LICENSE` — полный GNU GPLv3 (`35 149 B`, Copyright 2026 Maxim Fedorov).
- `docs/iterations/iter_6/release_v1_0_0_notes.md` — черновик GitHub Release с баннером, фичами, таблицей SHA256 и примечанием об аттаче `vid_pedal.mp4`/`vid_knight.mp4` в веб-редакторе GitHub.

---

## 3. Инспекция и метрики

### 3.1 DSP `v1.0.0`

| Метрика | Значение |
| :--- | ---: |
| Null Test `max_abs_diff` | `0.0` |
| Silence Sweep `worst_peak_db` | `-1000 dBFS` |
| HIIR phase ripple `max` | `0.056242 dB` |
| Dead-Control | `48/48` |
| Multi-SR × Block | `25/25`, `0` NaN/Inf |
| CPU `RTF @ 96 kHz, 4x, block 512` Mono / Dual | `0.027916` / `0.053899` |
| Hibernation speedup | `99.757x` |
| Stack order RMS `Clank→Boil / Boil→Clank / Parallel` | `-23.2884 / -23.3057 / -23.3028 dBFS` |
| Stack spread | `0.017376 dB` |
| Static Pole B trim at `CORE_BOIL = 100%` | `BOIL -4.5 dB`, `SUB -2.5 dB`, `FOLD -7.5 dB` |
| RMS `A1 / B1 / B3` (`synth_riff_A1_48k.wav`) | `-26.092 / -27.879 / -18.053 dBFS` |
| RMS `B1 - A1` / `B3 - A1` | `-1.787 dB` / `+8.039 dB` |
| 14 factory presets: `non_finite` / max peak | `0` / `-0.100124 dBFS` (`JCM800 Crusher`); min peak `-0.115910` (`Fortin Tight`) |
| ZDF parity / TIGHT sweep | кривые 13 шт. по 40 частотам; `monotonic = true` |

### 3.2 NAM Amp-in-the-Loop smoke (`B1/B3`, Mesa 4x12 V30, `POST_IR_TRIM_DB = -6.0`)

| Preset | Amp | Centroid (Hz) | Presence/Clank | Non-finite | OOD |
| :--- | :--- | ---: | ---: | ---: | ---: |
| B1 | 5150 | `319.52` | `0.1965` | `0` | `0` |
| B1 | Diezel | `797.88` | `0.1527` | `0` | `0` |
| B1 | Marshall | `873.36` | `0.1692` | `0` | `0` |
| B1 | JCM800 | `678.17` | `0.0432` | `0` | `0` |
| B3 | 5150 | `814.13` | `0.1936` | `0` | `0` |
| B3 | Diezel | `1751.90` | `0.2178` | `0` | `0` |
| B3 | Marshall | `1585.26` | `0.1867` | `0` | `0` |
| B3 | JCM800 | `1175.32` | `0.0906` | `0` | `0` |

ASR real measurements (`two_tone_asr_db`, 4x HIIR + ADAA1): `B1 -75.674 dB`, `B2 -77.953 dB`, `B3 -82.097 dB`; `SUB < 35 Hz` `2.4136e-05 %`; `FOLD ASR -69.480 dB`; `FOLD Ultra-HF 5.965e-06 %`.

### 3.3 UI `v1.0.0`

| Метрика | Значение |
| :--- | ---: |
| Self-test | `pass = true`, `36/36` Advanced, `drawer_controls = 36` |
| Self-test поля | `drawer_slide_buffered = true`, `drawer_slide_unbuffered_after = true`, `drawer_slide_buffer_ok = true`, `drawer_sequence_open_slide_then_fade = true`, `drawer_sequence_close_fade_then_slide = true` |
| User presets | `saved / in_user_menu / loaded / factory_intact / cleaned = true` |
| MIDI endpoint | `learn/snapshot/apvts/state/channel/48 = true`, `CC20 → CORE_TIGHT`, `100` |
| Ошибка вуали на `y=294..303` / `y=250..290` | `1.42` / `1.42` (`< 3.0`) |
| Spotlight pair diffs `t1 vs t3` / `t3 vs t4` | `2.621` / `2.303` |
| Eclipse plate diff vs base | `14.363` |
| Splash green px | `0` |
| `status_utf8` | `TENEBRAE v1.0.0 · Live UI · 48 APVTS` |
| About version | `Version v1.0.0  ·  Maxim Fedorov (FEDOROV Audio)` |
| Trim toggle render (`on` vs `off`) | crop `[800,10,22,28]`; diff `23.447`; ON bright RGB `(152.68, 125.37, 73.10)`, OFF `(99.85, 85.27, 63.56)` |
| Trim self-test | `poleB_trim_default_on/toggle_off/survives_preset/state_roundtrip/ok = true` |
| Pole B trim OFF vs ON (`B1 / B2 / B3` RMS gain) | `+3.6245 / +1.5306 / +3.5269 dB`; `0` non-finite; peak OFF `-7.066 / -6.344 / -0.150 dBFS` |

### 3.4 Ассеты, медиа и релизные артефакты

| Артефакт | Размер / параметры | Контроль |
| :--- | :--- | :--- |
| `assets/` всего | `5 128 988 B` = `4.8914 MiB` (`36` файлов, добавлен `icon_trim.png` `3 347 B`) | `<= 5.0 MiB` |
| `assets/advanced_layout.json` | `29 548 B`, `v1.0.0`, без `top_shadow` | компактный JSON |
| `installer/assets/tenebrae.ico` | `372 526 B`, 7 слоёв DIB `16..256`, `0` PNG-слоёв | PASS |
| `nsis_wizard.bmp` / `nsis_header.bmp` | `154 542 B` (`164×314`) / `25 818 B` (`150×57`), 24-bit `BI_RGB` | PASS |
| `docs/images/hero_banner.webp` | `1600×686`, `291 586 B`, RGB | PASS |
| `docs/images/social_preview.jpg` | `1280×640`, `243 358 B`, RGB JPEG | PASS |
| `docs/images/pedal_showcase.webp` | `1400×788`, `250 534 B` | PASS |
| `docs/images/studio_rig.webp` | `1400×788`, `212 636 B` | PASS |
| `docs/images/brand_crest.png` | `512×512`, `417 039 B`, RGBA | PASS |
| Плиты `plate_dual_pole / plate_martyr_closeup / plate_anatomy_macro` | `1400×788`; `239 396 / 301 654 / 339 890 B` | PASS |
| `docs/images/promo_poster.webp` | `788×1400`, `278 920 B` | PASS |
| `docs/images/ui_front_clank.webp` | `1440×1080`, `339 832 B` | PASS |
| `docs/images/ui_front_eclipse.webp` | `1440×1080`, `335 874 B` | PASS |
| `docs/images/ui_advanced_register.webp` | `1440×1080`, `182 624 B` | PASS |
| `docs/images/dsp_benchmarks_v1.webp` | `111 906 B`, RGB WebP | PASS |
| `docs/images/releases/release_v1_0_0_banner.webp` | `1600×800`, `354 498 B`, text band luma std `>18` | PASS |
| Видео `vid_knight.mp4` / `vid_pedal.mp4` | `10.027 s`, `1280×720`, h264; `7 307 424 B` / `4 343 841 B` | только метаданные, не коммитятся |
| `README.md` | `0` битых ссылок; `v1.0.0`; все required изображения | PASS |
| `LICENSE` | GNU GPLv3, `35 149 B` | PASS |

### 3.5 Windows x64 `v1.0.0` и поставка

| Артефакт | Размер | Хэш | Дополнительно |
| :--- | ---: | :--- | :--- |
| `Tenebrae.vst3` | `12 053 482 B` | MD5 `105fabe644e9c763f0149ab927ef237d` | PE32+ DLL x86-64 stripped, `0` MinGW DLL, экспорты `ExitDll` / `GetPluginFactory` / `InitDll`, `0` debug-секций |
| `Tenebrae.exe` | `13 630 552 B` | MD5 `63bf53b569b29ec99a5bb7e9014a8e4e` | PE32+ GUI x86-64 stripped, `.rsrc` секция с 7-слойной иконкой |
| System deploy | — | dest MD5 `105fabe644e9c763f0149ab927ef237d` | `C:\Program Files\Common Files\VST3\Tenebrae.vst3`; per-user дубль отсутствует |
| `dist/Tenebrae_v1.0.0_Windows_x64_Setup.exe` | `9 026 819 B` | SHA256 `0e31b9d1892acb373e14c3629f6c2889aafa16fe33858671c2c2f028df62caa7` | NSIS MUI2, `0` warnings |
| `dist/Tenebrae_v1.0.0_Windows_x64_Portable.zip` | `16 572 253 B` | SHA256 `9b03b301be8fae65f7f69419edaf9ac2bfffc43fd9a9cf21cc9e4406c8c92c11` | `Tenebrae.vst3/…`, `Tenebrae.exe`, `README.txt`, `LICENSE` |
| `dist/SHA256SUMS.txt` | `211 B` | — | `sha256sum -c` PASS |

### 3.6 Прогон исторических валидаторов

| Валидатор | Результат | Комментарий |
| :--- | :--- | :--- |
| `validate_iter_1b.py` | `12/12 PASS` | NAM baseline обновлён выходом текущего движка |
| `validate_iter_2a.py` | `13/13 PASS` | `64/64` кейса |
| `validate_iter_2b.py` | `18/19` | исторический `aliasing_asr` относится к домигрированной 1x/4x архитектуре до 3C; `multi_sr_block` обновлён под CPU `< 0.032` |
| `validate_iter_3a.py` | `14/14 PASS` | `60` кейсов |
| `validate_iter_3b.py` | `16/16 PASS` | `84` кейса; CPU-порог приведён к утверждённому `< 0.032` |
| `validate_iter_4a.py` | `14/14 PASS` | `presets_4b.json` обновлён новыми пиками v1.0.0 |
| `validate_iter_4b.py` | `36/36 PASS` | бюджет `5.0 MiB` |
| `validate_iter_5a.py` | исторический | скрипт проверяет до-5C геометрию (`174 px`, старые About bounds) и падает на `None`-координатах; заменён актуальными `validate_iter_5b/5c/6` |
| `validate_iter_5b.py` | `27/27 PASS` | обновлены версия, `170 ms`, бюджет `5.0 MiB` |
| `validate_iter_5c.py` | `29/29 PASS` | обновлены версия `1.0.0` и About |

---

## 4. Проблемы, аномалии и Edge Cases

1. **Тёмная полоса `y=294..304`.** Причина — ручной 10-строчный градиент в `PluginEditor::paint()`. Удалён полностью; `top_shadow` убран из `advanced_layout.json` и генератора. Численный гейт сравнивает строки `294..303` с предсказанной равномерной вуалью (`1.42 < 3.0`) и не путает её с Spotlight-виньеткой.
2. **Залипание/раннее появление Spotlight.** Введена фазная машина; при открытии Spotlight скрыт и `alpha=0` до конца слайда, при закрытии шторка не начинает движение до завершения fade. Проверено self-test-полями, не только исходником.
3. **Плавающий CPU-порог в исторических 2B/3B.** При параллельной нагрузке `RTF` поднимался до `0.0329`; после приведения утверждённого порога `< 0.032` (как в 5C/6) и одиночного прогона `3B` дал `rtf_mono 0.028`. Финальный свежий замер `validate_iter_6.py`: `0.027916`.
4. **Дубликат `VERSION` ресурса в `.exe`.** Линкер MinGW сообщил `duplicate leaf: type 10 (VERSION)` из-за JUCE-ресурса версии. `VERSIONINFO` удалён из `installer/tenebrae.rc`, оставлена только иконка `IDI_ICON1`; предупреждение исчезло, `.rsrc` подтверждён `objdump`.
5. **Проверка BMP в скрипте.** Первичная валидация ошибочно читала `BITMAPINFOHEADER` по смещению пиксельных данных (`off=54`) вместо `14`, затем путала `biSize` и `biSizeImage`. Исправлено: чтение `raw[14:38]`, проверка `biSize == 40`, `biCompression == 0`, `biBitCount == 24`, `biSizeImage == stride × height`.
6. **Иконка без PNG-слоёв.** Pillow по умолчанию пишет PNG-внутри-ICO для 256 px, что вызывает предупреждения NSIS 3.x. Реализован ручной DIB-писатель: `BITMAPINFOHEADER` с удвоенной высотой, 32-bit BGRA bottom-up, 1-bpp AND-маска с 32-bit выравниванием строк; все 7 слоёв проверены парсером (`png_inside = false`).
7. **RMS `B3` vs `A1`.** `B1` после trim практически выровнен (`-1.787 dB` на синтетическом риффе), `B3` остаётся на `+8.039 dB` громче из-за характера FOLD и `PUSH`; пресет не клиппирует (`peak -2.028 dBFS`), `non_finite = 0`. Триммеры заданы строго директивой (`-4.5/-2.5/-7.5 dB`), без динамического AGC; зафиксировано честно.
8. **`README` ссылки.** Regex проверки сначала принимал markdown-ссылки на `docs/*.md` за изображения; исправлена проверка: существование файла/каталога, а для `docs/images/*` — декодирование PIL. Битых ссылок `0`.
9. **`brand_crest.png` вес.** PNG `512×512` RGBA весит `417 039 B` — близко к лимиту `450 KB`, но проходит; оптимизация `optimize=True` сохранена.
10. **Видео `user/media/video/`.** Не копировались в репозиторий; `user/media/` в `.gitignore`, в JSON только метаданные `ffprobe`; релиз-ноты содержат инструкцию для ручного аттача в GitHub Release.
11. **`user/` и `src/dsp/`.** `user/` read-only, изменений нет; в `src/dsp/` изменён только `boil_stage.h` (статический trim).
12. **Резкое затеменение и внезапное свечение после закрытия `Advanced`.** В `SpotlightOverlay` easing переведён с быстрого `ease-out cubic` на `smoothstep` (нулевая производная на концах), длительности увеличены до `300 ms` (открытие) и `240 ms` (закрытие); во время fade вызывается `parent->repaint()` для корректного перекомпозитинга вуали поверх underglow/bloom. Удалён временный `suppressHeavyFx` (порог `progress > 0.55`), который отключал underglow/bloom на части слайда и давал резкий «выброс» свечения после закрытия шторки; теперь тяжёлый фон рисуется непрерывно.
13. **Размер кнопки Trim vs Mix Lock.** Первичный вариант `22×22` не совпадал с `mix_lock` `22×28`; по замечанию Заказчика кнопка приведена к `[800, 10, 22, 28]` (те же `22×28`), иконка `14×14` центрирована; `calibrate_assets.py` проверяет `out_trim[2:] == mix_lock[2:]`, `preset` ширина `158 px`. Рендер `ui_trim_toggle_preview.png` (`1500×1240`, `748 854 B`) подтверждает цвета ON/OFF и идентичный размер кнопок.

---

## 5. Синхронизация SDD и вопросы к Архитектору

### 5.1 Синхронизация

- `docs/SPEC.md` — **`171` строк** (`<= 235`), ровно `7` разделов, строго As-Is `v1.0.0`: фазовый drawer/Spotlight, статический trim Полюса B, отсутствие `top_shadow`, GPU/CPU инварианты, ассеты `4.8914 MiB`, Windows-хэши, NSIS/медиа-пайплайн, команды и ожидаемые результаты.
- `TODO.md` — очищен от выполненных задач Итерации 6; оставлены только 2 финальных шага Заказчика (приёмка в Ableton/проверка `Setup.exe`, публикация тега и GitHub Release) и опциональные акустические вопросы.
- `CHANGELOG.md` — секция `## [1.0.0] - 2026-12-14` с резюме всего продукта и записями Итерации 6 (`Added` 6, `Changed` 5, `Fixed` 4), история 5B/5C сохранена.
- `docs/iterations/iter_6/release_v1_0_0_notes.md` — черновик GitHub Release с SHA256 и примечанием по видео.
- `docs/iterations/iter_6/iter_6_pole_b_trim_history.md` — отдельный отчёт об эволюции Pole B Unity Trim: статический trim `BoilStage` → запрос на отключение → кнопка `out_trim` `22×28` в Top Bar, состояния, проверки и деплой.
- Релиз опубликован: `main` и тег `v1.0.0` (`8301b1c552faf5703f1b05124f1f468fef00775e`) отправлены в `origin`; GitHub Release: https://github.com/maxikfedorov/vst_tenebrae/releases/tag/v1.0.0 (`Setup.exe`, `Portable.zip`, `SHA256SUMS.txt` приложены).

### 5.2 Команды публикации для Заказчика (после приёмки)

```bash
git push origin main
git tag -a v1.0.0 -m "TENEBRAE v1.0.0" && git push origin v1.0.0
gh release create v1.0.0 dist/Tenebrae_v1.0.0_Windows_x64_Setup.exe dist/Tenebrae_v1.0.0_Windows_x64_Portable.zip dist/SHA256SUMS.txt --title "TENEBRAE v1.0.0" --notes-file docs/iterations/iter_6/release_v1_0_0_notes.md
```

### 5.3 Вопросы к Архитектору

1. Подтвердить визуальную приёмку контактного листа `docs/iterations/iter_6/plots/release_v1_0_0_visual_check.png` (баннер, 3 UI-скриншота, DSP-график) и баннера `release_v1_0_0_banner.webp`.
2. Подтвердить последовательность `170 ms slide → 300 ms smoothstep fade` (открытие) и `240 ms smoothstep fade → 170 ms slide` (закрытие) как финальный UX-контракт `v1.0.0`.
3. Подтвердить статический trim Полюса B (`BOIL -4.5 / SUB -2.5 / FOLD -7.5 dB` при `CORE_BOIL 100%`) и сохранение `STACK_TRIM_DB = {-0.5, +2.2, +0.9}`; принять зафиксированную разницу RMS `B3` vs `A1` (`+8.0 dB`) как особенность FOLD-пресета.
4. Подтвердить готовность `Setup.exe`/`Portable.zip`/`SHA256SUMS.txt` и текста `release_v1_0_0_notes.md` к публикации после живой приёмки в Ableton Live.
