from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class Rule:
    canonical_unit: str
    min_value: float
    max_value: float
    max_delta: Optional[float]


RULES = {
    "temperature": Rule("C", -60.0, 60.0, 5.0),
    "humidity": Rule("%", 0.0, 100.0, 25.0),
    "light": Rule("lux", 0.0, 100000.0, 20000.0),
    "camera": Rule("bytes", 0.0, 1048576.0, None),
}

UNIT_ALIASES = {
    "temperature": {"c": "C", "°c": "C", "celsius": "C", "f": "F", "°f": "F", "k": "K"},
    "humidity": {"%": "%", "percent": "%", "pct": "%", "fraction": "fraction"},
    "light": {"lux": "lux", "lx": "lux", "klx": "klx"},
    "camera": {"bytes": "bytes", "b": "bytes"},
}


def normalize(sensor_type: str, value: float, unit: str) -> Tuple[float, str, Optional[str]]:
    rule = RULES[sensor_type]
    key = UNIT_ALIASES[sensor_type].get(unit.strip().lower())
    if key is None:
        return value, unit, f"невідома одиниця виміру {unit!r} для {sensor_type}"
    if sensor_type == "temperature":
        if key == "F":
            return round((value - 32) * 5 / 9, 4), rule.canonical_unit, None
        if key == "K":
            return round(value - 273.15, 4), rule.canonical_unit, None
    if sensor_type == "humidity" and key == "fraction":
        return round(value * 100, 4), rule.canonical_unit, None
    if sensor_type == "light" and key == "klx":
        return round(value * 1000, 4), rule.canonical_unit, None
    return value, rule.canonical_unit, None


def evaluate(sensor_type: str, value: float, previous: Optional[float], unit_problem: Optional[str] = None):
    rule = RULES[sensor_type]
    reasons = []
    if unit_problem:
        reasons.append(unit_problem)
    else:
        if value < rule.min_value or value > rule.max_value:
            reasons.append(f"значення {value} поза допустимим діапазоном [{rule.min_value}; {rule.max_value}]")
    delta = None
    if previous is not None:
        delta = round(value - previous, 4)
        if rule.max_delta is not None and abs(delta) > rule.max_delta:
            reasons.append(f"різке відхилення від попереднього вимірювання: {delta:+}")
    return delta, bool(reasons), "; ".join(reasons) or None
