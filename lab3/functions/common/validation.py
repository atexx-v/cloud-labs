import math
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional, Tuple

SENSOR_TYPES = ("temperature", "humidity", "light", "camera")
MAX_STRING = 128


def parse_utc(value: str) -> Optional[datetime]:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        return None
    return parsed.astimezone(timezone.utc)


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_measurement(body: Any) -> Tuple[Optional[dict], List[str]]:
    if not isinstance(body, dict):
        return None, ["тіло запиту має бути JSON-об'єктом"]
    errors: List[str] = []

    sensor_id = body.get("sensor_id")
    if not isinstance(sensor_id, str) or not sensor_id.strip():
        errors.append("sensor_id: обов'язкове непорожнє рядкове поле")
    elif len(sensor_id) > MAX_STRING:
        errors.append(f"sensor_id: довжина не більше {MAX_STRING} символів")

    sensor_type = body.get("sensor_type")
    if sensor_type not in SENSOR_TYPES:
        errors.append("sensor_type: має бути одним із " + ", ".join(SENSOR_TYPES))

    if not is_number(body.get("value")):
        errors.append("value: обов'язкове скінченне число")

    unit = body.get("unit")
    if not isinstance(unit, str) or not unit.strip():
        errors.append("unit: обов'язкове непорожнє рядкове поле")
    elif len(unit) > 32:
        errors.append("unit: довжина не більше 32 символів")

    location = body.get("location")
    if not isinstance(location, dict):
        errors.append("location: обов'язковий об'єкт з полями lat і lon")
    else:
        lat, lon = location.get("lat"), location.get("lon")
        if not is_number(lat) or not -90 <= lat <= 90:
            errors.append("location.lat: число від -90 до 90")
        if not is_number(lon) or not -180 <= lon <= 180:
            errors.append("location.lon: число від -180 до 180")

    measured_at = body.get("measured_at")
    if not isinstance(measured_at, str) or parse_utc(measured_at) is None:
        errors.append("measured_at: час ISO 8601 в UTC, наприклад 2026-12-14T10:15:30.123Z")

    object_key = body.get("object_key")
    if sensor_type == "camera":
        if not isinstance(object_key, str) or not object_key:
            errors.append("object_key: обов'язкове для sensor_type=camera")
    elif object_key is not None:
        errors.append("object_key: дозволене лише для sensor_type=camera")

    if errors:
        return None, errors

    clean = {
        "sensor_id": sensor_id.strip(),
        "sensor_type": sensor_type,
        "value": body["value"],
        "unit": unit.strip(),
        "location": {"lat": body["location"]["lat"], "lon": body["location"]["lon"]},
        "measured_at": measured_at,
    }
    if sensor_type == "camera":
        clean["object_key"] = object_key
    return clean, []
