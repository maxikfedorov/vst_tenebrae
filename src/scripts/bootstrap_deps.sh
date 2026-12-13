#!/usr/bin/env bash
# Pin-checked bootstrap for TENEBRAE external dependencies (Iteration 1B).
# Everything lands in gitignored external/ and is never committed.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
EXTERNAL="$ROOT/external"
JUCE_PIN="4f43011b96eb0636104cb3e433894cda98243626"
HIIR_PIN="51ec3c01a1762a42f37539f60d95f5ef515b0f4d"
NAM_PIN="a17870c3b0dfc0a3a49dc053d6f34d6bd2e7a018"
EIGEN_PIN="bc3b39870ecb690a623a3f49149a358b95c5781d"
AUDIODSP_PIN="0827c6c2fc0deced568536142ea86f189e0b98a1"

mkdir -p "$EXTERNAL"

ensure_repo() {
  local dir="$1" url="$2" pin="$3" ref="${4:-}"
  if [[ ! -d "$dir/.git" ]]; then
    echo "cloning $url"
    if [[ -n "$ref" ]]; then
      git clone --branch "$ref" --depth 1 "$url" "$dir"
    else
      git clone "$url" "$dir"
    fi
  fi
  if ! git -C "$dir" cat-file -e "$pin^{commit}" 2>/dev/null; then
    git -C "$dir" fetch --depth 1 origin "$pin"
  fi
  git -C "$dir" checkout --detach "$pin"
  local actual
  actual="$(git -C "$dir" rev-parse HEAD)"
  if [[ "$actual" != "$pin" ]]; then
    echo "ERROR: $dir is at $actual, expected $pin" >&2
    exit 1
  fi
  echo "OK $dir @ $actual"
}

ensure_repo "$EXTERNAL/JUCE" https://github.com/juce-framework/JUCE.git "$JUCE_PIN" 7.0.12
ensure_repo "$EXTERNAL/hiir" https://github.com/LostRobotMusic/hiir.git "$HIIR_PIN"
if [[ ! -d "$EXTERNAL/NeuralAmpModelerCore/.git" ]]; then
  git clone https://github.com/sdatkinson/NeuralAmpModelerCore.git "$EXTERNAL/NeuralAmpModelerCore"
fi
git -C "$EXTERNAL/NeuralAmpModelerCore" checkout --detach "$NAM_PIN"
git -C "$EXTERNAL/NeuralAmpModelerCore" submodule update --init --recursive --depth 1

[[ "$(git -C "$EXTERNAL/NeuralAmpModelerCore/Dependencies/eigen" rev-parse HEAD)" == "$EIGEN_PIN" ]] || {
  echo "ERROR: Eigen pin mismatch" >&2; exit 1;
}
[[ "$(git -C "$EXTERNAL/NeuralAmpModelerCore/Dependencies/AudioDSPTools" rev-parse HEAD)" == "$AUDIODSP_PIN" ]] || {
  echo "ERROR: AudioDSPTools pin mismatch" >&2; exit 1;
}

echo "All pinned dependencies are ready."
