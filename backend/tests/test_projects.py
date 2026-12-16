"""Proyectos: importación de esquemáticos y CSV, coincidencias, faltantes y armado."""

import pytest

from app.kicad.bom import BomError, group_items, parse_csv, parse_schematics
from tests.conftest import category_id, intake, make_part, package_id

ROOT = "11111111-1111-1111-1111-111111111111"
S1 = "22222222-2222-2222-2222-222222222222"
S2 = "33333333-3333-3333-3333-333333333333"
FP_R = "Resistor_SMD:R_0805_2012Metric"
FP_C = "Capacitor_SMD:C_0805_2012Metric"


def sym(
    lib_id: str,
    refs: dict[str, str],
    value: str,
    footprint: str = "",
    *,
    unit: int = 1,
    dnp: bool = False,
    in_bom: bool = True,
    **fields: str,
) -> str:
    props = {"Reference": next(iter(refs.values())), "Value": value, "Footprint": footprint}
    props |= fields
    prop_txt = "".join(f'(property "{k}" "{v}" (at 0 0 0))' for k, v in props.items())
    paths = "".join(f'(path "{p}" (reference "{r}") (unit {unit}))' for p, r in refs.items())
    return (
        f'(symbol (lib_id "{lib_id}") (at 0 0 0) (unit {unit}) (in_bom {"yes" if in_bom else "no"})'
        f' (on_board yes) (dnp {"yes" if dnp else "no"}) (uuid "x") {prop_txt}'
        f' (instances (project "demo" {paths})))'
    )


def sheet(uuid: str, name: str, filename: str) -> str:
    return (
        f'(sheet (at 0 0) (size 10 10) (uuid "{uuid}")'
        f' (property "Sheetname" "{name}" (at 0 0 0))'
        f' (property "Sheetfile" "{filename}" (at 0 0 0)))'
    )


def schematic(uuid: str, *body: str) -> str:
    head = f'(kicad_sch (version 20260101) (generator "eeschema") (uuid "{uuid}") (lib_symbols)'
    return f"{head} {' '.join(body)})"


def demo_files() -> dict[str, str]:
    root = schematic(
        ROOT,
        sym("Device:R", {f"/{ROOT}": "R1"}, "10k", FP_R),
        sym("power:GND", {f"/{ROOT}": "#PWR01"}, "GND"),
        sym("Amplifier_Operational:LM358", {f"/{ROOT}": "U1"}, "LM358", unit=1),
        sym("Amplifier_Operational:LM358", {f"/{ROOT}": "U1"}, "LM358", unit=2),
        sym("Device:C", {f"/{ROOT}": "C1"}, "100n", FP_C, dnp=True),
        sym("Device:R", {f"/{ROOT}": "R9"}, "0", FP_R, in_bom=False),
        sheet(S1, "Canal A", "canal.kicad_sch"),
        sheet(S2, "Canal B", "canal.kicad_sch"),
    )
    canal = schematic(
        "44444444-4444-4444-4444-444444444444",
        sym("Device:R", {f"/{ROOT}/{S1}": "R101", f"/{ROOT}/{S2}": "R201"}, "10K", FP_R),
        sym(
            "Device:C",
            {f"/{ROOT}/{S1}": "C101", f"/{ROOT}/{S2}": "C201"},
            "1uF/25V",
            FP_C,
            MPN="CL21B105KBFNNNE",
        ),
    )
    return {"demo.kicad_sch": root, "canal.kicad_sch": canal}


# --- Lector ---------------------------------------------------------------------------


def test_esquematico_jerarquico():
    items, warnings = parse_schematics(demo_files())
    assert warnings == []
    refs = sorted(i.reference for i in items)
    # Hoja usada dos veces → R101 y R201; U1 una sola vez; sin #PWR ni R9 (fuera del BOM).
    assert refs == ["C1", "C101", "C201", "R1", "R101", "R201", "U1"]
    lines = group_items(items)
    by_refs = {",".join(ln.references): ln for ln in lines}
    assert by_refs["R1"].value == "10k"
    assert by_refs["R101,R201"].quantity == 2
    assert by_refs["C101,C201"].mpn == "CL21B105KBFNNNE"
    assert by_refs["C1"].dnp is True
    # Los DNP van al final.
    assert lines[-1].dnp


def test_esquematico_hoja_faltante():
    files = demo_files()
    del files["canal.kicad_sch"]
    items, warnings = parse_schematics(files)
    assert "Falta la hoja «Canal A» (canal.kicad_sch)" in warnings[0]
    assert len(items) == 3


