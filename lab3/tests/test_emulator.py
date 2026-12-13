import json
import threading

import pytest

from emulator.config import ConfigError, load_config, parse_sensor
from emulator.receiver import Receiver
from emulator.runner import build_payload, run


@pytest.fixture
def receiver():
    server = Receiver(("127.0.0.1", 0), "secret")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


def config_for(server, api_key="secret", duration=1.0, sensors=None):
    port = server.server_address[1]
    env = {"EMULATOR_URL": f"http://127.0.0.1:{port}/measurements", "EMULATOR_API_KEY": api_key,
           "EMULATOR_DURATION_S": str(duration), "EMULATOR_STATS_INTERVAL_S": "0.5"}
    return load_config(None, env)


def test_interval_below_range_is_rejected():
    with pytest.raises(ConfigError):
        parse_sensor({"sensor_id": "t", "sensor_type": "temperature", "interval_ms": 10})


def test_interval_above_range_is_rejected():
    with pytest.raises(ConfigError):
        parse_sensor({"sensor_id": "t", "sensor_type": "temperature", "interval_ms": 101})


def test_interval_bounds_are_accepted():
    assert parse_sensor({"sensor_id": "a", "sensor_type": "light", "interval_ms": 20}).interval_ms == 20
    assert parse_sensor({"sensor_id": "b", "sensor_type": "light", "interval_ms": 100}).interval_ms == 100


def test_unknown_sensor_type_is_rejected():
    with pytest.raises(ConfigError):
        parse_sensor({"sensor_id": "x", "sensor_type": "pressure", "interval_ms": 50})


def test_missing_url_and_key():
    with pytest.raises(ConfigError):
        load_config(None, {})
    with pytest.raises(ConfigError):
        load_config(None, {"EMULATOR_URL": "http://localhost"})


def test_duplicate_ids_are_rejected(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"url": "http://x", "api_key": "k", "sensors": [
        {"sensor_id": "a", "sensor_type": "light", "interval_ms": 50},
        {"sensor_id": "a", "sensor_type": "humidity", "interval_ms": 50}]}))
    with pytest.raises(ConfigError):
        load_config(str(path), {})


def test_file_values_are_overridden_by_env(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"url": "http://file", "api_key": "file-key"}))
    config = load_config(str(path), {"EMULATOR_URL": "http://env"})
    assert config.url == "http://env"
    assert config.api_key == "file-key"
    assert len(config.sensors) == 3


def test_payload_has_all_required_fields():
    sensor = parse_sensor({"sensor_id": "t1", "sensor_type": "temperature", "interval_ms": 50, "lat": 1.5, "lon": 2.5})
    payload = build_payload(sensor, 21.5)
    assert set(payload) == {"sensor_id", "sensor_type", "value", "unit", "location", "measured_at"}
    assert payload["unit"] == "C"
    assert payload["location"] == {"lat": 1.5, "lon": 2.5}
    assert payload["measured_at"].endswith("Z")


def test_emulator_delivers_messages(receiver):
    stats = run(config_for(receiver), seed=1)
    sent, errors = stats.totals()
    assert sent > 20
    assert errors == 0
    assert receiver.received == sent
    assert receiver.rejected == 0


def test_wrong_key_counts_errors(receiver):
    stats = run(config_for(receiver, api_key="wrong", duration=0.6), seed=1)
    sent, errors = stats.totals()
    assert sent == 0
    assert errors > 5


def test_unreachable_receiver_counts_errors():
    env = {"EMULATOR_URL": "http://127.0.0.1:9/measurements", "EMULATOR_API_KEY": "k",
           "EMULATOR_DURATION_S": "0.6", "EMULATOR_TIMEOUT_S": "0.5"}
    stats = run(load_config(None, env), seed=1)
    sent, errors = stats.totals()
    assert sent == 0
    assert errors > 0
