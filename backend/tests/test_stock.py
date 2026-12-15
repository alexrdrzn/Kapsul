from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import intake, make_location, make_part, role_id, supplier_id


def qty(client, part_id) -> float:
    return float(client.get(f"/api/parts/{part_id}").json()["stock"])


def lot_qty(client, lot_id) -> float:
    return float(client.get(f"/api/lots/{lot_id}").json()["quantity"])


def test_intake_creates_lot_and_movement(admin_client):
    part = make_part(admin_client)
    loc = make_location(admin_client, "Cajón A1", code="A1")
    op = intake(
        admin_client,
        part["id"],
        50,
        location_id=loc["id"],
        supplier_id=supplier_id(admin_client, "AliExpress"),
        purchase_date="2021-06-12",
        unit_price="0.05",
    )
    lot = op["lot"]
    assert lot["code"] == f"L-{lot['id']:06d}"
    assert float(lot["quantity"]) == 50
    assert lot["location_path"] == "Cajón A1"
    assert op["movements"][0]["kind"] == "intake"

    detail = admin_client.get(f"/api/parts/{part['id']}").json()
    assert float(detail["stock"]) == 50
    assert detail["stock_status"] == "ok"
    assert float(detail["last_price"]) == 0.05
    assert detail["lots"][0]["supplier_name"] == "AliExpress"


def test_two_purchases_and_fifo_consume(admin_client):
    part = make_part(admin_client)
    old = intake(admin_client, part["id"], 50, purchase_date="2021-06-12")["lot"]
    new = intake(admin_client, part["id"], 50, purchase_date="2025-12-31")["lot"]
    assert qty(admin_client, part["id"]) == 100

    op = admin_client.post(
        "/api/stock/consume", json={"part_id": part["id"], "quantity": "60", "note": "Proyecto X"}
    ).json()
    assert [(m["lot_id"], float(m["delta"])) for m in op["movements"]] == [
        (old["id"], -50),
        (new["id"], -10),
    ]
    assert len({m["batch_id"] for m in op["movements"]}) == 1
    assert lot_qty(admin_client, old["id"]) == 0
    assert lot_qty(admin_client, new["id"]) == 40

    r = admin_client.post("/api/stock/consume", json={"part_id": part["id"], "quantity": "41"})
    assert r.status_code == 409
    assert "Solo hay 40" in r.json()["detail"]
    assert qty(admin_client, part["id"]) == 40  # no cambió nada


def test_expiring_lot_consumed_first(admin_client):
    part = make_part(admin_client)
    intake(admin_client, part["id"], 5, purchase_date="2020-01-01")
    soon = intake(admin_client, part["id"], 5, purchase_date="2024-01-01", expires_on="2027-01-01")
    op = admin_client.post(
        "/api/stock/consume", json={"part_id": part["id"], "quantity": "1"}
    ).json()
    assert op["movements"][0]["lot_id"] == soon["lot"]["id"]


def test_consume_specific_lot_and_return(admin_client):
    part = make_part(admin_client)
    lot = intake(admin_client, part["id"], 10)["lot"]
    admin_client.post("/api/stock/consume", json={"lot_id": lot["id"], "quantity": "3"})
    assert lot_qty(admin_client, lot["id"]) == 7
    r = admin_client.post("/api/stock/consume", json={"lot_id": lot["id"], "quantity": "8"})
    assert r.status_code == 409

    admin_client.post("/api/stock/return", json={"lot_id": lot["id"], "quantity": "2"})
    assert lot_qty(admin_client, lot["id"]) == 9


def test_decimal_units(admin_client):
    part = make_part(admin_client, name="Cable 22 AWG", unit="m", params={})
    lot = intake(admin_client, part["id"], "10.5")["lot"]
    admin_client.post("/api/stock/consume", json={"lot_id": lot["id"], "quantity": "0.25"})
    assert lot_qty(admin_client, lot["id"]) == 10.25


def test_adjust_scrap_transfer(admin_client):
    part = make_part(admin_client)
    a = make_location(admin_client, "A", code="A")
    b = make_location(admin_client, "B", code="B")
    lot = intake(admin_client, part["id"], 10, location_id=a["id"])["lot"]

    op = admin_client.post(
        "/api/stock/adjust", json={"lot_id": lot["id"], "new_quantity": "12", "note": "Conteo"}
    ).json()
    assert float(op["movements"][0]["delta"]) == 2
    same = admin_client.post("/api/stock/adjust", json={"lot_id": lot["id"], "new_quantity": "12"})
    assert same.json()["movements"] == []

    admin_client.post("/api/stock/scrap", json={"lot_id": lot["id"], "quantity": "2"})
    assert lot_qty(admin_client, lot["id"]) == 10

    op = admin_client.post(
        "/api/stock/transfer", json={"lot_id": lot["id"], "location_id": b["id"]}
    ).json()
    m = op["movements"][0]
    assert (m["from_location"], m["to_location"]) == ("A", "B")
    assert admin_client.get(f"/api/lots/{lot['id']}").json()["location_code"] == "B"
    again = admin_client.post(
        "/api/stock/transfer", json={"lot_id": lot["id"], "location_id": b["id"]}
    )
    assert again.status_code == 409


