# --- 1. Frontend -------------------------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /app
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# --- 2. Backend + frontend compilado ------------------------------------------
FROM python:3.12-slim AS app
# DejaVu: fuente con Ω y µ para las etiquetas PDF.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "uv>=0.9,<1"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" KAPSUL_STORAGE_DIR=/data/files
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend/ ./
COPY --from=frontend /app/dist ./static
RUN useradd --system --uid 1000 kapsul && mkdir -p /data/files && chown -R kapsul /data
USER kapsul
EXPOSE 8000
CMD ["./entrypoint.sh"]
