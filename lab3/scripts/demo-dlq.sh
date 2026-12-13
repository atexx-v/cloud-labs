#!/usr/bin/env bash
set -euo pipefail

TF="$(cd "$(dirname "$0")/.." && pwd)/terraform"
QUEUE="$(terraform -chdir="$TF" output -raw queue_url)"
DLQ="$(terraform -chdir="$TF" output -raw dlq_url)"

echo "кладемо в чергу пошкоджене повідомлення в обхід приймача"
aws sqs send-message --queue-url "$QUEUE" --message-body '{"sensor_id":"broken","value":"не число"}' --query MessageId --output text

for i in $(seq 1 12); do
  sleep 20
  count="$(aws sqs get-queue-attributes --queue-url "$DLQ" --attribute-names ApproximateNumberOfMessages --query 'Attributes.ApproximateNumberOfMessages' --output text)"
  echo "спроба $i: у DLQ повідомлень $count"
  [ "$count" != "0" ] && break
done

aws sqs receive-message --queue-url "$DLQ" --max-number-of-messages 1 --visibility-timeout 0 --query 'Messages[0].Body' --output text
