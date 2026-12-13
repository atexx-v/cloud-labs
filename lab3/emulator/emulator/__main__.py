import argparse
import dataclasses
import logging
import signal
import sys
import threading

from .config import ConfigError, load_config
from .runner import run


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="emulator", description="Емулятор IoT-датчиків")
    parser.add_argument("--config", help="шлях до JSON-конфігурації (або змінна EMULATOR_CONFIG)")
    parser.add_argument("--duration", type=float, help="тривалість у секундах (перекриває конфігурацію)")
    parser.add_argument("--verbose", action="store_true", help="показувати деталі кожної помилки")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        logging.error("помилка конфігурації: %s", exc)
        return 2
    if args.duration is not None:
        config = dataclasses.replace(config, duration_s=args.duration)

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    stats = run(config, stop)
    _, errors = stats.totals()
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
