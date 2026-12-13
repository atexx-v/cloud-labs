import hmac
import os


def header(event: dict, name: str):
    headers = event.get("headers") or {}
    for key, value in headers.items():
        if key.lower() == name:
            return value
    return None


def is_authorized(event: dict) -> bool:
    expected = os.environ.get("API_KEY", "")
    given = header(event, "x-api-key")
    if not expected or not given:
        return False
    return hmac.compare_digest(given.encode(), expected.encode())
