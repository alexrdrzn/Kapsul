"""Biblioteca HTTP de KiCad (API REST v1).

En KiCad: Preferencias → Gestionar bibliotecas de símbolos → agregar el archivo
`.kicad_httplib` que genera Kapsul. KiCad consulta:

    {root_url}/v1/                       → comprobación
    {root_url}/v1/categories.json        → categorías
    {root_url}/v1/parts/category/{id}.json → piezas de una categoría
    {root_url}/v1/parts/{id}.json        → detalle (símbolo y campos)

con `Authorization: Token <token>`. Se expone todo el catálogo, también lo que está en
cero: la biblioteca nunca debe impedir diseñar; la descripción dice cuánto hay.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import DB, require
from app.core.config import get_settings
from app.core.permissions import Perm
from app.models import Attachment, AttachmentKind, Category, Part, User
from app.services.catalog import resolved_footprint, resolved_symbol, stock_totals
from app.services.units import kicad_value

router = APIRouter(prefix="/kicad/v1", tags=["kicad-http"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]


def _flag(value: bool) -> str:
    return "True" if value else "False"


def _qty(value: Any) -> str:
    text = f"{value:f}" if hasattr(value, "is_finite") else str(value)
    return text.rstrip("0").rstrip(".") if "." in text else text


def _part_name(p: Part) -> str:
    """Nombre único y estable para KiCad: «10k 0805 (P-000001)»."""
    value = kicad_value(p.params or {}, p.category.param_template, p.category.ref_prefix)
    base = value or p.name
    if p.package and p.package.name not in base:
        base = f"{base} {p.package.name}"
    name = f"{base} ({p.code})"
    # KiCad no admite ':' ni '/' en el nombre de un elemento de biblioteca.
    return name.replace(":", "-").replace("/", "-")


def _usable(p: Part) -> bool:
    return bool(resolved_symbol(p))


def _parts_query():
    return select(Part).options(
        selectinload(Part.category), selectinload(Part.package), selectinload(Part.manufacturer)
    )


@router.get("")
@router.get("/", include_in_schema=False)
def root(_: Viewer) -> dict[str, str]:
    return {"categories": "", "parts": ""}


@router.get("/categories.json")
def categories(db: DB, _: Viewer) -> list[dict[str, str]]:
    cats = {c.id: c for c in db.scalars(select(Category))}
    used = {
        p.category_id
        for p in db.scalars(_parts_query().where(Part.category_id.in_(cats)))
        if _usable(p)
    }

    def label(c: Category) -> str:
        parent = cats.get(c.parent_id) if c.parent_id else None
        return f"{parent.name} / {c.name}" if parent else c.name

    return [
        {"id": str(c.id), "name": label(c), "description": c.family.name if c.family else ""}
        for c in sorted((cats[i] for i in used), key=label)
    ]


@router.get("/parts/category/{category_id}.json")
def parts_in_category(category_id: int, db: DB, _: Viewer) -> list[dict[str, str]]:
    parts = [
        p
        for p in db.scalars(
            _parts_query().where(Part.category_id == category_id).order_by(Part.name)
        )
        if _usable(p)
    ]
    totals = stock_totals(db, [p.id for p in parts])
    out = []
    for p in parts:
        stock = totals.get(p.id, (0, 0))[0]
        unit = "pzas" if p.unit == "pcs" else p.unit
        description = p.description or p.name
        out.append(
            {
                "id": str(p.id),
                "name": _part_name(p),
                "description": f"[{_qty(stock)} {unit} en stock] {description}",
            }
        )
    out.sort(key=lambda d: d["name"].lower())
    return out


@router.get("/parts/{part_id}.json")
def part(part_id: int, request: Request, db: DB, _: Viewer) -> dict[str, Any]:
    p = db.scalar(_parts_query().where(Part.id == part_id))
    if p is None or not _usable(p):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pieza no encontrada")
    base = (get_settings().public_url or str(request.base_url)).rstrip("/")
    datasheet = db.scalar(
        select(Attachment)
        .where(Attachment.part_id == p.id, Attachment.kind == AttachmentKind.DATASHEET)
        .order_by(Attachment.is_primary.desc(), Attachment.id)
        .limit(1)
    )
    value = kicad_value(p.params or {}, p.category.param_template, p.category.ref_prefix)

    def field(v: str, visible: bool = False) -> dict[str, str]:
        return {"value": v, "visible": _flag(visible)}

    fields = {
        "value": field(value or p.name, visible=True),
        "footprint": field(resolved_footprint(p)),
        "datasheet": field(f"{base}/api/attachments/{datasheet.id}/file" if datasheet else ""),
        "description": field(p.description or p.name),
        "keywords": field(" ".join([*(p.tags or []), p.mpn or ""]).strip()),
        "KAPSUL_ID": field(p.code),
    }
    if p.mpn:
        fields["MPN"] = field(p.mpn)
    if p.manufacturer:
        fields["Manufacturer"] = field(p.manufacturer.name)
    return {
        "id": str(p.id),
        "name": _part_name(p),
        "symbolIdStr": resolved_symbol(p),
        "exclude_from_bom": "False",
        "exclude_from_board": "False",
        "exclude_from_sim": "False",
        "fields": fields,
    }
