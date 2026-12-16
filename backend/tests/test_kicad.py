"""Bibliotecas de KiCad: lector, índice, dibujo SVG, descarga y rutas."""

import io
import tarfile
from pathlib import Path

import httpx
import pytest

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.kicad import library
from app.kicad.render import footprint_dimensions, render_footprint, render_symbol
from app.kicad.sexpr import SExprError, parse
from tests.conftest import category_id, make_part, package_id

FIXTURES = Path(__file__).parent / "fixtures" / "kicad"


@pytest.fixture
def kicad_dir(monkeypatch):
    """Usa las bibliotecas de prueba como si fueran una instalación local de KiCad."""
    monkeypatch.setenv("KAPSUL_KICAD_LIBRARY_DIR", str(FIXTURES))
    get_settings.cache_clear()
    yield FIXTURES
    get_settings.cache_clear()


@pytest.fixture
def indexed(kicad_dir):
    with SessionLocal() as db:
        library.sync(db)
    return kicad_dir


# --- Lector -------------------------------------------------------------------------


def test_parse_basico():
    node = parse('(footprint "R_0805" (layer "F.Cu") (attr smd) (descr "Con \\"comillas\\"\\n"))')
    assert node.tag == "footprint"
    assert node.value(0) == "R_0805"
    assert node.get("layer") == "F.Cu"
    assert node.first("attr").atoms() == ["smd"]
    assert node.get("descr") == 'Con "comillas"\n'


def test_parse_flags_y_coordenadas():
    node = parse("(pin (at 1.5 -2 90) (hide yes) (length 2.54))")
    assert node.xy() == (1.5, -2.0, 90.0)
    assert node.flag("hide")
    assert not parse("(pin (hide no))").flag("hide")
    assert parse("(pin hide)").flag("hide")


@pytest.mark.parametrize("bad", ["(a (b)", "(a))", "(", '("sin etiqueta")'])
def test_parse_errores(bad):
    with pytest.raises(SExprError):
        parse(bad)


# --- Índice ------------------------------------------------------------------------


def test_indice_carpetas_y_archivo_unico(indexed):
    with SessionLocal() as db:
        status = library.get_status(db)
        assert status["state"] == "ready"
        assert status["source"] == "local"
        # 3 de Device + 4 amplificadores + 2 en la biblioteca de un solo archivo
        assert status["symbols"] == 9
        assert status["footprints"] == 3
        names = {s.full_id for s in library.search(db, library.KicadSymbol, "", 50)}
    assert {"Device:R", "Taller:MiResistencia", "Taller:MiCapacitor"} <= names


def test_indice_simbolo_derivado_hereda_pines(indexed):
    with SessionLocal() as db:
        ad797 = library.search(db, library.KicadSymbol, "AD797", 1)[0]
        assert ad797.extends == "NE5534"
        assert ad797.pin_count == 8
        lm358 = library.search(db, library.KicadSymbol, "LM358", 1)[0]
        assert lm358.units == 3


def test_indice_footprints(indexed):
    with SessionLocal() as db:
        fp = library.search(db, library.KicadFootprint, "R_0805", 1)[0]
    assert fp.full_id == "Resistor_SMD:R_0805_2012Metric"
    assert fp.mounting == "smd"
    assert fp.pad_count == 2
    assert float(fp.width) == pytest.approx(3.36)
    assert fp.model.endswith("R_0805_2012Metric.step")


def test_busqueda_con_filtros_del_simbolo(indexed):
    with SessionLocal() as db:
        found = library.search(db, library.KicadFootprint, "0805", 10, filters="R_*")
    assert [f.full_id for f in found] == ["Resistor_SMD:R_0805_2012Metric"]


# --- Dibujo ------------------------------------------------------------------------


def test_svg_de_simbolo_y_unidades(indexed):
    with SessionLocal() as db:
        loaded = library.load_symbol(db, "Amplifier_Operational:LM358")
        unit1 = render_symbol(loaded.symbol, loaded.parent, unit=1)
        unit3 = render_symbol(loaded.symbol, loaded.parent, unit=3)
        derived = library.load_symbol(db, "Amplifier_Operational:AD797")
    assert unit1.startswith("<svg") and "<polyline" in unit1
    # La unidad 3 es la de alimentación: sus pines se llaman V+ y V-.
    assert "V+" in unit3 and "V+" not in unit1
    assert derived.parent is not None
    assert "<line" in render_symbol(derived.symbol, derived.parent)


def test_svg_de_footprint_con_numeros_de_pad(indexed):
    with SessionLocal() as db:
        _, fp = library.load_footprint(db, "Package_DIP:DIP-8_W7.62mm")
    svg = render_footprint(fp)
    for n in range(1, 9):
        assert f">{n}</text>" in svg
    # Serigrafía y patio se distinguen también por trazo (patio punteado).
    assert "stroke-dasharray" in svg


def test_cotas_del_footprint(indexed):
    with SessionLocal() as db:
        _, dip = library.load_footprint(db, "Package_DIP:DIP-8_W7.62mm")
        _, r0805 = library.load_footprint(db, "Resistor_SMD:R_0805_2012Metric")
    d = footprint_dimensions(dip)
    # DIP-8: cuerpo 6.35 × 10.16 (capa F.Fab), paso 2.54 entre pad 1 y pad 2.
    assert d["pitch"] == 2.54
    assert d["body"] == (6.35, 10.16)
    assert d["rows"] == 7.62
    assert footprint_dimensions(r0805)["rows"] is None
    assert footprint_dimensions(r0805)["pitch"] == 1.825
    svg = render_footprint(dip, dims=True)
    assert "paso 2.54 mm" in svg and "filas 7.62 mm" in svg and "#F0E442" in svg
    # Sin cotas por defecto (miniaturas del selector).
    assert "paso" not in render_footprint(dip)


