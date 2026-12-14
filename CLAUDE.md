# Kapsul — notas para el asistente

- Interfaz, mensajes de error de la API, comentarios y documentación: **en español**.
  Identificadores de código en inglés.
- Usuario principal con **deuteranopia**: nunca uses solo el color para transmitir
  información; acompaña siempre con letra, forma, ícono, textura o texto.
- Diseño y decisiones: `docs/PLAN.md`. Mantenerlo al día si algo cambia.
- Backend (`backend/`): FastAPI + SQLAlchemy 2 síncrono + Alembic + PostgreSQL.
  - Tras cambiar modelos: `uv run alembic revision --autogenerate -m "..."` y revisar.
  - Tras cambiar rutas/esquemas: `uv run python -m app.export_openapi` y en
    `frontend/` `pnpm gen:api`. CI falla si no están al día.
  - Pruebas: `uv run pytest` (PostgreSQL real, base `kapsul_test`).
  - Lint: `uv run ruff check . && uv run ruff format --check .`
- El stock nunca se edita directamente: solo mediante movimientos (`movements`),
  actualizando `lots.quantity` en la misma transacción.
- Frontend (`frontend/`): React + Vite + TS + Tailwind v4. TypeScript fijado en 5.9
  (openapi-typescript no soporta TS 7). `pnpm build` comprueba tipos.
