import io

from PIL import Image

from tests.conftest import intake, make_location, make_part


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (1200, 800), "orange").save(buf, "PNG")
    return buf.getvalue()


def test_photo_upload_thumbnail_and_primary(admin_client):
    part = make_part(admin_client)
    r = admin_client.post(
        f"/api/parts/{part['id']}/attachments",
        files={"file": ("foto.png", _png(), "image/png")},
        data={"kind": "photo"},
    )
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["is_primary"] is True

    thumb = admin_client.get(first["thumb_url"])
    assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/webp"
    assert max(Image.open(io.BytesIO(thumb.content)).size) == 600

    second = admin_client.post(
        f"/api/parts/{part['id']}/attachments",
        files={"file": ("otra.png", _png(), "image/png")},
        data={"kind": "photo"},
    ).json()
    assert second["is_primary"] is False
    admin_client.post(f"/api/attachments/{second['id']}/primary")
    detail = admin_client.get(f"/api/parts/{part['id']}").json()
    assert detail["photo_url"] == second["thumb_url"]

    # Borrar la principal promueve otra
    admin_client.delete(f"/api/attachments/{second['id']}")
    detail = admin_client.get(f"/api/parts/{part['id']}").json()
    assert detail["photo_url"] == first["thumb_url"]


def test_datasheet_and_bad_photo(admin_client):
    part = make_part(admin_client)
    pdf = b"%PDF-1.4\n%fake\n"
    r = admin_client.post(
        f"/api/parts/{part['id']}/attachments",
        files={"file": ("ds.pdf", pdf, "application/pdf")},
        data={"kind": "datasheet"},
    )
    a = r.json()
    f = admin_client.get(a["url"])
    assert f.content == pdf and f.headers["content-type"] == "application/pdf"
    assert "inline" in f.headers["content-disposition"]

    bad = admin_client.post(
        f"/api/parts/{part['id']}/attachments",
        files={"file": ("x.pdf", pdf, "application/pdf")},
        data={"kind": "photo"},
    )
    assert bad.status_code == 400

    r = admin_client.post(
        f"/api/parts/{part['id']}/attachments/from-url", json={"url": "ftp://x.com/ds.pdf"}
    )
    assert r.status_code == 400


def test_labels_pdf(admin_client):
    part = make_part(admin_client, mpn="RC0805FR-0710KL")
    lot = intake(admin_client, part["id"], 50, purchase_date="2021-06-12")["lot"]
    loc = make_location(admin_client, "Cajón A1", code="ORG-A1")
    templates = admin_client.get("/api/labels/templates").json()
    assert {"ql-29x60", "ql-12x36", "a4-3x8"} <= {t["key"] for t in templates}
    for t in templates:
        r = admin_client.get(
            "/api/labels.pdf",
            params={"template": t["key"], "lots": lot["id"], "locations": loc["id"], "skip": 2},
        )
        assert r.status_code == 200, t["key"]
        assert r.content.startswith(b"%PDF")
    assert admin_client.get("/api/labels.pdf", params={"template": "nada"}).status_code == 400
    assert admin_client.get("/api/labels.pdf", params={"template": "a4-3x8"}).status_code == 400