def test_svg_escapa_texto():
    sym = parse(
        '(symbol "X" (symbol "X_1_1" (pin input line (at 0 0 0) (length 2.54)'
        ' (name "<script>") (number "1"))))'
    )
    svg = render_symbol(sym)
    assert "<script>" not in svg and "&lt;script&gt;" in svg


# --- Descarga ----------------------------------------------------------------------


def _tarball(root: str, files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(f"{root}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_descarga_e_indice(monkeypatch):
    r_sym = (FIXTURES / "symbols/Device.kicad_symdir/R.kicad_sym").read_text()
    r_fp = (FIXTURES / "footprints/Resistor_SMD.pretty/R_0805_2012Metric.kicad_mod").read_text()
    archives = {
        "kicad-symbols": _tarball(
            "kicad-symbols-10.0.9",
            {"Device.kicad_symdir/R.kicad_sym": r_sym, "README.md": "x", "../malo.kicad_sym": "x"},
        ),
        "kicad-footprints": _tarball(
            "kicad-footprints-10.0.9",
            {"Resistor_SMD.pretty/R_0805_2012Metric.kicad_mod": r_fp, "otro.txt": "x"},
        ),
    }
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        repo = request.url.path.split("/")[3]
        if len(calls) == 1:  # GitLab a veces limita: se reintenta
            return httpx.Response(429, headers={"retry-after": "0"})
        return httpx.Response(200, content=archives[repo])

    monkeypatch.setattr(library.time, "sleep", lambda s: None)
    with SessionLocal() as db, httpx.Client(transport=httpx.MockTransport(handler)) as client:
        status = library.sync(db, client=client)
    assert status["state"] == "ready"
    assert status["version"] == "10.0.9"
    assert (status["symbols"], status["footprints"]) == (1, 1)
    assert "/kicad-symbols/-/archive/10.0.9/" in calls[0]
    lib_dir = get_settings().storage_dir / "kicad" / "lib"
    assert (lib_dir / "symbols/Device.kicad_symdir/R.kicad_sym").is_file()
    assert not (lib_dir / "symbols/README.md").exists()


def test_descarga_fallida_queda_en_estado(monkeypatch):
    with (
        SessionLocal() as db,
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))) as client,
    ):
        with pytest.raises(library.LibraryError):
            library.sync(db, client=client)
        status = library.get_status(db)
    assert status["state"] == "error"
    assert "HTTP 404" in status["message"]


def test_ruta_de_modelo_3d():
    assert (
        library.model_relative_path("${KICAD10_3DMODEL_DIR}/Resistor_SMD.3dshapes/R_0805.wrl")
        == "Resistor_SMD.3dshapes/R_0805.step"
    )
    assert library.model_relative_path("${KICAD9_3DMODEL_DIR}/A.3dshapes/B.step") is not None
    assert library.model_relative_path("/home/yo/modelo.step") is None
    assert library.model_relative_path("${KICAD10_3DMODEL_DIR}/../../etc/passwd") is None


def test_modelo_3d_se_descarga_una_vez(kicad_dir, monkeypatch):
    monkeypatch.delenv("KAPSUL_KICAD_LIBRARY_DIR")
    get_settings.cache_clear()
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, content=b"ISO-10303-21;")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        first = library.model_file("Resistor_SMD.3dshapes/R_0805_2012Metric.step", client)
        second = library.model_file("Resistor_SMD.3dshapes/R_0805_2012Metric.step", client)
    assert first == second and first.read_bytes() == b"ISO-10303-21;"
    assert len(calls) == 1
    assert "/kicad-packages3D/-/raw/10.0.9/Resistor_SMD.3dshapes/" in calls[0]


# --- Rutas ---------------------------------------------------------------------------


def test_rutas_de_busqueda_y_svg(admin_client, indexed):
    r = admin_client.get("/api/kicad/symbols", params={"q": "resistor"})
    assert r.status_code == 200
    assert "Device:R" in [s["full_id"] for s in r.json()]

    r = admin_client.get("/api/kicad/symbol.svg", params={"id": "Device:R"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")

    r = admin_client.get("/api/kicad/footprint", params={"id": "Resistor_SMD:R_0805_2012Metric"})
    assert r.json()["has_model"] is True
    assert r.json()["model_url"].startswith("/api/kicad/model?footprint=")

    r = admin_client.get("/api/kicad/footprint.svg", params={"id": "No:Existe"})
    assert r.status_code == 404
    assert "no está" in r.json()["detail"]


def test_sincronizar_requiere_permiso(client):
    assert client.post("/api/kicad/library/sync").status_code == 401


def test_ficha_de_pieza_valida_kicad(admin_client, indexed):
    part = make_part(admin_client, package_id=package_id(admin_client, "0805"))
    detail = admin_client.get(f"/api/parts/{part['id']}").json()
    assert detail["symbol"] == "Device:R"
    assert detail["symbol_found"] is True
    assert detail["footprint_found"] is True

    other = make_part(
        admin_client,
        name="Raro",
        category_id=category_id(admin_client, "Resistencias"),
        package_id=None,
        symbol_override="Device:NoExiste",
    )
    detail = admin_client.get(f"/api/parts/{other['id']}").json()
    assert detail["symbol_found"] is False
    assert detail["footprint_found"] is None  # sin footprint


def test_ficha_sin_bibliotecas(admin_client):
    part = make_part(admin_client)
    detail = admin_client.get(f"/api/parts/{part['id']}").json()
    assert detail["symbol_found"] is None
