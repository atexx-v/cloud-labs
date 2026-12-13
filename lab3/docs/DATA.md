# Дані

## Таблиця `measurements` (PostgreSQL)

Одна таблиця для всіх типів, тип — колонка `sensor_type`. Схема: `functions/common/schema.sql`; створюється функцією `migrate` під час `terraform apply`.

| Колонка | Тип | Зміст |
|---|---|---|
| sensor_id | text | ідентифікатор датчика |
| measured_at | timestamptz | час вимірювання (UTC) |
| sensor_type | text | тип |
| raw_value, raw_unit | double precision, text | як надіслав датчик |
| value, unit | double precision, text | після нормалізації |
| lat, lon | double precision | положення |
| delta | double precision | різниця з попереднім вимірюванням цього датчика |
| is_anomaly, anomaly_reason | boolean, text | результат правил |
| object_key | text | файл у S3 (камера) |
| message_id, received_at, processed_at | text, timestamptz | службові: черга, час прийому, час запису |

Первинний ключ `(sensor_id, measured_at)` одночасно задає ідемпотентність і індекс для діапазонних запитів. Додатковий індекс `(sensor_type, measured_at DESC)` для вибірок за типом.

## Одна таблиця чи по таблиці на тип

Спільні поля однакові в усіх типів, а запити «усі аномалії» чи «усе за годину» не повинні об'єднувати три таблиці. Колонки, потрібні лише одному типу (`object_key`), — nullable. Окремі таблиці мали б сенс, якби типи сильно відрізнялися за схемою або обсягом.

## Історія

```
GET /sensors/{sensor_id}/history?from=<ISO UTC>&to=<ISO UTC>&limit=<1..1000>
x-api-key: <ключ>
```

Відповідь 200 — масив від нового до старого (`ORDER BY measured_at DESC`). `limit` за замовчуванням 100. Некоректні `from`, `to`, `limit`, `from` пізніше за `to` — 400. Усі значення передаються параметрами запиту, не підстановкою в текст SQL, тому ін'єкція через `sensor_id` неможлива (перевірено тестом).

Запит із фільтром за датчиком і часом іде по первинному ключу: `Index Scan Backward` без сортування.

## Чому ключ саме такий

Запит історії завжди «один датчик, діапазон часу, найновіші першими». Ключ `(sensor_id, measured_at)` лежить у індексі впорядковано, тож база читає потрібний шматок і зупиняється на `limit`.
