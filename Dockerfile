FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/gistable/caddy:2.7 /usr/bin/caddy /usr/bin/caddy

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY web/ ./web/

EXPOSE 8080

ENV READWISE_API_TOKEN=""
ENV OPENAI_API_KEY=""
ENV ANKI_DECK_PREFIX="Readwise"
ENV SYNC_CRON="0 0 * * *"
ENV ANKI_CONNECT_URL="http://localhost:8765"

CMD ["sh", "-c", "caddy run --config /app/Caddyfile & python -m app.main"]
