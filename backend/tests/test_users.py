from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import role_id


def _login(username: str, password: str) -> TestClient:
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": username, "password": password}).is_success
    return c


def test_create_user_and_permissions_by_role(admin_client):
    r = admin_client.post(
        "/api/users",
        json={
            "username": "ayudante",
            "display_name": "Ayudante",
            "password": "contraseña-ayudante",
            "role_id": role_id(admin_client, "operador"),
        },
    )
    assert r.status_code == 201, r.text

    helper = _login("ayudante", "contraseña-ayudante")
    perms = helper.get("/api/auth/me").json()["permissions"]
    assert "stock.consume" in perms
    assert "catalog.edit" not in perms
    # Un operador puede ver el catálogo, pero no administrar usuarios.
    assert helper.get("/api/categories").status_code == 200
    assert helper.get("/api/users").status_code == 403


def test_duplicate_username(admin_client):
    body = {
        "username": "alex",
        "display_name": "x",
        "password": "contraseña-larga",
        "role_id": role_id(admin_client, "lector"),
    }
    assert admin_client.post("/api/users", json=body).status_code == 409


def test_cannot_lock_out_last_admin(admin_client):
    me = admin_client.get("/api/auth/me").json()
    # No puede desactivarse a sí mismo
    r = admin_client.patch(f"/api/users/{me['id']}", json={"is_active": False})
    assert r.status_code == 400
    # Ni quitarse el rol de admin siendo el único
    r = admin_client.patch(
        f"/api/users/{me['id']}", json={"role_id": role_id(admin_client, "lector")}
    )
    assert r.status_code == 400
    assert admin_client.get("/api/auth/me").json()["role"]["name"] == "admin"


def test_deactivated_user_loses_access(admin_client):
    created = admin_client.post(
        "/api/users",
        json={
            "username": "temporal",
            "display_name": "Temporal",
            "password": "contraseña-temp",
            "role_id": role_id(admin_client, "lector"),
        },
    ).json()
    temp = _login("temporal", "contraseña-temp")
    admin_client.patch(f"/api/users/{created['id']}", json={"is_active": False})
    assert temp.get("/api/auth/me").status_code == 401
    r = temp.post("/api/auth/login", json={"username": "temporal", "password": "contraseña-temp"})
    assert r.status_code == 401


def test_custom_roles(admin_client):
    r = admin_client.post(
        "/api/roles",
        json={"name": "inventario", "permissions": ["catalog.view", "stock.adjust"]},
    )
    assert r.status_code == 201
    rid = r.json()["id"]

    bad = admin_client.post("/api/roles", json={"name": "malo", "permissions": ["nada.raro"]})
    assert bad.status_code == 400

    assert admin_client.delete(f"/api/roles/{role_id(admin_client, 'lector')}").status_code == 400
    admin_id = role_id(admin_client, "admin")
    assert admin_client.patch(f"/api/roles/{admin_id}", json={"permissions": []}).status_code == 400
    assert admin_client.delete(f"/api/roles/{rid}").status_code == 204


def test_permissions_list(admin_client):
    perms = admin_client.get("/api/permissions").json()
    assert {"code": "stock.consume", "label": "Consumir y devolver piezas"} in perms
