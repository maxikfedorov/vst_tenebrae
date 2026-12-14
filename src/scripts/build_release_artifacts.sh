#!/usr/bin/env bash
# Build the TENEBRAE v1.0.0 Windows x64 release artefacts.
#
# Produces, inside dist/:
#   1. Tenebrae_v${VERSION}_Windows_x64_Setup.exe    (NSIS Modern UI 2)
#   2. Tenebrae_v${VERSION}_Windows_x64_Portable.zip (VST3 bundle + standalone)
#   3. SHA256SUMS.txt                                (verified with sha256sum -c)
#
# Usage:
#   src/scripts/build_release_artifacts.sh [--build] [--version 1.0.0]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DEFAULT_VERSION="$(sed -n 's/^project(Tenebrae VERSION \([0-9][0-9.]*\).*/\1/p' \
  "$ROOT/CMakeLists.txt" | head -1)"
VERSION="${DEFAULT_VERSION:-1.0.0}"
DO_BUILD=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --build) DO_BUILD=1; shift ;;
    --version) VERSION="$2"; shift 2 ;;
    -h|--help)
      echo "usage: $0 [--build] [--version X.Y.Z]"
      exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

DIST="$ROOT/dist"
STAGE="$ROOT/.temp/release_staging"
BUILD_WIN="$ROOT/build_win"
VST_SRC="$BUILD_WIN/Tenebrae_artefacts/Release/VST3/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3"
EXE_SRC="$BUILD_WIN/Tenebrae_artefacts/Release/Standalone/Tenebrae.exe"
NSI="$ROOT/installer/tenebrae.nsi"
LICENSE="$ROOT/LICENSE"
LOG="$ROOT/.temp/release_nsis.log"

SETUP="$DIST/Tenebrae_v${VERSION}_Windows_x64_Setup.exe"
PORTABLE="$DIST/Tenebrae_v${VERSION}_Windows_x64_Portable.zip"
SUMS="$DIST/SHA256SUMS.txt"

command -v makensis >/dev/null || { echo "ERROR: makensis (NSIS) not found" >&2; exit 3; }
command -v zip      >/dev/null || { echo "ERROR: zip not found" >&2; exit 3; }
command -v unzip    >/dev/null || { echo "ERROR: unzip not found" >&2; exit 3; }
command -v sha256sum >/dev/null || { echo "ERROR: sha256sum not found" >&2; exit 3; }

if [[ "$DO_BUILD" -eq 1 ]]; then
  echo "==> Building Windows x64 VST3 + Standalone"
  cmake --build "$BUILD_WIN" --target Tenebrae_VST3 Tenebrae_Standalone \
    -j"$(nproc)"
fi

for f in "$VST_SRC" "$EXE_SRC" "$NSI" "$LICENSE" \
         "$ROOT/installer/assets/tenebrae.ico" \
         "$ROOT/installer/assets/nsis_wizard.bmp" \
         "$ROOT/installer/assets/nsis_header.bmp"; do
  [[ -f "$f" ]] || { echo "ERROR: missing required file: $f" >&2; exit 4; }
done

echo "==> Staging release tree"
rm -rf "$STAGE"
mkdir -p "$STAGE/portable/Tenebrae.vst3/Contents/x86_64-win"
cp "$VST_SRC" "$STAGE/portable/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3"
cp "$EXE_SRC" "$STAGE/portable/Tenebrae.exe"
cp "$LICENSE" "$STAGE/portable/LICENSE"

cat > "$STAGE/portable/README.txt" <<TXT
TENEBRAE v${VERSION} by FEDOROV — Portable install
1. Copy the Tenebrae.vst3 folder into C:\\Program Files\\Common Files\\VST3\\ so every DAW can see it.
2. Copy "Tenebrae.exe" anywhere you like for the standalone application.
3. Rescan plug-ins in your DAW and insert TENEBRAE on the DI track BEFORE the high-gain amp sim / cab IR.
TENEBRAE is free software under the GNU GPLv3. Source: https://github.com/maxikfedorov/vst_tenebrae
TXT

# A cleanly-named bundle for NSIS (same payload as the portable folder).
mkdir -p "$STAGE/bundle/Tenebrae.vst3/Contents/x86_64-win"
cp "$VST_SRC" "$STAGE/bundle/Tenebrae.vst3/Contents/x86_64-win/Tenebrae.vst3"
cp "$LICENSE" "$STAGE/bundle/Tenebrae.vst3/LICENSE"

echo "==> Building NSIS Setup.exe"
mkdir -p "$DIST" "$ROOT/.temp"
rm -f "$SETUP"
(
  cd "$ROOT/installer"
  makensis -V2 -WX \
    -DVERSION="$VERSION" \
    -DPRODUCT_NAME="TENEBRAE" \
    -DPUBLISHER="FEDOROV" \
    -DSRC_VST3="$STAGE/bundle/Tenebrae.vst3" \
    -DSRC_EXE="$EXE_SRC" \
    -DOUTFILE="$SETUP" \
    "$NSI"
) > "$LOG" 2>&1
cat "$LOG"

echo "==> Building Portable.zip"
rm -f "$PORTABLE"
(
  cd "$STAGE/portable"
  zip -9 -r -q "$PORTABLE" .
)

echo "==> Writing SHA256SUMS.txt"
rm -f "$SUMS"
(
  cd "$DIST"
  sha256sum "$(basename "$SETUP")" "$(basename "$PORTABLE")" > "$SUMS"
)
(
  cd "$DIST"
  sha256sum -c "$SUMS"
)

echo "==> Portable.zip contents"
unzip -l "$PORTABLE"

echo "==> Release artefacts"
ls -l "$SETUP" "$PORTABLE" "$SUMS"
cat "$SUMS"
