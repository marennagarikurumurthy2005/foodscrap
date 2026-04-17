FROM node:22-alpine AS frontend-builder

WORKDIR /app/frontend/recipe
COPY frontend/recipe/package*.json ./
RUN npm ci
COPY frontend/recipe/ ./
RUN npm run build

FROM python:3.13-slim AS app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/recipe/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

COPY backend/recipe /app/backend/recipe
COPY prompts /app/prompts
COPY .env.example /app/.env.example
COPY docker/entrypoint.sh /app/docker/entrypoint.sh
COPY --from=frontend-builder /app/frontend/recipe/dist /app/frontend/recipe/dist

RUN chmod +x /app/docker/entrypoint.sh

WORKDIR /app/backend/recipe

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import sys, urllib.request; sys.exit(0) if urllib.request.urlopen('http://127.0.0.1:8000/api/health/', timeout=3).status == 200 else sys.exit(1)"

ENTRYPOINT ["/app/docker/entrypoint.sh"]
