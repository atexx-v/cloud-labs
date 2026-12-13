from common.rules import evaluate, normalize


def test_celsius_is_kept():
    assert normalize("temperature", 21.5, "C") == (21.5, "C", None)


def test_fahrenheit_is_converted():
    value, unit, problem = normalize("temperature", 212.0, "F")
    assert (value, unit, problem) == (100.0, "C", None)


def test_kelvin_is_converted():
    value, unit, _ = normalize("temperature", 273.15, "K")
    assert (value, unit) == (0.0, "C")


def test_humidity_fraction_becomes_percent():
    assert normalize("humidity", 0.45, "fraction")[:2] == (45.0, "%")


def test_kilolux_becomes_lux():
    assert normalize("light", 1.5, "klx")[:2] == (1500.0, "lux")


def test_unknown_unit_is_reported_and_value_kept():
    value, unit, problem = normalize("temperature", 5.0, "rankine")
    assert value == 5.0 and unit == "rankine" and problem


def test_value_in_range_is_not_anomaly():
    delta, anomaly, reason = evaluate("temperature", 21.0, None)
    assert (delta, anomaly, reason) == (None, False, None)


def test_value_out_of_range_is_anomaly():
    _, anomaly, reason = evaluate("humidity", 108.0, 50.0)
    assert anomaly and "діапазон" in reason


def test_negative_light_is_anomaly():
    assert evaluate("light", -3.0, None)[1]


def test_sharp_delta_is_anomaly():
    delta, anomaly, reason = evaluate("temperature", 30.0, 21.0)
    assert delta == 9.0 and anomaly and "відхилення" in reason


def test_small_delta_is_fine():
    delta, anomaly, _ = evaluate("temperature", 21.4, 21.0)
    assert delta == 0.4 and not anomaly


def test_unit_problem_marks_anomaly():
    _, anomaly, reason = evaluate("light", 10.0, None, "невідома одиниця")
    assert anomaly and reason == "невідома одиниця"


def test_camera_has_no_delta_rule():
    assert evaluate("camera", 5000, 100)[1] is False
    assert evaluate("camera", 2_000_000, None)[1] is True
