# Емулятор датчиків

Програма емулює три датчики різних типів: температуру (`C`), вологість (`%`) і освітленість (`lux`).
Кожен датчик працює у власному потоці зі своєю частотою надсилання (від 20 до 100 мс між надсиланнями)
і надсилає кожне вимірювання окремим запитом `POST` на адресу приймача з заголовком `x-api-key`.

## Формат повідомлення

```json
{
  "sensor_id": "temp-01",
  "sensor_type": "temperature",
  "value": 21.37,
  "unit": "C",
  "location": {"lat": 49.8397, "lon": 24.0297},
  "measured_at": "2026-12-14T10:15:30.123456Z"
}
```

Приймач відповідає `202`, якщо повідомлення прийнято. Будь-яка інша відповідь, помилка мережі або таймаут рахуються як помилка.

## Конфігурація

Файл JSON (приклад у `config.example.json`) і змінні середовища. Змінні мають пріоритет над файлом.

| Параметр у файлі | Змінна середовища | За замовчуванням | Зміст |
|---|---|---|---|
| `url` | `EMULATOR_URL` | немає, обов'язковий | адреса приймача (повна, разом із шляхом `/measurements`) |
| `api_key` | `EMULATOR_API_KEY` | немає, обов'язковий | ключ доступу, передається в `x-api-key` |
| `duration_s` | `EMULATOR_DURATION_S` | 300 | скільки секунд працювати |
| `stats_interval_s` | `EMULATOR_STATS_INTERVAL_S` | 5 | як часто писати лічильники в журнал |
| `timeout_s` | `EMULATOR_TIMEOUT_S` | 5 | таймаут одного запиту |
| `max_in_flight` | `EMULATOR_MAX_IN_FLIGHT` | 64 | скільки запитів може летіти одночасно |
| `sensors[]` | немає | три датчики за замовчуванням | список датчиків |

Поля датчика: `sensor_id`, `sensor_type` (`temperature`, `humidity`, `light`), `interval_ms` (20–100), `unit`, `lat`, `lon`.
Якщо `interval_ms` поза діапазоном 20–100, емулятор не запускається й повідомляє про помилку конфігурації.

Ключ краще не класти у файл, а передавати змінною `EMULATOR_API_KEY`. `config.json` у git не потрапляє.

## Журнал

Раз на `stats_interval_s` і при завершенні друкується кількість успішно надісланих повідомлень і кількість помилок, загалом і по кожному датчику:

```
18:20:21 INFO надіслано=217 помилок=0 [temp-01:102/0 hum-01:64/0 light-01:51/0]
```

Формат `датчик:надіслано/помилок`. Код завершення: `0`, якщо помилок не було, `1`, якщо були, `2`, якщо конфігурація некоректна.

## Запуск без хмари (локальний приймач)

```bash
pip install -r requirements.txt
RECEIVER_PORT=8080 RECEIVER_API_KEY=dev python -m emulator.receiver &
EMULATOR_URL=http://127.0.0.1:8080/measurements EMULATOR_API_KEY=dev python -m emulator --duration 10
```

Локальний приймач перевіряє ключ і обов'язкові поля так само, як хмарний, і відповідає `202`, `400` або `401`.

## Запуск проти хмарного приймача

```bash
export EMULATOR_URL="$(terraform -chdir=../terraform output -raw ingest_url)"
export EMULATOR_API_KEY="$(terraform -chdir=../terraform output -raw api_key)"
python -m emulator --duration 300
```

## Docker

```bash
docker build -t sensor-emulator .
docker run --rm -e EMULATOR_URL -e EMULATOR_API_KEY sensor-emulator --duration 300
```

Свій файл конфігурації можна змонтувати: `-v "$PWD/config.json:/app/config.json" -e EMULATOR_CONFIG=/app/config.json`.
Контейнер працює від непривілейованого користувача, образ зафіксований на `python:3.12-slim`, залежності встановлюються до копіювання коду, щоб працював кеш шарів.

## Тести

З каталогу `lab3`: `python -m pytest -q` (перевіряють конфігурацію, формат повідомлення і доставку на локальний приймач).
