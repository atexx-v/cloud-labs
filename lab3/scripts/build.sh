#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/build"
PYTHON="${PYTHON:-python3}"

rm -rf "$OUT"
mkdir -p "$OUT"

for dir in "$ROOT"/functions/*/; do
  name="$(basename "$dir")"
  [ "$name" = "common" ] && continue
  ls "$dir"*.py >/dev/null 2>&1 || continue

  mkdir -p "$OUT/$name"
  cp "$dir"*.py "$OUT/$name/"
  cp -R "$ROOT/functions/common" "$OUT/$name/common"

  if [ -f "$dir/requirements.txt" ]; then
    "$PYTHON" -m pip install --quiet --no-compile --target "$OUT/$name" -r "$dir/requirements.txt"
  fi

  find "$OUT/$name" -name "__pycache__" -type d -prune -exec rm -rf {} +
  find "$OUT/$name" -name "*.dist-info" -type d -prune -exec rm -rf {} +
  echo "зібрано $name"
done
