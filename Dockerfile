# ---------- stage 1: сборка Mini App ----------
FROM node:20-slim AS webapp
WORKDIR /webapp
COPY webapp/package.json webapp/package-lock.json ./
RUN npm ci
COPY webapp/ ./
RUN npm run build

# ---------- stage 2: бот + API ----------
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# Собранный фронт из stage 1 — FastAPI отдаёт его как статику.
COPY --from=webapp /webapp/dist ./webapp/dist

# Непривилегированный пользователь: контейнер не работает от root. Папки data/logs
# должны принадлежать ему (БД и логи пишутся в рантайме).
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data /app/logs \
    && chown -R appuser:appuser /app/data /app/logs
USER appuser

EXPOSE 8080

CMD ["python", "bot.py"]
