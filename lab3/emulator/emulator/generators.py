import math
import random
import time
from typing import Callable


class TemperatureGenerator:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.value = 21.0

    def next(self) -> float:
        self.value += self.rng.gauss(0, 0.15)
        self.value = min(max(self.value, 15.0), 30.0)
        if self.rng.random() < 0.002:
            return round(self.value + self.rng.choice((-1, 1)) * self.rng.uniform(25, 40), 2)
        return round(self.value, 2)


class HumidityGenerator:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.value = 50.0

    def next(self) -> float:
        self.value += self.rng.gauss(0, 0.4)
        self.value = min(max(self.value, 30.0), 70.0)
        if self.rng.random() < 0.002:
            return round(self.rng.choice((-5.0, 108.0)), 2)
        return round(self.value, 2)


class LightGenerator:
    def __init__(self, rng: random.Random):
        self.rng = rng

    def next(self) -> float:
        phase = (time.time() % 600) / 600 * 2 * math.pi
        base = 500 + 450 * math.sin(phase)
        value = max(base + self.rng.gauss(0, 15), 0.0)
        if self.rng.random() < 0.002:
            return round(value + self.rng.uniform(100000, 150000), 2)
        return round(value, 2)


GENERATORS = {
    "temperature": TemperatureGenerator,
    "humidity": HumidityGenerator,
    "light": LightGenerator,
}


def make_generator(sensor_type: str, rng: random.Random) -> Callable[[], float]:
    return GENERATORS[sensor_type](rng).next
