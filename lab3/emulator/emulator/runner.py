import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable, Dict, Optional

import requests

from .config import Config, SensorConfig
from .generators import make_generator, make_png

log = logging.getLogger("emulator")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def build_payload(sensor: SensorConfig, value: float) -> dict:
    return {
        "sensor_id": sensor.sensor_id,
        "sensor_type": sensor.sensor_type,
        "value": value,
        "unit": sensor.unit,
        "location": {"lat": sensor.lat, "lon": sensor.lon},
        "measured_at": utc_now_iso(),
    }


class Stats:
    def __init__(self, sensor_ids):
        self._lock = threading.Lock()
        self._sent: Dict[str, int] = {sensor_id: 0 for sensor_id in sensor_ids}
        self._errors: Dict[str, int] = {sensor_id: 0 for sensor_id in sensor_ids}

    def record(self, sensor_id: str, ok: bool) -> None:
        with self._lock:
            if ok:
                self._sent[sensor_id] += 1
            else:
                self._errors[sensor_id] += 1

    def snapshot(self):
        with self._lock:
            return dict(self._sent), dict(self._errors)

    def totals(self):
        sent, errors = self.snapshot()
        return sum(sent.values()), sum(errors.values())

    def line(self) -> str:
        sent, errors = self.snapshot()
        parts = " ".join(f"{sid}:{sent[sid]}/{errors[sid]}" for sid in sent)
        return f"надіслано={sum(sent.values())} помилок={sum(errors.values())} [{parts}]"


class Sender:
    def __init__(self, config: Config, stats: Stats, session_factory: Callable[[], requests.Session] = requests.Session):
        self.config = config
        self.stats = stats
        self.session_factory = session_factory
        self.local = threading.local()
        self.slots = threading.BoundedSemaphore(config.max_in_flight)

    def session(self) -> requests.Session:
        session = getattr(self.local, "session", None)
        if session is None:
            session = self.session_factory()
            self.local.session = session
        return session

    def submit(self, executor: ThreadPoolExecutor, sensor_id: str, payload: dict) -> None:
        if not self.slots.acquire(blocking=False):
            self.stats.record(sensor_id, False)
            return
        executor.submit(self.send, sensor_id, payload)

    def send(self, sensor_id: str, payload: dict) -> None:
        ok = False
        try:
            response = self.session().post(
                self.config.url,
                json=payload,
                headers={"x-api-key": self.config.api_key},
                timeout=self.config.timeout_s,
            )
            ok = response.status_code == 202
            if not ok:
                log.debug("%s: відповідь %s %s", sensor_id, response.status_code, response.text[:200])
        except requests.RequestException as exc:
            log.debug("%s: помилка запиту %s", sensor_id, exc)
        finally:
            self.slots.release()
            self.stats.record(sensor_id, ok)


def camera_cycle(sensor: SensorConfig, sender: Sender, rng: random.Random) -> None:
    config = sender.config
    session = sender.session()
    ok = False
    try:
        image = make_png(rng)
        response = session.post(
            f"{config.api_url}/sensors/{sensor.sensor_id}/upload-url",
            json={"content_type": "image/png"},
            headers={"x-api-key": config.api_key},
            timeout=config.timeout_s,
        )
        if response.status_code != 200:
            log.debug("%s: upload-url %s %s", sensor.sensor_id, response.status_code, response.text[:200])
            return
        grant = response.json()
        uploaded = session.post(
            grant["url"],
            data=grant["fields"],
            files={"file": (grant["object_key"], image, "image/png")},
            timeout=config.timeout_s * 3,
        )
        if uploaded.status_code not in (200, 201, 204):
            log.debug("%s: завантаження %s %s", sensor.sensor_id, uploaded.status_code, uploaded.text[:200])
            return
        payload = build_payload(sensor, float(len(image)))
        payload["object_key"] = grant["object_key"]
        sent = session.post(config.url, json=payload, headers={"x-api-key": config.api_key}, timeout=config.timeout_s)
        ok = sent.status_code == 202
        if not ok:
            log.debug("%s: відповідь %s %s", sensor.sensor_id, sent.status_code, sent.text[:200])
    except (requests.RequestException, KeyError, ValueError) as exc:
        log.debug("%s: помилка циклу камери %s", sensor.sensor_id, exc)
    finally:
        sender.stats.record(sensor.sensor_id, ok)


def camera_loop(sensor: SensorConfig, sender: Sender, stop: threading.Event, seed: Optional[int]) -> None:
    rng = random.Random(seed)
    interval = sensor.interval_ms / 1000
    next_at = time.monotonic()
    while not stop.is_set():
        camera_cycle(sensor, sender, rng)
        next_at += interval
        delay = next_at - time.monotonic()
        if delay > 0:
            stop.wait(delay)
        else:
            next_at = time.monotonic()


def sensor_loop(sensor: SensorConfig, sender: Sender, executor: ThreadPoolExecutor, stop: threading.Event, seed: Optional[int]) -> None:
    if sensor.sensor_type == "camera":
        camera_loop(sensor, sender, stop, seed)
        return
    generator = make_generator(sensor.sensor_type, random.Random(seed))
    interval = sensor.interval_ms / 1000
    next_at = time.monotonic()
    while not stop.is_set():
        sender.submit(executor, sensor.sensor_id, build_payload(sensor, generator()))
        next_at += interval
        delay = next_at - time.monotonic()
        if delay > 0:
            stop.wait(delay)
        else:
            next_at = time.monotonic()


def run(config: Config, stop: Optional[threading.Event] = None, seed: Optional[int] = None,
        session_factory: Callable[[], requests.Session] = requests.Session) -> Stats:
    stop = stop or threading.Event()
    stats = Stats([sensor.sensor_id for sensor in config.sensors])
    sender = Sender(config, stats, session_factory)
    workers = max(config.max_in_flight, 4)
    started = time.monotonic()
    log.info("старт: %d датчиків, адреса %s, тривалість %.0f с", len(config.sensors), config.url, config.duration_s)

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="send") as executor:
        threads = [
            threading.Thread(
                target=sensor_loop,
                args=(sensor, sender, executor, stop, None if seed is None else seed + index),
                name=sensor.sensor_id,
                daemon=True,
            )
            for index, sensor in enumerate(config.sensors)
        ]
        for thread in threads:
            thread.start()
        next_report = started + config.stats_interval_s
        while not stop.is_set():
            now = time.monotonic()
            if now - started >= config.duration_s:
                stop.set()
                break
            if now >= next_report:
                log.info(stats.line())
                next_report += config.stats_interval_s
            stop.wait(0.2)
        for thread in threads:
            thread.join()

    sent, errors = stats.totals()
    log.info("завершено за %.1f с: надіслано=%d помилок=%d", time.monotonic() - started, sent, errors)
    return stats
