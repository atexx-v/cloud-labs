import json

import pytest

from conftest import sample_measurement


class FakeDB:
    def __init__(self):
        self.rows = {}
        self.fail = None

    def __call__(self, sql, params=()):
        if self.fail:
            raise self.fail
        if sql.startswith("SELECT value FROM measurements"):
            sensor_id, at = params
            earlier = [row for (sid, t), row in self.rows.items() if sid == sensor_id and t < at]
            if not earlier:
                return []
            return [(max(earlier, key=lambda row: row["measured_at"])["value"],)]
        if sql.startswith("INSERT INTO measurements"):
            key = (params[0], params[1])
            if key in self.rows:
                return 0
            self.rows[key] = {
                "measured_at": params[1], "sensor_type": params[2], "raw_value": params[3], "raw_unit": params[4],
                "value": params[5], "unit": params[6], "delta": params[9], "is_anomaly": params[10],
                "reason": params[11], "object_key": params[12], "message_id": params[13],
            }
            return 1
        raise AssertionError(sql)


@pytest.fixture
def processor(loader, monkeypatch):
    module = loader("processor")
    fake = FakeDB()
    monkeypatch.setattr(module.db, "run_query", fake)
    return module, fake


def record(message_id, body):
    return {"messageId": message_id, "body": body if isinstance(body, str) else json.dumps(body), "attributes": {}}


def run(module, *records):
    return module.handler({"Records": list(records)}, None)


def row(fake, sensor_id, index=0):
    items = sorted((k for k in fake.rows if k[0] == sensor_id), key=lambda k: k[1])
    return fake.rows[items[index]]


def test_valid_message_is_stored(processor):
    module, fake = processor
    result = run(module, record("m1", sample_measurement()))
    assert result == {"batchItemFailures": []}
    stored = row(fake, "temp-01")
    assert stored["value"] == 21.5 and stored["is_anomaly"] is False and stored["message_id"] == "m1"


def test_redelivery_does_not_create_duplicate(processor):
    module, fake = processor
    body = sample_measurement()
    run(module, record("m1", body))
    result = run(module, record("m1-again", body))
    assert result == {"batchItemFailures": []}
    assert len(fake.rows) == 1
    assert row(fake, "temp-01")["message_id"] == "m1"


def test_fahrenheit_is_normalized(processor):
    module, fake = processor
    run(module, record("m1", sample_measurement(value=212.0, unit="F")))
    stored = row(fake, "temp-01")
    assert stored["value"] == 100.0 and stored["unit"] == "C"
    assert stored["raw_value"] == 212.0 and stored["raw_unit"] == "F"
    assert stored["is_anomaly"] is True


def test_delta_is_computed_from_previous(processor):
    module, fake = processor
    run(module, record("m1", sample_measurement(measured_at="2026-12-14T10:00:00Z", value=20.0)))
    run(module, record("m2", sample_measurement(measured_at="2026-12-14T10:00:01Z", value=27.0)))
    second = row(fake, "temp-01", 1)
    assert second["delta"] == 7.0 and second["is_anomaly"] is True


def test_humidity_out_of_range_is_stored_as_anomaly(processor):
    module, fake = processor
    run(module, record("m1", sample_measurement(sensor_id="hum-01", sensor_type="humidity", unit="%", value=108.0)))
    assert row(fake, "hum-01")["is_anomaly"] is True


def test_light_kilolux_is_converted(processor):
    module, fake = processor
    run(module, record("m1", sample_measurement(sensor_id="l-1", sensor_type="light", unit="klx", value=2.0)))
    stored = row(fake, "l-1")
    assert stored["value"] == 2000.0 and stored["unit"] == "lux"


def test_camera_stores_object_key(processor):
    module, fake = processor
    run(module, record("m1", sample_measurement(sensor_id="cam-1", sensor_type="camera", unit="bytes", value=5000, object_key="cam-1/a.png")))
    assert row(fake, "cam-1")["object_key"] == "cam-1/a.png"


def test_poison_message_is_reported_and_others_are_processed(processor):
    module, fake = processor
    result = run(module, record("bad", "це не json"), record("good", sample_measurement()))
    assert result == {"batchItemFailures": [{"itemIdentifier": "bad"}]}
    assert len(fake.rows) == 1


def test_invalid_fields_are_poison(processor):
    module, fake = processor
    result = run(module, record("bad", sample_measurement(value="abc")))
    assert result["batchItemFailures"] == [{"itemIdentifier": "bad"}]
    assert not fake.rows


def test_database_error_is_reported_for_retry(processor):
    module, fake = processor
    fake.fail = RuntimeError("база недоступна")
    result = run(module, record("m1", sample_measurement()), record("m2", sample_measurement(sensor_id="x")))
    assert result["batchItemFailures"] == [{"itemIdentifier": "m1"}, {"itemIdentifier": "m2"}]


def test_empty_batch(processor):
    module, _ = processor
    assert run(module) == {"batchItemFailures": []}
