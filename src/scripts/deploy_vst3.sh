#!/usr/bin/env bash
# Deploy TENEBRAE VST3 to Windows.
#
# Canonical target (default): machine-wide
#   C:\Program Files\Common Files\VST3\Tenebrae.vst3
# Legacy per-user target (--user) is supported only for debugging and always
# warns about the duplicate-scan hazard in Ableton Live.
#
# After a --system deploy the script verifies that NO per-user duplicate exists
# (AppData\Local\Programs\Common\VST3\Tenebrae.vst3), because Ableton would
# otherwise load the stale copy.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC_DEFAULT="$ROOT/build_win/Tenebrae_artefacts/Release/VST3/Tenebrae.vst3"
SRC="${SRC:-$SRC_DEFAULT}"
MODE="system"

for arg in "$@"; do
  case "$arg" in
    --system) MODE="system" ;;
    --user) MODE="user" ;;
    --purge-user) PURGE_USER=1 ;;
    --help|-h) echo "usage: $0 [--system|--user] [--purge-user]"; exit 0 ;;
    *) echo "unknown arg: $arg" >&2; exit 2 ;;
  esac
done

BIN_NAME="Tenebrae.vst3"
SRC_BIN="$SRC/Contents/x86_64-win/$BIN_NAME"
if [[ ! -f "$SRC_BIN" ]]; then
  echo "ERROR: VST3 bundle not found at: $SRC_BIN" >&2
  exit 3
fi

WIN_USER="${WIN_USER:-maxik}"
DEST_BASE_SYSTEM="/mnt/c/Program Files/Common Files/VST3"
DEST_BASE_USER="/mnt/c/Users/$WIN_USER/AppData/Local/Programs/Common/VST3"
DEST_SYSTEM="$DEST_BASE_SYSTEM/$BIN_NAME"
DEST_USER="$DEST_BASE_USER/$BIN_NAME"

if [[ "$MODE" == "system" ]]; then
  DEST="$DEST_SYSTEM"
  if command -v powershell.exe >/dev/null 2>&1; then
    if powershell.exe -NoProfile -Command \
      "if (Get-Process -Name 'Ableton Live*' -ErrorAction SilentlyContinue) { exit 1 } else { exit 0 }"; then
      :
    else
      echo "ERROR: Ableton Live is running; close it before --system deploy." >&2
      exit 4
    fi
  fi
else
  DEST="$DEST_USER"
fi

echo "Deploying: $SRC"
echo "        -> $DEST"

if [[ "$MODE" == "system" ]]; then
  # Program Files requires an elevated Windows process (WSL root is not enough).
  WIN_SRC=$(wslpath -w "$SRC")
  PS1="/mnt/c/Users/$WIN_USER/AppData/Local/Temp/deploy_tenebrae_system.ps1"
  cat > "$PS1" <<EOF
\$ErrorActionPreference = 'Stop'
\$src  = '$WIN_SRC'
\$dest = 'C:\\Program Files\\Common Files\\VST3\\$BIN_NAME'
if (Test-Path \$dest) { Remove-Item -Recurse -Force \$dest }
New-Item -ItemType Directory -Path "\$dest\\Contents\\x86_64-win" -Force | Out-Null
Copy-Item "\$src\\Contents\\x86_64-win\\$BIN_NAME" "\$dest\\Contents\\x86_64-win\\$BIN_NAME" -Force
Write-Host 'DEPLOY_OK'
EOF
  echo "Requesting UAC elevation (confirm the Windows prompt)..."
  powershell.exe -NoProfile -Command \
    "Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','C:\\Users\\$WIN_USER\\AppData\\Local\\Temp\\deploy_tenebrae_system.ps1'"
  rm -f "$PS1"
  echo "moduleinfo.json skipped for system deploy (safe fallback)"
else
  rm -rf "$DEST"
  mkdir -p "$DEST/Contents/x86_64-win"
  cp "$SRC_BIN" "$DEST/Contents/x86_64-win/$BIN_NAME"

  # Optional moduleinfo.json via Wine helper with safe fallback.
  HELPER=$(find "$ROOT/build_win" -name 'juce_vst3_helper.exe' -type f 2>/dev/null | head -1 || true)
  if [[ -n "$HELPER" ]] && command -v wine >/dev/null 2>&1; then
    if wine "$HELPER" -create -version 1 -path "$DEST" -output "$DEST/Contents/moduleinfo.json" \
         >/dev/null 2>&1; then
      echo "moduleinfo.json generated via Wine"
    else
      echo "moduleinfo.json generation failed; continuing without it (safe fallback)"
    fi
  else
    echo "juce_vst3_helper.exe not found; continuing without moduleinfo.json (safe fallback)"
  fi
fi

SRC_MD5=$(md5sum "$SRC_BIN" | awk '{print $1}')
DST_MD5=$(md5sum "$DEST/Contents/x86_64-win/$BIN_NAME" | awk '{print $1}')
echo "source MD5: $SRC_MD5"
echo "dest   MD5: $DST_MD5"
if [[ "$SRC_MD5" != "$DST_MD5" ]]; then
  echo "ERROR: MD5 mismatch after deploy" >&2
  exit 5
fi

# Per-user duplicate guard: Ableton may pick up a stale copy from AppData.
if [[ "$MODE" == "system" ]]; then
  if [[ -e "$DEST_USER" ]]; then
    echo "WARNING: per-user duplicate found: $DEST_USER" >&2
    echo "         Ableton Live can load the stale copy; remove it manually or rerun with --purge-user." >&2
    if [[ "${PURGE_USER:-0}" == "1" ]]; then
      rm -rf "$DEST_USER"
      echo "per-user duplicate removed"
    else
      exit 6
    fi
  else
    echo "per-user duplicate check: OK (absent)"
  fi
fi

echo "Deploy OK"
