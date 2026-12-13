import json
import logging
import os
from datetime import datetime, timezone

from common import blob, db, nosql
from common.rules import evaluate, normalize
from common.validation import parse_utc, validate_measurement

log = logging.getLogger()
log.setLevel(logging.INFO)

PREVIOUS_SQL = (
    "SELECT value FROM measurements WHERE sensor_id = %s AND measured_at < %s "
    "ORDER BY measured_at DESC LIMIT 1"
)

INSERT_SQL = (
    "INSERT INTO measurements (sensor_id, measured_at, sensor_type, raw_value, raw_unit, value, unit, "
    "lat, lon, delta, is_anomaly, anomaly_reason, object_key, message_id, received_at) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (sensor_id, measured_at) DO NOTHING"
)


class PoisonMessage(Exception):
    pass


class ImageNotReady(Exception):
    pass


def received_at(body: dict, record: dict) -> datetime:
    parsed = parse_utc(body.get("received_at")) if isinstance(body, dict) else None
    if parsed is not None:
        return parsed
    sent = record.get("attributes", {}).get("SentTimestamp")
    if sent:
        return datetime.fromtimestamp(int(sent) / 1000, tz=timezone.utc)
    return datetime.now(timezone.utc)


def check_image(message: dict) -> None:
    bucket = os.environ.get("IMAGES_BUCKET")
    if not bucket:
        return
    key = message["object_key"]
    if not key.startswith(blob.safe_part(message["sensor_id"]) + "/"):
        raise PoisonMessage(f"object_key {key!r} не належить датчику {message['sensor_id']}")
    size = blob.object_size(bucket, key)
    if size is None:
        raise ImageNotReady(f"файл {key} ще не завантажено в сховище")
    if size > int(os.environ.get("MAX_IMAGE_BYTES", "1048576")):
        raise PoisonMessage(f"файл {key} завеликий: {size} байт")


def process(record: dict) -> dict:
    try:
        body = json.loads(record["body"])
    except (json.JSONDecodeError, TypeError, KeyError) as exc:
        raise PoisonMessage(f"тіло повідомлення не є JSON: {exc}")

    message, errors = validate_measurement(body)
    if errors:
        raise PoisonMessage("некоректне повідомлення: " + "; ".join(errors))

    sensor_type = message["sensor_type"]
    measured_at = parse_utc(message["measured_at"])
    value, unit, unit_problem = normalize(sensor_type, float(message["value"]), message["unit"])

    if sensor_type == "camera":
        check_image(message)

    previous_rows = db.run_query(PREVIOUS_SQL, (message["sensor_id"], measured_at))
    previous = previous_rows[0][0] if previous_rows else None
    delta, is_anomaly, reason = evaluate(sensor_type, value, previous, unit_problem)

    arrived = received_at(body, record)
    raw_stored = None
    if nosql.enabled():
        raw_stored = nosql.store_raw(message, measured_at, record.get("messageId", ""), arrived)

    inserted = db.run_query(
        INSERT_SQL,
        (
            message["sensor_id"],
            measured_at,
            sensor_type,
            float(message["value"]),
            message["unit"],
            value,
            unit,
            message["location"]["lat"],
            message["location"]["lon"],
            delta,
            is_anomaly,
            reason,
            message.get("object_key"),
            record.get("messageId", ""),
            arrived,
        ),
    )
    return {
        "sensor_id": message["sensor_id"],
        "sensor_type": sensor_type,
        "value": value,
        "unit": unit,
        "delta": delta,
        "anomaly": is_anomaly,
        "duplicate": inserted == 0,
        "raw_stored": raw_stored,
    }


def handler(event, context):
    failures = []
    for record in event.get("Records", []):
        try:
            result = process(record)
            log.info(json.dumps({"event": "processed", "message_id": record.get("messageId"), **result}, ensure_ascii=False))
        except PoisonMessage as exc:
            log.error(json.dumps({"event": "poison", "message_id": record.get("messageId"), "error": str(exc)}, ensure_ascii=False))
            failures.append({"itemIdentifier": record["messageId"]})
        except Exception as exc:
            log.exception("збій обробки %s", record.get("messageId"))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
