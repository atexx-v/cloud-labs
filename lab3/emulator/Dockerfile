FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

RUN useradd --create-home --uid 10001 emulator

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY emulator ./emulator

USER emulator

ENTRYPOINT ["python", "-m", "emulator"]
