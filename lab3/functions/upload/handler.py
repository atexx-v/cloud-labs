import json
import os

from common import blob
from common.auth import is_authorized
from common.http import response


def handler(event, context):
    if not is_authorized(event):
        return response(401, {"error": "невірний або відсутній ключ x-api-key"})

    sensor_id = ((event.get("pathParameters") or {}).get("sensor_id") or "").strip()
    if not sensor_id or len(sensor_id) > 64:
        return response(400, {"errors": ["sensor_id у шляху обов'язковий, до 64 символів"]})

    raw = event.get("body")
    if raw:
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            return response(400, {"errors": ["тіло має бути JSON"]})
        if not isinstance(body, dict):
            return response(400, {"errors": ["тіло має бути JSON-об'єктом"]})
        if body.get("content_type", "image/png") != "image/png":
            return response(400, {"errors": ["content_type: підтримується лише image/png"]})

    bucket = os.environ["BUCKET"]
    ttl = int(os.environ.get("UPLOAD_TTL", "300"))
    max_bytes = int(os.environ.get("MAX_IMAGE_BYTES", "1048576"))
    key = blob.new_object_key(sensor_id)
    grant = blob.presign_upload(bucket, key, max_bytes, ttl)
    return response(200, {
        "url": grant["url"],
        "fields": grant["fields"],
        "object_key": key,
        "expires_in": ttl,
        "max_bytes": max_bytes,
    })
