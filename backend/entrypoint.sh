#!/bin/sh
# Aplica migraciones, siembra datos iniciales y arranca el servidor.
set -e
alembic upgrade head
python -m app.cli seed
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
