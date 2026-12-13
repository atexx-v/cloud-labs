import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FUNCTIONS = ROOT / "functions"
if str(FUNCTIONS) not in sys.path:
    sys.path.insert(0, str(FUNCTIONS))

os.environ.setdefault("AWS_DEFAULT_REGION", "eu-central-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")


def load_handler(name):
    path = FUNCTIONS / name / "handler.py"
    spec = importlib.util.spec_from_file_location(f"handler_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def loader():
    return load_handler


def sample_measurement(**overrides):
    body = {
        "sensor_id": "temp-01",
        "sensor_type": "temperature",
        "value": 21.5,
        "unit": "C",
        "location": {"lat": 49.84, "lon": 24.03},
        "measured_at": "2026-12-14T10:15:30.123456Z",
    }
    body.update(overrides)
    return body