def test_undo(admin_client):
    part = make_part(admin_client)
    a = make_location(admin_client, "A", code="A")
    b = make_location(admin_client, "B", code="B")
    l1 = intake(admin_client, part["id"], 5, purchase_date="2021-01-01", location_id=a["id"])
    intake(admin_client, part["id"], 5, purchase_date="2022-01-01")

    op = admin_client.post("/api/stock/consume", json={"part_id": part["id"], "quantity": "7"})
    batch = op.json()["batch_id"]
    assert qty(admin_client, part["id"]) == 3
    undo = admin_client.post("/api/stock/undo", json={"batch_id": batch})
    assert undo.status_code == 200
    assert qty(admin_client, part["id"]) == 10
    assert admin_client.post("/api/stock/undo", json={"batch_id": batch}).status_code == 409

    hist = admin_client.get("/api/movements", params={"part_id": part["id"]}).json()
    consumed = [m for m in hist if m["kind"] == "consume" and m["reverses_id"] is None]
    assert all(m["reversed"] for m in consumed)

    # Deshacer un traslado regresa el lote
    t = admin_client.post(
        "/api/stock/transfer", json={"lot_id": l1["lot"]["id"], "location_id": b["id"]}
    ).json()
    admin_client.post("/api/stock/undo", json={"batch_id": t["batch_id"]})
    assert admin_client.get(f"/api/lots/{l1['lot']['id']}").json()["location_code"] == "A"


def test_undo_intake_removes_lot(admin_client):
    part = make_part(admin_client)
    op = intake(admin_client, part["id"], 5)
    admin_client.post("/api/stock/undo", json={"batch_id": op["batch_id"]})
    assert admin_client.get(f"/api/lots/{op['lot']['id']}").status_code == 404
    assert qty(admin_client, part["id"]) == 0

    # Si el lote ya tuvo consumos, deshacer el ingreso no puede dejar negativos
    op = intake(admin_client, part["id"], 5)
    admin_client.post("/api/stock/consume", json={"lot_id": op["lot"]["id"], "quantity": "2"})
    r = admin_client.post("/api/stock/undo", json={"batch_id": op["batch_id"]})
    assert r.status_code == 409


def test_operator_permissions(admin_client):
    part = make_part(admin_client)
    lot = intake(admin_client, part["id"], 10)["lot"]
    admin_client.post(
        "/api/users",
        json={
            "username": "ayudante",
            "display_name": "Ayudante",
            "password": "contraseña-ayu",
            "role_id": role_id(admin_client, "operador"),
        },
    )
    op_client = TestClient(app)
    op_client.post("/api/auth/login", json={"username": "ayudante", "password": "contraseña-ayu"})

    r = op_client.post("/api/stock/consume", json={"lot_id": lot["id"], "quantity": "1"})
    assert r.status_code == 200
    assert op_client.post("/api/stock/undo", json={"batch_id": r.json()["batch_id"]}).is_success
    assert (
        op_client.post("/api/stock/adjust", json={"lot_id": lot["id"], "new_quantity": "3"})
    ).status_code == 403
    assert (
        op_client.post("/api/stock/intake", json={"part_id": part["id"], "quantity": "3"})
    ).status_code == 403


def test_lot_update_and_dashboard(admin_client):
    part = make_part(admin_client, min_stock="20", alert_enabled=True)
    lot = intake(admin_client, part["id"], 10, unit_price="2.5")["lot"]
    r = admin_client.patch(
        f"/api/lots/{lot['id']}",
        json={"expires_on": "2027-01-10", "notes": "Pasta", "unit_price": "2.5"},
    )
    assert r.json()["expires_on"] == "2027-01-10"

    d = admin_client.get("/api/dashboard").json()
    assert d["part_count"] == 1 and d["lot_count"] == 1
    assert [p["id"] for p in d["low_stock"]] == [part["id"]]
    assert d["low_stock"][0]["stock_status"] == "low"
    assert d["value_by_currency"] == {"MXN": "25.00"}
    assert d["recent"][0]["kind"] == "intake"
    assert [x["id"] for x in d["expiring"]] == [lot["id"]] or d["expiring"] == []
