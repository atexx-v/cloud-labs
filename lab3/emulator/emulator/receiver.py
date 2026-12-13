import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SENSOR_TYPES = {"temperature", "humidity", "light"}
REQUIRED = ("sensor_id", "sensor_type", "value", "unit", "location", "measured_at")


def validate(body):
    errors = []
    if not isinstance(body, dict):
        return ["тіло запиту має бути JSON-об'єктом"]
    for field in REQUIRED:
        if field not in body:
            errors.append(f"немає поля {field}")
    if body.get("sensor_type") not in SENSOR_TYPES and "sensor_type" in body:
        errors.append("sensor_type має бути одним із: " + ", ".join(sorted(SENSOR_TYPES)))
    return errors


class Receiver(ThreadingHTTPServer):
    def __init__(self, address, api_key):
        super().__init__(address, Handler)
        self.api_key = api_key
        self.lock = threading.Lock()
        self.received = 0
        self.rejected = 0


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        if self.headers.get("x-api-key") != self.server.api_key:
            self.reply(401, {"error": "невірний ключ доступу"})
            return
        try:
            errors = validate(json.loads(raw))
        except json.JSONDecodeError:
            errors = ["тіло запиту не є коректним JSON"]
        with self.server.lock:
            if errors:
                self.server.rejected += 1
            else:
                self.server.received += 1
                count = self.server.received
        if errors:
            self.reply(400, {"errors": errors})
        else:
            self.reply(202, {"message_id": f"local-{count}"})


def main():
    port = int(os.environ.get("RECEIVER_PORT", "8080"))
    api_key = os.environ.get("RECEIVER_API_KEY", "dev-key")
    server = Receiver(("127.0.0.1", port), api_key)
    print(f"локальний приймач на http://127.0.0.1:{port}/measurements, ключ {api_key}", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        print(f"прийнято={server.received} відхилено={server.rejected}", file=sys.stderr)


if __name__ == "__main__":
    main()
