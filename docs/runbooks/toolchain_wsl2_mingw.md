
# Runbook: Toolchain WSL2 -> Windows x64 (JUCE 7.0.12 + MinGW-w64)

## 1. Обязательные инварианты кросс-компиляции

- **JUCE:** строго тег **`7.0.12`** в `external/JUCE` (в `.gitignore`). JUCE 8 ломает MinGW.
- **Компиляторы MinGW:** строго `x86_64-w64-mingw32-gcc-posix` и `g++-posix` (иначе не собираются `std::mutex`/`std::thread`).
- **Статическая линковка:** `-static` в `EXE`, `SHARED`, `MODULE` linker flags. Обязательная проверка `x86_64-w64-mingw32-objdump -p | grep "DLL Name"` — **0** зависимостей от `libstdc++-6.dll`, `libgcc_s_*.dll`, `libwinpthread-1.dll`.
- **WinAPI и case-shim:** подключать `cmake/mingw-case-shim/` (`Windows.h` -> `#include <windows.h>`), `-D_WIN32_WINNT=0x0A00 -DWINVER=0x0A00`, `JUCE_VST3_CAN_REPLACE_VST2=0`, `JUCE_WEB_BROWSER=0`, `JUCE_USE_CURL=0`, `POSITION_INDEPENDENT_CODE ON` для статических библиотек.
- **CPU-инструкции:** `-O3 -fno-math-errno -ffp-contract=fast -mfpmath=sse -msse2` — **строго без `-mavx2` и `-march=native`** в публичных билдах.
- **Strip и экспорты:** `x86_64-w64-mingw32-strip --strip-unneeded` вешать `POST_BUILD` строго на финальные `Tenebrae_VST3` и `Tenebrae_Standalone`. Проверять 3 экспорта: `GetPluginFactory`, `InitDll`, `ExitDll`.
- **VST3 Manifest:** при `CMAKE_CROSSCOMPILING` ставить `VST3_AUTO_MANIFEST FALSE` (Ableton Live сканирует бандл без `moduleinfo.json`).
- **Standalone icon:** `.rc` через `x86_64-w64-mingw32-windres` с абсолютным путём к 7-слойному BGRA DIB `.ico` (Pillow PNG-внутри-ICO не принимается NSIS 3.x — писать DIB-кадры явно!).

## 2. Деплой и упаковка

- **Единый канонический путь Windows VST3:** `C:\Program Files\Common Files\VST3\Tenebrae.vst3` (удалять любые per-user дубли в `AppData\Local\Programs\Common\VST3`, чтобы Ableton не грузил старую копию).
- Перед деплоем проверять, что `Ableton Live*` не запущен, удалять старый бандл целиком и сверять **MD5**.
- **NSIS (`makensis`):** MUI2, `Unicode true`, `RequestExecutionLevel admin`, `SetRegView 64`, `File /r` для VST3-бандла, 24-bit `BI_RGB` BMP (`164×314` и `150×57`), 0 warnings. Релизные артефакты (`dist/`) строго в `.gitignore`.
