#!/usr/bin/env bash
# Разворачивает изолированное Python-окружение .venv и проверяет импорты.
# Системный Python не модифицируется. Повторный запуск идемпотентен.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VENV="$ROOT/.venv"
REQ="$ROOT/requirements.txt"

echo "[bootstrap] project root: $ROOT"

if [[ ! -d "$VENV" ]]; then
  echo "[bootstrap] creating venv: $VENV"
  python3 -m venv "$VENV"
else
  echo "[bootstrap] venv already exists"
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "[bootstrap] upgrading pip/setuptools/wheel"
python -m pip install --quiet --upgrade pip setuptools wheel

echo "[bootstrap] installing requirements"
python -m pip install --quiet -r "$REQ"

echo "[bootstrap] verifying imports"
python - <<'PY'
import sys
import numpy, scipy, matplotlib, soundfile, PIL, fontTools
print("python      :", sys.version.split()[0])
print("numpy       :", numpy.__version__)
print("scipy       :", scipy.__version__)
print("matplotlib  :", matplotlib.__version__)
print("soundfile   :", soundfile.__version__)
print("Pillow      :", PIL.__version__)
print("fontTools   :", fontTools.version)
print("[bootstrap] OK")
PY
