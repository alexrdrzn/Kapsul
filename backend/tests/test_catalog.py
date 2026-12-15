from tests.conftest import category_id, intake, make_part, package_id, supplier_id


def test_create_part_normalizes_and_resolves_kicad(admin_client):
    part = make_part(
        admin_client,
        manufacturer="Yageo",
        mpn="RC0805FR-0710KL",
        supplier_links=[{"supplier_id": supplier_id(admin_client, "LCSC"), "sku": "C84376"}],
        tags=["básico", " básico ", ""],
    )
    assert part["code"] == f"P-{part['id']:06d}"
    assert part["value"] == "10 kΩ"
    assert part["params"]["resistance"]["value"] == 10000
    assert part["symbol"] == "Device:R"
    assert part["footprint"] == "Resistor_SMD:R_0805_2012Metric"
    assert part["manufacturer"] == "Yageo"
    assert part["package"]["mounting"] == "smd"
    assert part["category"]["ref_prefix"] == "R"
    assert part["stock_status"] == "out"
    assert part["tags"] == ["básico"]
    assert part["supplier_links"][0]["supplier_name"] == "LCSC"

    # El fabricante se reutiliza sin importar mayúsculas
    other = make_part(admin_client, name="Otra", manufacturer="YAGEO")
    assert other["manufacturer_id"] == part["manufacturer_id"]


def test_invalid_param_value(admin_client):
    r = admin_client.post(
        "/api/parts",
        json={
            "name": "Mala",
            "category_id": category_id(admin_client, "Resistencias"),
            "params": {"resistance": "mucho"},
        },
    )
    assert r.status_code == 422
    assert "resistance" in r.json()["detail"]["fields"]


def test_overrides(admin_client):
    part = make_part(admin_client, footprint_override="Mio:R_Especial", symbol_override="Mio:R")
    assert part["footprint"] == "Mio:R_Especial" and part["symbol"] == "Mio:R"


def test_update_and_delete_part(admin_client):
    part = make_part(admin_client)
    body = {
        "name": "Resistencia 4.7k",
        "category_id": part["category_id"],
        "package_id": part["package_id"],
        "params": {"resistance": "4k7"},
    }
    r = admin_client.put(f"/api/parts/{part['id']}", json=body)
    assert r.json()["value"] == "4.7 kΩ"

    intake(admin_client, part["id"], 10)
    assert admin_client.delete(f"/api/parts/{part['id']}").status_code == 400

    empty = make_part(admin_client, name="Sin lotes")
    assert admin_client.delete(f"/api/parts/{empty['id']}").status_code == 204
    assert admin_client.get(f"/api/parts/{empty['id']}").status_code == 404


def test_search(admin_client):
    r10k = make_part(admin_client, mpn="RC0805FR-0710KL", manufacturer="Yageo")
    make_part(admin_client, name="Resistencia 4k7", params={"resistance": "4k7"})
    cap = make_part(
        admin_client,
        name="Capacitor cerámico",
        category_id=category_id(admin_client, "Capacitores"),
        params={"capacitance": "100n", "voltage": "50V"},
    )
    mcu = make_part(
        admin_client,
        name="ATmega328P",
        category_id=category_id(admin_client, "Microcontroladores"),
        package_id=package_id(admin_client, "DIP-16"),
        params={},
    )
    intake(admin_client, cap["id"], 100)

    def names(**params):
        return [p["name"] for p in admin_client.get("/api/parts", params=params).json()["items"]]

    assert names(q="10k") == ["Resistencia 10k"]
    assert names(q="10k 0805") == ["Resistencia 10k"]
    assert names(q="100nF") == ["Capacitor cerámico"]
    assert names(q="0.1u") == ["Capacitor cerámico"]
    assert names(q="yageo") == ["Resistencia 10k"]
    assert names(q="0710KL") == ["Resistencia 10k"]
    assert names(q="atmega") == ["ATmega328P"]
    assert names(q=r10k["code"]) == ["Resistencia 10k"]
    assert names(q="resistencia", stock="out") and "Capacitor cerámico" not in names(stock="out")
    assert names(stock="in") == ["Capacitor cerámico"]
    assert names(mounting="tht") == ["ATmega328P"]
    # Categoría con descendientes
    ics = names(category_id=category_id(admin_client, "Circuitos integrados"))
    assert ics == [mcu["name"]]

    page = admin_client.get("/api/parts", params={"limit": 2}).json()
    assert page["total"] == 4 and len(page["items"]) == 2


def test_duplicates(admin_client):
    existing = make_part(admin_client, mpn="RC0805FR-0710KL")
    body = {
        "name": "Otra 10k",
        "category_id": existing["category_id"],
        "package_id": existing["package_id"],
        "params": {"resistance": "10000"},
        "mpn": "rc0805fr 0710kl",
    }
    found = admin_client.post("/api/parts/check-duplicates", json=body).json()
    assert len(found) == 1
    assert found[0]["part"]["id"] == existing["id"]
    assert "MPN" in found[0]["reason"]

    body["mpn"] = ""
    found = admin_client.post("/api/parts/check-duplicates", json=body).json()
    assert found[0]["reason"] == "Mismos valores y encapsulado"

    # Excluyendo la propia pieza (al editar) no hay duplicados
    found = admin_client.post(
        f"/api/parts/check-duplicates?exclude_id={existing['id']}", json=body
    ).json()
    assert found == []


def test_category_and_package_crud(admin_client):
    fam = admin_client.get("/api/families").json()[0]
    r = admin_client.post(
        "/api/categories",
        json={
            "family_id": fam["id"],
            "name": "Potenciómetros",
            "ref_prefix": "RV",
            "default_symbol": "Device:R_Potentiometer",
            "param_template": [
                {"key": "resistance", "label": "Resistencia", "type": "quantity", "unit": "Ω"}
            ],
        },
    )
    assert r.status_code == 201
    cat = r.json()
    assert admin_client.post("/api/categories", json={**cat, "id": None}).status_code == 409
    # No puede ser su propio padre
    r = admin_client.patch(f"/api/categories/{cat['id']}", json={**cat, "parent_id": cat["id"]})
    assert r.status_code == 400

    r = admin_client.post(
        "/api/packages",
        json={"name": "SOD-323", "mounting": "smd", "footprints": {"*": "Diode_SMD:D_SOD-323"}},
    )
    assert r.status_code == 201
    pkg = r.json()
    make_part(admin_client, category_id=cat["id"], package_id=pkg["id"], params={})
    assert admin_client.delete(f"/api/packages/{pkg['id']}").status_code == 400
    assert admin_client.delete(f"/api/categories/{cat['id']}").status_code == 400


def test_reader_cannot_edit(admin_client, client):
    from tests.conftest import role_id

    admin_client.post(
        "/api/users",
        json={
            "username": "lector",
            "display_name": "Lector",
            "password": "contraseña-lector",
            "role_id": role_id(admin_client, "lector"),
        },
    )
    from fastapi.testclient import TestClient

    from app.main import app

    reader = TestClient(app)
    reader.post("/api/auth/login", json={"username": "lector", "password": "contraseña-lector"})
    assert reader.get("/api/parts").status_code == 200
    r = reader.post(
        "/api/parts",
        json={"name": "x", "category_id": category_id(admin_client, "Resistencias")},
    )
    assert r.status_code == 403
