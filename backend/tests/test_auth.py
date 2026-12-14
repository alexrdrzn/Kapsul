from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import ADMIN


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_setup_creates_first_admin_once(client):
    assert client.get("/api/auth/setup").json() == {"needs_setup": True}

    r = client.post("/api/auth/setup", json=ADMIN)
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["role"]["name"] == "admin"
    assert "user.manage" in body["user"]["permissions"]
    assert body["token"]

    assert client.get("/api/auth/setup").json() == {"needs_setup": False}
    again = client.post("/api/auth/setup", json={**ADMIN, "username": "otro"})
    assert again.status_code == 409


def test_login_cookie_and_bearer(admin_client):
    # Cookie (web)
    admin_client.post("/api/auth/logout")
    assert admin_client.get("/api/auth/me").status_code == 401

    r = admin_client.post(
        "/api/auth/login", json={"username": "ALEX", "password": ADMIN["password"]}
    )
    assert r.status_code == 200
    assert admin_client.get("/api/auth/me").json()["username"] == "alex"

    # Bearer (apps), sin cookies
    bare = TestClient(app)
    token = r.json()["token"]
    me = bare.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200


def test_wrong_password_and_lockout(admin_client):
    admin_client.post("/api/auth/logout")
    for _ in range(5):
        r = admin_client.post("/api/auth/login", json={"username": "alex", "password": "mala"})
        assert r.status_code == 401
    r = admin_client.post(
        "/api/auth/login", json={"username": "alex", "password": ADMIN["password"]}
    )
    assert r.status_code == 429


def test_logout_revokes_token(admin_client):
    token = admin_client.post(
        "/api/auth/login", json={"username": "alex", "password": ADMIN["password"]}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    bare = TestClient(app)
    assert bare.post("/api/auth/logout", headers=headers).status_code == 204
    assert bare.get("/api/auth/me", headers=headers).status_code == 401


def test_change_password_closes_other_sessions(admin_client):
    other = TestClient(app)
    other.post("/api/auth/login", json={"username": "alex", "password": ADMIN["password"]})
    assert other.get("/api/auth/me").status_code == 200

    r = admin_client.post(
        "/api/auth/change-password",
        json={"current_password": ADMIN["password"], "new_password": "nueva-contraseña"},
    )
    assert r.status_code == 204
    assert admin_client.get("/api/auth/me").status_code == 200  # la sesión actual sigue
    assert other.get("/api/auth/me").status_code == 401

    bad = admin_client.post(
        "/api/auth/change-password",
        json={"current_password": "incorrecta", "new_password": "otra-contraseña"},
    )
    assert bad.status_code == 400
