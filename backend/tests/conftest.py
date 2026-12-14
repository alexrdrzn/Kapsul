"""Pruebas contra un PostgreSQL real (base `kapsul_test` por defecto).

Variable KAPSUL_TEST_DATABASE_URL para usar otra base.
"""

import os

os.environ["KAPSUL_DATABASE_URL"] = os.environ.get(
    "KAPSUL_TEST_DATABASE_URL", "postgresql+psycopg://postgres@localhost:5432/kapsul_test"
)

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.seed.run import run_seed  # noqa: E402
from app.services.auth import reset_failures  # noqa: E402

ADMIN = {"username": "alex", "display_name": "Alex", "password": "contraseña-segura"}


@pytest.fixture(scope="session", autouse=True)
def _schema():
    """Crea el esquema con las migraciones reales (así también se prueban)."""
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    yield


@pytest.fixture(autouse=True)
def _clean_db():
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    with SessionLocal() as db:
        run_seed(db)
    reset_failures()
    yield


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def admin_client(client: TestClient) -> TestClient:
    r = client.post("/api/auth/setup", json=ADMIN)
    assert r.status_code == 201, r.text
    return client


def role_id(client: TestClient, name: str) -> int:
    roles = client.get("/api/roles").json()
    return next(r["id"] for r in roles if r["name"] == name)
