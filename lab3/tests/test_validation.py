from common.validation import parse_utc, validate_measurement
from conftest import sample_measurement


def test_valid_measurement_passes():
    clean, errors = validate_measurement(sample_measurement())
    assert errors == []
    assert clean["sensor_id"] == "temp-01"


def test_extra_fields_are_dropped():
    clean, errors = validate_measurement(sample_measurement(secret="x"))
    assert errors == []
    assert "secret" not in clean


def test_missing_fields_are_all_reported():
    clean, errors = validate_measurement({})
    assert clean is None
    assert len(errors) >= 5


def test_unknown_sensor_type():
    _, errors = validate_measurement(sample_measurement(sensor_type="pressure"))
    assert any("sensor_type" in item for item in errors)


def test_value_must_be_number_not_string_or_bool():
    assert validate_measurement(sample_measurement(value="21"))[1]
    assert validate_measurement(sample_measurement(value=True))[1]
    assert validate_measurement(sample_measurement(value=float("nan")))[1]


def test_location_ranges():
    assert validate_measurement(sample_measurement(location={"lat": 91, "lon": 0}))[1]
    assert validate_measurement(sample_measurement(location={"lat": 0, "lon": 181}))[1]
    assert validate_measurement(sample_measurement(location={"lat": 0}))[1]


def test_measured_at_requires_utc():
    assert validate_measurement(sample_measurement(measured_at="2026-12-14T10:15:30"))[1]
    assert validate_measurement(sample_measurement(measured_at="2026-12-14T10:15:30+02:00"))[1]
    assert validate_measurement(sample_measurement(measured_at="вчора"))[1]
    assert validate_measurement(sample_measurement(measured_at="2026-12-14T10:15:30+00:00"))[0]


def test_camera_requires_object_key():
    assert validate_measurement(sample_measurement(sensor_type="camera", unit="bytes", value=1000))[1]
    clean, errors = validate_measurement(sample_measurement(sensor_type="camera", unit="bytes", value=1000, object_key="a/b.png"))
    assert errors == []
    assert clean["object_key"] == "a/b.png"


def test_object_key_rejected_for_other_types():
    assert validate_measurement(sample_measurement(object_key="x"))[1]


def test_parse_utc_returns_aware_datetime():
    assert parse_utc("2026-12-14T10:15:30.5Z").tzinfo is not None
    assert parse_utc(None) is None
