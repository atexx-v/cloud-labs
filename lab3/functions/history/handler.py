import json
import os
from datetime import datetime, timezone

from common import db
from common.auth import is_authorized
from common.http import response
from common.validation import parse_utc

COLUMNS = (
    "sensor_id, sensor_type, measured_at, value, unit, raw_value, raw_unit, lat, lon, "
    "delta, is_anomaly, anomaly_reason, object_key"
)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def parse_query(params: dict):
    errors = []
    default_limit = int(os.environ.get("DEFAULT_LIMIT", "100"))
    max_limit = int(os.environ.get("MAX_LIMIT", "1000"))

    start = end = None
    if params.get("from"):
        start = parse_utc(params["from"])
        if start is None:
            errors.append("from: час ISO 8601 в UTC")
    if params.get("to"):
        end = parse_utc(params["to"])
        if end is None:
            errors.append("to: час ISO 8601 в UTC")
    if start and end and start > end:
        errors.append("from має бути не пізніше за to")

    limit = default_limit
    if params.get("limit"):
        try:
            limit = int(params["limit"])
        except ValueError:
            limit = 0
        if not 1 <= limit <= max_limit:
            errors.append(f"limit: ціле число від 1 до {max_limit}")
    return start, end, limit, errors


def serialize(row) -> dict:
    (sensor_id, sensor_type, measured_at, value, unit, raw_value, raw_unit, lat, lon,
     delta, is_anomaly, reason, object_key) = row
    item = {
        "sensor_id": sensor_id,
        "sensor_type": sensor_type,
        "measured_at": iso(measured_at),
        "value": value,
        "unit": unit,
        "raw_value": raw_value,
        "raw_unit": raw_unit,
        "location": {"lat": lat, "lon": lon},
        "delta": delta,
        "is_anomaly": is_anomaly,
        "anomaly_reason": reason,
    }
    if object_key:
        item["object_key"] = object_key
    return item


def handler(event, context):
    if not is_authorized(event):
        return response(401, {"error": "невірний або відсутній ключ x-api-key"})

    sensor_id = (event.get("pathParameters") or {}).get("sensor_id", "").strip()
    if not sensor_id:
        return response(400, {"errors": ["sensor_id у шляху обов'язковий"]})

    start, end, limit, errors = parse_query(event.get("queryStringParameters") or {})
    if errors:
        return response(400, {"errors": errors})

    sql = f"SELECT {COLUMNS} FROM measurements WHERE sensor_id = %s"
    params = [sensor_id]
    if start:
        sql += " AND measured_at >= %s"
        params.append(start)
    if end:
        sql += " AND measured_at <= %s"
        params.append(end)
    sql += " ORDER BY measured_at DESC LIMIT %s"
    params.append(limit)

    rows = db.run_query(sql, tuple(params))
    return response(200, [serialize(row) for row in rows])
