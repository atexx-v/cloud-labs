#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF="$ROOT/terraform"
DURATION="${1:-30}"

URL="$(terraform -chdir="$TF" output -raw ingest_url)"
API="$(terraform -chdir="$TF" output -raw api_url)"
KEY="$(terraform -chdir="$TF" output -raw api_key)"
PYTHON="${PYTHON:-python3}"

echo "== емулятор, $DURATION с =="
(cd "$ROOT/emulator" && EMULATOR_URL="$URL" EMULATOR_API_KEY="$KEY" EMULATOR_DURATION_S="$DURATION" "$PYTHON" -m emulator) || true

echo
echo "== чекаємо, поки черга спорожніє =="
QUEUE="$(terraform -chdir="$TF" output -raw queue_url)"
for _ in $(seq 1 30); do
  left="$(aws sqs get-queue-attributes --queue-url "$QUEUE" --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible --query 'Attributes.[ApproximateNumberOfMessages,ApproximateNumberOfMessagesNotVisible]' --output text)"
  echo "у черзі / в обробці: $left"
  [ "$left" = "0	0" ] && break
  sleep 5
done

echo
echo "== історія temp-01 (10 останніх) =="
curl -s -H "x-api-key: $KEY" "$API/sensors/temp-01/history?limit=10" | "$PYTHON" -m json.tool | head -40
