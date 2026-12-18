#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF="$ROOT/terraform"
DURATION="${1:-45}"

URL="$(terraform -chdir="$TF" output -raw ingest_url)"
API="$(terraform -chdir="$TF" output -raw api_url)"
KEY="$(terraform -chdir="$TF" output -raw api_key)"
PYTHON="${PYTHON:-python3}"

CONFIG="$(mktemp)"
trap 'rm -f "$CONFIG"' EXIT
chmod 600 "$CONFIG"
URL="$URL" KEY="$KEY" DURATION="$DURATION" "$PYTHON" - "$CONFIG" <<'PY'
import json, os, sys
json.dump({
    "url": os.environ["URL"],
    "api_key": os.environ["KEY"],
    "duration_s": float(os.environ["DURATION"]),
    "sensors": [{"sensor_id": "cam-01", "sensor_type": "camera", "interval_ms": 10000,
                 "unit": "bytes", "lat": 49.8397, "lon": 24.0297}],
}, open(sys.argv[1], "w"))
PY

echo "== камера cam-01, $DURATION с: кадр йде в S3 за підписаною адресою, у чергу лише посилання =="
(cd "$ROOT/emulator" && EMULATOR_CONFIG="$CONFIG" "$PYTHON" -m emulator) || true

sleep 8
echo
echo "== останній запис камери =="
curl -s -H "x-api-key: $KEY" "$API/sensors/cam-01/history?limit=1" | "$PYTHON" -c "
import json, sys
rows = json.load(sys.stdin)
row = rows[0]
print('measured_at:', row['measured_at'])
print('розмір кадру, байт:', row['value'])
print('object_key:', row['object_key'])
print('image_url (діє 10 хв):', row['image_url'][:80] + '...')
open(sys.argv[1], 'w').write(row['image_url'])" "${CONFIG}.url"
open "$(cat "${CONFIG}.url")" 2>/dev/null || true
rm -f "${CONFIG}.url"