def test_esquematico_invalido():
    with pytest.raises(BomError, match="no es un esquemático"):
        parse_schematics({"x.kicad_sch": "(kicad_pcb (version 1))"})


def test_csv_de_kicad_con_rangos_y_punto_y_coma():
    text = (
        '"Reference";"Value";"Footprint";"Qty";"DNP";"MPN"\n'
        f'"R1-R3, R7";"10k";"{FP_R}";"4";"";""\n'
        f'"C1";"100n";"{FP_C}";"1";"DNP";""\n'
        '"";"Tornillo M3";"";"4";"";""\n'
        '"U1";"ESP32";"";"";"";"ESP32-WROOM-32E"\n'
    )
    items, warnings = parse_csv(text)
    assert warnings == []
    lines = {",".join(ln.references) or ln.value: ln for ln in group_items(items)}
    assert lines["R1,R2,R3,R7"].quantity == 4
    assert lines["C1"].dnp
    assert lines["Tornillo M3"].quantity == 4
    assert lines["U1"].mpn == "ESP32-WROOM-32E"


def test_csv_sin_columnas():
    with pytest.raises(BomError, match="columnas"):
        parse_csv("Nombre,Color\nX,rojo\n")


# --- Rutas ----------------------------------------------------------------------------


def _upload(files: dict[str, str]):
    return [
        ("files", (name, text.encode(), "application/octet-stream")) for name, text in files.items()
    ]


def _inventory(client):
    """10k 0805 con 50, 1 µF 0805 con MPN y 3 en stock, LM358 con KAPSUL_ID."""
    r10k = make_part(client)
    intake(client, r10k["id"], 50)
    c1u = make_part(
        client,
        name="Capacitor 1u",
        category_id=category_id(client, "Capacitores"),
        package_id=package_id(client, "0805"),
        params={"capacitance": "1u", "voltage": "25"},
        mpn="CL21B105KBFNNNE",
    )
    intake(client, c1u["id"], 3)
    return r10k, c1u


def test_importar_y_analizar(admin_client):
    r10k, c1u = _inventory(admin_client)
    r = admin_client.post(
        "/api/projects", data={"name": "Preamplificador"}, files=_upload(demo_files())
    )
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["source"] == "demo.kicad_sch, canal.kicad_sch"
    lines = {",".join(ln["references"]): ln for ln in p["lines"]}

    assert lines["R1"]["match"] == "value"
    assert lines["R1"]["part"]["id"] == r10k["id"]
    assert lines["R101,R201"]["part"]["id"] == r10k["id"]  # «10K» también coincide
    assert lines["C101,C201"]["match"] == "mpn"
    assert lines["U1"]["status"] == "unmatched"
    assert lines["C1"]["status"] == "dnp"
    assert p["unmatched"] == 1
    assert p["component_count"] == 6  # sin contar el DNP
    # R: 3 por placa con 50 → 16; C: 2 por placa con 3 → 1.
    assert p["max_builds"] == 1

    p2 = admin_client.get(f"/api/projects/{p['id']}", params={"builds": 2}).json()
    lines = {",".join(ln["references"]): ln for ln in p2["lines"]}
    assert lines["C101,C201"]["status"] == "short"
    assert lines["C101,C201"]["missing"] == "1.000"
    assert lines["R1"]["status"] == "ok"


def test_footprint_distinto_no_coincide(admin_client):
    make_part(admin_client, package_id=package_id(admin_client, "0603"))
    p = admin_client.post(
        "/api/projects",
        data={"name": "X"},
        files=_upload({"x.csv": f"Reference,Value,Footprint\nR1,10k,{FP_R}\n"}),
    ).json()
    assert p["lines"][0]["status"] == "unmatched"


def test_kapsul_id_tiene_prioridad(admin_client):
    r10k, _ = _inventory(admin_client)
    otra = make_part(admin_client, name="Otra 10k", mpn="OTRA")
    text = f"Reference,Value,Footprint,KAPSUL_ID\nR1,10k,{FP_R},{otra['code']}\n"
    p = admin_client.post(
        "/api/projects", data={"name": "K"}, files=_upload({"b.csv": text})
    ).json()
    assert p["lines"][0]["match"] == "kapsul_id"
    assert p["lines"][0]["part"]["id"] == otra["id"]


