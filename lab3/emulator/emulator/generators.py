import math
import random
import struct
import time
import zlib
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


def make_png(rng: random.Random, width: int = 320, height: int = 240) -> bytes:
    shift = rng.randint(0, 255)
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            noise = rng.randint(0, 24)
            rows += bytes(((x + shift) % 256, (y * 255 // height + noise) % 256, (x + y + shift) % 256))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(rows), 6))
        + chunk(b"IEND", b"")
    )


class CameraGenerator:
    def __init__(self, rng: random.Random):
        self.rng = rng

    def next(self) -> float:
        return float(len(make_png(self.rng)))


GENERATORS = {
    "temperature": TemperatureGenerator,
    "humidity": HumidityGenerator,
    "light": LightGenerator,
    "camera": CameraGenerator,
}


def make_generator(sensor_type: str, rng: random.Random) -> Callable[[], float]:
    return GENERATORS[sensor_type](rng).next
