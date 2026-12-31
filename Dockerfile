# syntax=docker/dockerfile:1
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npx vite build --outDir /web/dist --emptyOutDir

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app
COPY --from=web /web/dist ./app/static/dist
COPY data/appetite_guide.yaml data/policy_system.json ./data/
COPY data/inbox ./data/inbox
COPY data/precomputed ./data/precomputed
RUN useradd --create-home --uid 1000 appuser && mkdir -p /data && chown appuser /data
USER appuser

ENV PATH="/app/.venv/bin:$PATH" DATABASE_PATH=/data/tarnfield.sqlite UPLOADS_DIR=/data/uploads PORT=8080 SECURE_COOKIES=true
EXPOSE 8080
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