def test_vinculo_manual_se_conserva_al_reimportar(admin_client):
    _, c1u = _inventory(admin_client)
    esp = make_part(
        admin_client, name="ESP32", category_id=category_id(admin_client, "Resistencias"), params={}
    )
    p = admin_client.post("/api/projects", data={"name": "M"}, files=_upload(demo_files())).json()
    u1 = next(ln for ln in p["lines"] if ln["references"] == ["U1"])
    r = admin_client.put(f"/api/projects/{p['id']}/lines/{u1['id']}", json={"part_id": esp["id"]})
    assert r.status_code == 200
    assert next(ln for ln in r.json()["lines"] if ln["references"] == ["U1"])["match"] == "manual"

    again = admin_client.post(f"/api/projects/{p['id']}/import", files=_upload(demo_files()))
    assert again.status_code == 200, again.text
    u1 = next(ln for ln in again.json()["lines"] if ln["references"] == ["U1"])
    assert u1["match"] == "manual" and u1["part"]["id"] == esp["id"]


def test_rematch_tras_dar_de_alta(admin_client):
    p = admin_client.post("/api/projects", data={"name": "R"}, files=_upload(demo_files())).json()
    assert p["unmatched"] == 4  # R1, R101/R201, C101/C201 y U1
    _inventory(admin_client)
    p = admin_client.post(f"/api/projects/{p['id']}/rematch").json()
    assert p["unmatched"] == 1


def test_armar_placas_y_deshacer(admin_client):
    r10k, c1u = _inventory(admin_client)
    p = admin_client.post("/api/projects", data={"name": "B"}, files=_upload(demo_files())).json()

    r = admin_client.post(f"/api/projects/{p['id']}/build", json={"builds": 2})
    assert r.status_code == 409
    assert "No alcanza el stock" in r.json()["detail"]
    assert admin_client.get(f"/api/parts/{r10k['id']}").json()["stock"] == "50.000"

    r = admin_client.post(f"/api/projects/{p['id']}/build", json={"builds": 1})
    assert r.status_code == 200, r.text
    op = r.json()
    assert op["skipped"] == 1  # U1 sin vincular
    assert {m["note"] for m in op["movements"]} == {"B × 1"}
    assert admin_client.get(f"/api/parts/{r10k['id']}").json()["stock"] == "47.000"
    assert admin_client.get(f"/api/parts/{c1u['id']}").json()["stock"] == "1.000"

    hist = admin_client.get("/api/movements", params={"project_id": p["id"]}).json()
    assert len(hist) == 2

    undo = admin_client.post("/api/stock/undo", json={"batch_id": op["batch_id"]})
    assert undo.status_code == 200
    assert admin_client.get(f"/api/parts/{r10k['id']}").json()["stock"] == "50.000"


def test_csv_de_faltantes(admin_client):
    _inventory(admin_client)
    p = admin_client.post("/api/projects", data={"name": "F"}, files=_upload(demo_files())).json()
    r = admin_client.get(f"/api/projects/{p['id']}/shortages.csv", params={"builds": 2})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    text = r.content.decode("utf-8-sig")
    rows = text.strip().splitlines()
    assert rows[0].startswith("Referencias,Valor")
    assert any(row.startswith("C101 C201") and "Falta" in row for row in rows)
    assert any(row.startswith("U1") and "No está en inventario" in row for row in rows)
    assert not any(row.startswith("R1,") for row in rows)  # completo: no aparece


def test_errores_de_importacion(admin_client):
    r = admin_client.post("/api/projects", data={"name": "E"}, files=_upload({"a.pdf": "x"}))
    assert r.status_code == 400
    assert "formato no reconocido" in r.json()["detail"]
    r = admin_client.post(
        "/api/projects",
        data={"name": "E"},
        files=_upload({"a.csv": "Reference,Value\nR1,1k\n", "b.kicad_sch": schematic(ROOT)}),
    )
    assert r.status_code == 400
    assert admin_client.post("/api/projects", data={"name": "Vacío"}).status_code == 201
    assert admin_client.post("/api/projects", data={"name": "vacío"}).status_code == 409
    assert admin_client.get("/api/projects").json()[0]["line_count"] == 0


def test_permisos_de_proyectos(client, admin_client):
    roles = admin_client.get("/api/roles").json()
    lector = next(r for r in roles if r["name"] == "lector")
    admin_client.post(
        "/api/users",
        json={
            "username": "ana",
            "display_name": "Ana",
            "password": "contraseña-segura",
            "role_id": lector["id"],
        },
    )
    other = client.__class__(client.app)
    other.post("/api/auth/login", json={"username": "ana", "password": "contraseña-segura"})
    assert other.get("/api/projects").status_code == 200
    assert other.post("/api/projects", data={"name": "X"}).status_code == 403
