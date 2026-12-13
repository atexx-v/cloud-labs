import json
import os
from datetime import datetime, timezone

import boto3

from common.auth import is_authorized
from common.http import response
from common.validation import validate_measurement

MAX_BODY_BYTES = 8192

sqs = boto3.client("sqs")


def handler(event, context):
    if not is_authorized(event):
        return response(401, {"error": "невірний або відсутній ключ x-api-key"})

    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        return response(400, {"errors": ["тіло запиту має бути JSON у тексті"]})
    if len(raw) > MAX_BODY_BYTES:
        return response(400, {"errors": [f"тіло запиту більше {MAX_BODY_BYTES} байт"]})

    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        return response(400, {"errors": ["тіло запиту не є коректним JSON"]})

    message, errors = validate_measurement(body)
    if errors:
        return response(400, {"errors": errors})

    message["received_at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    sent = sqs.send_message(
        QueueUrl=os.environ["QUEUE_URL"],
        MessageBody=json.dumps(message, separators=(",", ":")),
        MessageAttributes={"sensor_type": {"DataType": "String", "StringValue": message["sensor_type"]}},
    )
    return response(202, {"message_id": sent["MessageId"]})
