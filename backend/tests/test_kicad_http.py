"""Biblioteca HTTP de KiCad y tokens de API."""

from tests.conftest import category_id, intake, make_part, package_id


def _token(client) -> str:
    r = client.post("/api/api-tokens", json={"name": "KiCad del taller"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["token"].startswith("kps_")
    assert body["prefix"] == body["token"][:10]
    return body["token"]


def test_tokens_solo_lectura(admin_client):
    token = _token(admin_client)
    anon = admin_client.__class__(admin_client.app)
    headers = {"Authorization": f"Token {token}"}
    assert anon.get("/api/parts", headers=headers).status_code == 200
    # También como Bearer (para otras integraciones).
    assert anon.get("/api/parts", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    r = anon.post("/api/locations", json={"name": "X"}, headers=headers)
    assert r.status_code == 403
    assert "solo permiten consultar" in r.json()["detail"]
    assert anon.get("/api/parts", headers={"Authorization": "Token kps_falso"}).status_code == 401

    tokens = admin_client.get("/api/api-tokens").json()
    assert tokens[0]["name"] == "KiCad del taller"
    assert tokens[0]["last_used_at"] is not None
    assert "token" not in tokens[0]

    assert admin_client.delete(f"/api/api-tokens/{tokens[0]['id']}").status_code == 204
    assert anon.get("/api/parts", headers=headers).status_code == 401


def test_token_de_usuario_desactivado(admin_client):
    token = _token(admin_client)
    me = admin_client.get("/api/auth/me").json()
    # Otro admin desactiva al primero.
    other = admin_client.post(
        "/api/users",
        json={
            "username": "otro",
            "display_name": "Otro",
            "password": "contraseña-segura",
            "role_id": me["role"]["id"],
        },
    )
    assert other.status_code == 201, other.text
    second = admin_client.__class__(admin_client.app)
    second.post("/api/auth/login", json={"username": "otro", "password": "contraseña-segura"})
    assert second.patch(f"/api/users/{me['id']}", json={"is_active": False}).status_code == 200
    anon = admin_client.__class__(admin_client.app)
    assert anon.get("/api/parts", headers={"Authorization": f"Token {token}"}).status_code == 401


def test_biblioteca_http_flujo_kicad(admin_client):
    token = _token(admin_client)
    kicad = admin_client.__class__(admin_client.app)
    kicad.headers["Authorization"] = f"Token {token}"

    r10k = make_part(admin_client, mpn="RC0805FR-0710KL", description="Resistencia 1% 1/8 W")
    intake(admin_client, r10k["id"], 50)
    make_part(
        admin_client,
        name="Capacitor 100n",
        category_id=category_id(admin_client, "Capacitores"),
        package_id=package_id(admin_client, "0805"),
        params={"capacitance": "100n", "voltage": "50"},
    )

    assert kicad.get("/api/kicad/v1/").json() == {"categories": "", "parts": ""}

    cats = kicad.get("/api/kicad/v1/categories.json").json()
    names = [c["name"] for c in cats]
    assert "Resistencias" in names
    assert "Capacitores" in names
    res_id = next(c["id"] for c in cats if c["name"] == "Resistencias")
    assert isinstance(res_id, str)

    parts = kicad.get(f"/api/kicad/v1/parts/category/{res_id}.json").json()
    assert parts == [
        {
            "id": str(r10k["id"]),
            "name": "10k 0805 (P-000001)",
            "description": "[50 pzas en stock] Resistencia 1% 1/8 W",
        }
    ]

    detail = kicad.get(f"/api/kicad/v1/parts/{r10k['id']}.json").json()
    assert detail["symbolIdStr"] == "Device:R"
    assert detail["exclude_from_bom"] == "False"
    fields = detail["fields"]
    assert fields["value"] == {"value": "10k", "visible": "True"}
    assert fields["footprint"]["value"] == "Resistor_SMD:R_0805_2012Metric"
    assert fields["KAPSUL_ID"]["value"] == "P-000001"
    assert fields["MPN"]["value"] == "RC0805FR-0710KL"


def test_biblioteca_http_incluye_stock_cero_y_omite_sin_simbolo(admin_client):
    sin_stock = make_part(admin_client)
    modulo = make_part(
        admin_client,
        name="Módulo raro",
        category_id=category_id(admin_client, "Resistencias"),
        package_id=None,
        params={},
        symbol_override="",
    )
    # Una categoría sin símbolo por defecto: la pieza no se puede colocar en KiCad.
    cat = admin_client.post(
        "/api/categories",
        json={
            "name": "Sin símbolo",
            "family_id": admin_client.get("/api/families").json()[0]["id"],
            "ref_prefix": "X",
            "default_symbol": "",
        },
    )
    assert cat.status_code == 201, cat.text
    sin_simbolo = make_part(
        admin_client, name="Cosa", category_id=cat.json()["id"], package_id=None, params={}
    )

    cats = admin_client.get("/api/kicad/v1/categories.json").json()
    assert "Sin símbolo" not in [c["name"] for c in cats]
    res_id = next(c["id"] for c in cats if c["name"] == "Resistencias")
    listed = admin_client.get(f"/api/kicad/v1/parts/category/{res_id}.json").json()
    by_id = {p["id"]: p for p in listed}
    assert by_id[str(sin_stock["id"])]["description"].startswith("[0 pzas en stock]")
    assert str(modulo["id"]) in by_id
    assert admin_client.get(f"/api/kicad/v1/parts/{sin_simbolo['id']}.json").status_code == 404


def test_biblioteca_http_requiere_token(client):
    assert client.get("/api/kicad/v1/categories.json").status_code == 401
