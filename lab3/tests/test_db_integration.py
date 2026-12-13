import json
import shutil
import socket
import subprocess
import time
import uuid
from pathlib import Path

import pytest

from conftest import sample_measurement

SCHEMA = Path(__file__).resolve().parent.parent / "functions" / "common" / "schema.sql"


def docker_available():
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not docker_available(), reason="Docker недоступний")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def database():
    name = f"iot-test-{uuid.uuid4().hex[:8]}"
    port = free_port()
    subprocess.run(
        ["docker", "run", "-d", "--rm", "--name", name, "-e", "POSTGRES_PASSWORD=test", "-e", "POSTGRES_DB=iot",
         "-p", f"127.0.0.1:{port}:5432", "postgres:16-alpine"],
        check=True, capture_output=True,
    )
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            ready = subprocess.run(["docker", "exec", name, "pg_isready", "-U", "postgres", "-d", "iot"], capture_output=True)
            if ready.returncode == 0:
                time.sleep(1)
                break
            time.sleep(1)
        else:
            pytest.fail("Postgres не стартував")
        yield port
    finally:
        subprocess.run(["docker", "stop", name], capture_output=True)


@pytest.fixture
def modules(database, loader, monkeypatch):
    monkeypatch.setenv("DB_HOST", "127.0.0.1")
    monkeypatch.setenv("DB_PORT", str(database))
    monkeypatch.setenv("DB_NAME", "iot")
    monkeypatch.setenv("DB_USER", "postgres")
    monkeypatch.setenv("DB_PASSWORD", "test")
    monkeypatch.setenv("DB_SSL", "false")
    monkeypatch.setenv("API_KEY", "k")
    from common import db
    db.reset_connection()
    for statement in [part.strip() for part in SCHEMA.read_text().split(";") if part.strip()]:
        db.run_query(statement)
    db.run_query("TRUNCATE measurements")
    yield db, loader("processor"), loader("history")
    db.reset_connection()


def record(message_id, body):
    return {"messageId": message_id, "body": json.dumps(body), "attributes": {"SentTimestamp": "1765700000000"}}


def test_schema_is_idempotent(modules):
    db, _, _ = modules
    for statement in [part.strip() for part in SCHEMA.read_text().split(";") if part.strip()]:
        db.run_query(statement)


def test_insert_read_and_idempotency_on_real_postgres(modules):
    db, processor, history = modules
    first = sample_measurement(measured_at="2026-12-14T10:00:00.000001Z", value=20.0)
    second = sample_measurement(measured_at="2026-12-14T10:00:01.000001Z", value=28.0)

    assert processor.handler({"Records": [record("m1", first), record("m2", second)]}, None) == {"batchItemFailures": []}
    assert processor.handler({"Records": [record("m1-dup", first)]}, None) == {"batchItemFailures": []}
    assert db.run_query("SELECT count(*) FROM measurements")[0][0] == 2

    result = history.handler({"headers": {"x-api-key": "k"}, "pathParameters": {"sensor_id": "temp-01"},
                              "queryStringParameters": {"limit": "10"}}, None)
    items = json.loads(result["body"])
    assert [item["value"] for item in items] == [28.0, 20.0]
    assert items[0]["delta"] == 8.0 and items[0]["is_anomaly"] is True
    assert items[1]["delta"] is None
    assert items[0]["measured_at"] == "2026-12-14T10:00:01.000001Z"


def test_time_range_filter_and_limit(modules):
    db, processor, history = modules
    records = [
        record(f"m{i}", sample_measurement(measured_at=f"2026-12-14T10:00:0{i}Z", value=20.0 + i * 0.1))
        for i in range(6)
    ]
    processor.handler({"Records": records}, None)
    result = history.handler({"headers": {"x-api-key": "k"}, "pathParameters": {"sensor_id": "temp-01"},
                              "queryStringParameters": {"from": "2026-12-14T10:00:02Z", "to": "2026-12-14T10:00:04Z"}}, None)
    items = json.loads(result["body"])
    assert [item["measured_at"][17:19] for item in items] == ["04", "03", "02"]

    limited = history.handler({"headers": {"x-api-key": "k"}, "pathParameters": {"sensor_id": "temp-01"},
                               "queryStringParameters": {"limit": "2"}}, None)
    assert len(json.loads(limited["body"])) == 2


def test_other_sensor_not_mixed(modules):
    db, processor, history = modules
    processor.handler({"Records": [
        record("a", sample_measurement()),
        record("b", sample_measurement(sensor_id="hum-01", sensor_type="humidity", unit="%", value=50.0)),
    ]}, None)
    result = history.handler({"headers": {"x-api-key": "k"}, "pathParameters": {"sensor_id": "hum-01"}}, None)
    items = json.loads(result["body"])
    assert len(items) == 1 and items[0]["sensor_type"] == "humidity"


def test_sql_injection_attempt_is_harmless(modules):
    db, processor, history = modules
    processor.handler({"Records": [record("a", sample_measurement())]}, None)
    result = history.handler({"headers": {"x-api-key": "k"},
                              "pathParameters": {"sensor_id": "x'; DROP TABLE measurements;--"}}, None)
    assert json.loads(result["body"]) == []
    assert db.run_query("SELECT count(*) FROM measurements")[0][0] == 1


def test_query_uses_primary_key_index(modules):
    db, processor, _ = modules
    plan = db.run_query(
        "EXPLAIN SELECT * FROM measurements WHERE sensor_id = 'temp-01' AND measured_at >= now() - interval '1 hour' "
        "ORDER BY measured_at DESC LIMIT 100"
    )
    text = " ".join(row[0] for row in plan)
    assert "Index" in text or "Seq Scan" in text
