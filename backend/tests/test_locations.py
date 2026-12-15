from tests.conftest import intake, make_location, make_part


def test_tree_paths_and_grid(admin_client):
    taller = make_location(admin_client, "Taller", code="TALLER", kind="room")
    org = make_location(admin_client, "ORG-64", code="ORG", kind="cabinet", parent_id=taller["id"])
    r = admin_client.post(
        f"/api/locations/{org['id']}/grid", json={"cols": 8, "rows": 8, "kind": "drawer"}
    )
    assert r.status_code == 201
    drawers = r.json()
    assert len(drawers) == 64
    a1 = drawers[0]
    assert a1["code"] == "ORG-A1" and a1["layout"] == {"x": 0, "y": 0, "w": 1, "h": 1}
    assert a1["path"] == "Taller › ORG-64 › A1"
    assert drawers[-1]["code"] == "ORG-H8"

    detail = admin_client.get(f"/api/locations/{org['id']}").json()
    assert detail["layout"] == {"cols": 8, "rows": 8}
    assert len(detail["children"]) == 64
    assert [a["name"] for a in detail["ancestors"]] == ["Taller"]

    again = admin_client.post(f"/api/locations/{org['id']}/grid", json={"cols": 8, "rows": 8})
    assert again.status_code == 409


def test_auto_code_and_cycles(admin_client):
    loc = make_location(admin_client, "Sin código")
    assert loc["code"] == f"U{loc['id']:04d}"
    child = make_location(admin_client, "Hija", parent_id=loc["id"])
    r = admin_client.patch(
        f"/api/locations/{loc['id']}", json={"name": "Sin código", "parent_id": child["id"]}
    )
    assert r.status_code == 400
    assert admin_client.post("/api/locations", json={"name": "x", "code": "a b"}).status_code == 400


def test_move_container_moves_contents(admin_client):
    org = make_location(admin_client, "ORG-64", code="ORG")
    hdx = make_location(admin_client, "HDX", code="HDX")
    bandeja = make_location(admin_client, "Bandeja R", code="BR", parent_id=org["id"])
    part = make_part(admin_client)
    lot = intake(admin_client, part["id"], 10, location_id=bandeja["id"])["lot"]

    admin_client.patch(
        f"/api/locations/{bandeja['id']}",
        json={"name": "Bandeja R", "code": "BR", "parent_id": hdx["id"]},
    )
    assert admin_client.get(f"/api/lots/{lot['id']}").json()["location_path"] == "HDX › Bandeja R"
    # Filtro por ubicación incluye descendientes
    items = admin_client.get("/api/parts", params={"location_id": hdx["id"]}).json()["items"]
    assert [p["id"] for p in items] == [part["id"]]


def test_delete_rules(admin_client):
    box = make_location(admin_client, "Caja", code="CAJA")
    part = make_part(admin_client)
    lot = intake(admin_client, part["id"], 1, location_id=box["id"])["lot"]
    assert admin_client.delete(f"/api/locations/{box['id']}").status_code == 400
    admin_client.post("/api/stock/consume", json={"lot_id": lot["id"], "quantity": "1"})
    assert admin_client.delete(f"/api/locations/{box['id']}").status_code == 204
    assert admin_client.get(f"/api/lots/{lot['id']}").json()["location_id"] is None


def test_scan_resolve(admin_client):
    box = make_location(admin_client, "Caja", code="ORG-A3")
    part = make_part(admin_client)
    lot = intake(admin_client, part["id"], 1)["lot"]

    def resolve(code):
        r = admin_client.get("/api/scan/resolve", params={"code": code})
        return (r.json()["kind"], r.json()["id"]) if r.status_code == 200 else r.status_code

    assert resolve(lot["code"]) == ("lot", lot["id"])
    assert resolve(f"https://kapsul.lan/l/{lot['code']}") == ("lot", lot["id"])
    assert resolve(f"l-{lot['id']}") == ("lot", lot["id"])
    assert resolve(part["code"]) == ("part", part["id"])
    assert resolve("org-a3") == ("location", box["id"])
    assert resolve("https://kapsul.lan/u/ORG-A3") == ("location", box["id"])
    assert resolve("L-999999") == 404
    assert resolve("cualquier cosa") == 404
