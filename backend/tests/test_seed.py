from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models import Category, Package
from app.seed.run import run_seed


def test_seed_is_idempotent():
    with SessionLocal() as db:
        before = db.scalar(select(func.count(Category.id)))
        run_seed(db)
        assert db.scalar(select(func.count(Category.id))) == before


def test_package_footprint_by_prefix():
    with SessionLocal() as db:
        p0805 = db.scalar(select(Package).where(Package.name == "0805"))
        assert p0805.footprint_for("R") == "Resistor_SMD:R_0805_2012Metric"
        assert p0805.footprint_for("C") == "Capacitor_SMD:C_0805_2012Metric"
        sot23 = db.scalar(select(Package).where(Package.name == "SOT-23"))
        assert sot23.footprint_for("Q") == "Package_TO_SOT_SMD:SOT-23"


def test_catalog_lists(admin_client):
    fams = admin_client.get("/api/families").json()
    assert fams[0]["name"] == "Pasivos"
    cats = admin_client.get("/api/categories").json()
    leds = next(c for c in cats if c["name"] == "LEDs")
    assert leds["parent_id"] is not None and leds["ref_prefix"] == "D"
    sups = [s["name"] for s in admin_client.get("/api/suppliers").json()]
    assert sups[:2] == ["AliExpress", "Mouser"]
