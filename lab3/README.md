# Лаба 3. IoT-конвеєр на serverless

Емулятор датчиків шле вимірювання на публічний HTTP-приймач. Приймач кладе їх у чергу, функції забирають повідомлення з черги, обробляють за типом датчика й пишуть у PostgreSQL (і сирі дані в DynamoDB). Історію читає функція за тим самим шлюзом.

```
емулятор ─> API Gateway ─> Lambda ingest ─> SQS ─> Lambda processor ─> RDS PostgreSQL
                                             └─> DLQ                └─> DynamoDB
клієнт ───> API Gateway ─> Lambda history ──────────────────────────> RDS / DynamoDB
камера ───> API Gateway ─> Lambda upload ─> presigned POST ─> S3
```

Докладно: [ARCHITECTURE](docs/ARCHITECTURE.md), [INGEST](docs/INGEST.md), [PROCESSING](docs/PROCESSING.md), [DATA](docs/DATA.md); бонуси: [DLQ](docs/DLQ.md), [NOSQL](docs/NOSQL.md), [BLOB](docs/BLOB.md).

## Адреса приймача

Публічна адреса з'являється після розгортання й змінюється при кожному `apply`:

```bash
terraform -chdir=terraform output ingest_url
terraform -chdir=terraform output -raw api_key
```

Запит без правильного `x-api-key` отримує 401.

## Структура

```
emulator/    емулятор датчиків (Python, Dockerfile, README)
functions/   код Lambda: ingest, processor, history, upload, migrate, common
terraform/   уся інфраструктура
docs/        документація
scripts/     build.sh, demo.sh, demo-dlq.sh, verify-clean.sh
tests/       автотести (pytest)
```

## Розгортання

```bash
scripts/build.sh
cd terraform
terraform init
terraform apply
```

`build.sh` збирає архіви функцій (залежність `pg8000` кладеться в архів). RDS піднімається ~5–8 хвилин. Таблицю створює функція `migrate` у складі `apply`.

## Запуск емулятора

Локально:

```bash
cd emulator
EMULATOR_URL="$(terraform -chdir=../terraform output -raw ingest_url)" \
EMULATOR_API_KEY="$(terraform -chdir=../terraform output -raw api_key)" \
python -m emulator --duration 60
```

У контейнері:

```bash
docker build -t iot-emulator emulator
docker run --rm -e EMULATOR_URL=... -e EMULATOR_API_KEY=... iot-emulator
```

Усе разом (емулятор, очікування черги, історія): `scripts/demo.sh 30`.

## Історія

```bash
curl -H "x-api-key: $KEY" "$API/sensors/temp-01/history?from=2026-12-14T10:00:00Z&limit=10"
curl -H "x-api-key: $KEY" "$API/sensors/temp-01/history?source=dynamodb&limit=10"
```

## Тести

```bash
python -m pytest -q
```

Тести функцій працюють без AWS (moto), інтеграційні запускають справжній PostgreSQL 16 у Docker і пропускаються, якщо Docker недоступний.

## Бонуси

- DLQ: після 3 невдалих спроб повідомлення потрапляє в окрему чергу; `scripts/demo-dlq.sh`
- DynamoDB: сирі дані, історія з `?source=dynamodb`
- S3: датчик-камера, завантаження через presigned POST, у історії `image_url`

## Видалення

```bash
cd terraform && terraform destroy
../scripts/verify-clean.sh
```

База — найдорожчий ресурс (~$0.02/год), тому після демонстрації інфраструктуру знищують.
