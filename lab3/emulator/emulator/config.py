import json
import os
from dataclasses import dataclass
from typing import Mapping, Optional, Tuple

SENSOR_TYPES = ("temperature", "humidity", "light", "camera")
DEFAULT_UNITS = {"temperature": "C", "humidity": "%", "light": "lux", "camera": "bytes"}
MIN_INTERVAL_MS = 20
MAX_INTERVAL_MS = 100
CAMERA_MIN_INTERVAL_MS = 10_000
CAMERA_MAX_INTERVAL_MS = 30_000


def interval_bounds(sensor_type: str):
    if sensor_type == "camera":
        return CAMERA_MIN_INTERVAL_MS, CAMERA_MAX_INTERVAL_MS
    return MIN_INTERVAL_MS, MAX_INTERVAL_MS


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class SensorConfig:
    sensor_id: str
    sensor_type: str
    interval_ms: int
    unit: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Config:
    url: str
    api_key: str
    api_url: str
    duration_s: float
    stats_interval_s: float
    timeout_s: float
    max_in_flight: int
    sensors: Tuple[SensorConfig, ...]


DEFAULT_SENSORS = [
    {"sensor_id": "temp-01", "sensor_type": "temperature", "interval_ms": 50, "lat": 49.8397, "lon": 24.0297},
    {"sensor_id": "hum-01", "sensor_type": "humidity", "interval_ms": 80, "lat": 49.8419, "lon": 24.0315},
    {"sensor_id": "light-01", "sensor_type": "light", "interval_ms": 100, "lat": 49.8383, "lon": 24.0221},
]


def parse_sensor(raw: Mapping) -> SensorConfig:
    for field in ("sensor_id", "sensor_type", "interval_ms"):
        if field not in raw:
            raise ConfigError(f"у датчика немає поля {field}")
    sensor_id = str(raw["sensor_id"]).strip()
    if not sensor_id:
        raise ConfigError("sensor_id не може бути порожнім")
    sensor_type = raw["sensor_type"]
    if sensor_type not in SENSOR_TYPES:
        raise ConfigError(f"{sensor_id}: тип {sensor_type!r} не підтримується, дозволено {', '.join(SENSOR_TYPES)}")
    try:
        interval_ms = int(raw["interval_ms"])
    except (TypeError, ValueError):
        raise ConfigError(f"{sensor_id}: interval_ms має бути цілим числом")
    low, high = interval_bounds(sensor_type)
    if not low <= interval_ms <= high:
        raise ConfigError(f"{sensor_id}: interval_ms={interval_ms} поза діапазоном {low}-{high}")
    try:
        lat = float(raw.get("lat", 0.0))
        lon = float(raw.get("lon", 0.0))
    except (TypeError, ValueError):
        raise ConfigError(f"{sensor_id}: lat і lon мають бути числами")
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ConfigError(f"{sensor_id}: координати поза допустимим діапазоном")
    unit = str(raw.get("unit") or DEFAULT_UNITS[sensor_type])
    return SensorConfig(sensor_id, sensor_type, interval_ms, unit, lat, lon)


def load_config(path: Optional[str] = None, env: Optional[Mapping[str, str]] = None) -> Config:
    env = os.environ if env is None else env
    path = path or env.get("EMULATOR_CONFIG")
    raw: dict = {}
    if path:
        try:
            with open(path, encoding="utf-8") as handle:
                raw = json.load(handle)
        except FileNotFoundError:
            raise ConfigError(f"файл конфігурації {path} не знайдено")
        except json.JSONDecodeError as exc:
            raise ConfigError(f"файл конфігурації {path} не є коректним JSON: {exc}")

    url = env.get("EMULATOR_URL") or raw.get("url")
    api_key = env.get("EMULATOR_API_KEY") or raw.get("api_key")
    if not url:
        raise ConfigError("не задано адресу приймача (url у файлі або EMULATOR_URL)")
    if not api_key:
        raise ConfigError("не задано ключ доступу (api_key у файлі або EMULATOR_API_KEY)")
    if not url.startswith(("http://", "https://")):
        raise ConfigError("адреса приймача має починатися з http:// або https://")

    def number(name: str, env_name: str, default: float) -> float:
        value = env.get(env_name, raw.get(name, default))
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ConfigError(f"{name} має бути числом")

    sensors_raw = raw.get("sensors") or DEFAULT_SENSORS
    sensors = tuple(parse_sensor(item) for item in sensors_raw)
    ids = [sensor.sensor_id for sensor in sensors]
    if len(ids) != len(set(ids)):
        raise ConfigError("sensor_id мають бути унікальними")

    api_url = env.get("EMULATOR_API_URL") or raw.get("api_url") or url.rsplit("/measurements", 1)[0]

    return Config(
        url=url,
        api_key=api_key,
        api_url=api_url.rstrip("/"),
        duration_s=number("duration_s", "EMULATOR_DURATION_S", 300),
        stats_interval_s=number("stats_interval_s", "EMULATOR_STATS_INTERVAL_S", 5),
        timeout_s=number("timeout_s", "EMULATOR_TIMEOUT_S", 5),
        max_in_flight=int(number("max_in_flight", "EMULATOR_MAX_IN_FLIGHT", 64)),
        sensors=sensors,
    )
