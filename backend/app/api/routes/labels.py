from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import DB, require
from app.api.utils import bad_request
from app.core.config import get_settings
from app.core.permissions import Perm
from app.models import Location, Lot, Part, User
from app.services.labels import TEMPLATES, LabelItem, render_pdf
from app.services.locations import location_paths
from app.services.units import primary_value

router = APIRouter(tags=["etiquetas"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]


class TemplateOut(BaseModel):
    key: str
    name: str
    width_mm: float
    height_mm: float
    per_page: int | None


@router.get("/labels/templates", response_model=list[TemplateOut])
def list_templates(_: Viewer) -> list[TemplateOut]:
    return [
        TemplateOut(
            key=t.key,
            name=t.name,
            width_mm=t.label_w,
            height_mm=t.label_h,
            per_page=t.cols * t.rows if t.page else None,
        )
        for t in TEMPLATES.values()
    ]


def _ids(raw: str) -> list[int]:
    try:
        return [int(x) for x in raw.split(",") if x.strip()]
    except ValueError:
        raise bad_request("Lista de ids inválida") from None


def _part_lines(part: Part) -> tuple[str, str]:
    value = primary_value(part.params, part.category.param_template)
    title = value or part.name
    sub = " · ".join(
        x
        for x in (
            part.name if value else "",
            part.mpn,
            part.package.name if part.package else "",
        )
        if x
    )
    return title, sub


@router.get("/labels.pdf", response_class=Response)
def labels_pdf(
    request: Request,
    db: DB,
    _: Viewer,
    template: str = Query("a4-3x8"),
    lots: str = "",
    locations: str = "",
    parts: str = "",
    skip: int = Query(0, ge=0, le=200, description="Etiquetas ya usadas de la hoja"),
    copies: int = Query(1, ge=1, le=50),
) -> Response:
    if template not in TEMPLATES:
        raise bad_request("Plantilla desconocida")
    base = (get_settings().public_url or str(request.base_url)).rstrip("/")

    def qr_url(kind: str, code: str) -> str:
        # En mayúsculas el QR usa el modo alfanumérico: menos denso y más fácil de leer
        # en etiquetas pequeñas. El dominio y nuestras rutas no distinguen mayúsculas.
        return f"{base}/{kind}/{code}".upper()

    items: list[LabelItem] = []

    for lot in db.scalars(select(Lot).where(Lot.id.in_(_ids(lots))).order_by(Lot.id)):
        title, sub = _part_lines(lot.part)
        qty = f"{lot.initial_quantity.normalize():f} {lot.part.unit}"
        date_txt = lot.purchase_date.strftime("%d/%m/%Y") if lot.purchase_date else ""
        items.append(
            LabelItem(
                url=qr_url("l", lot.code),
                code=lot.code,
                title=title,
                subtitle=sub,
                detail=" · ".join(x for x in (date_txt, qty) if x),
                letter=lot.part.category.ref_prefix,
                color=lot.part.category.family.color,
            )
        )
    for part in db.scalars(select(Part).where(Part.id.in_(_ids(parts))).order_by(Part.id)).unique():
        title, sub = _part_lines(part)
        items.append(
            LabelItem(
                url=qr_url("p", part.code),
                code=part.code,
                title=title,
                subtitle=sub,
                letter=part.category.ref_prefix,
                color=part.category.family.color,
            )
        )
    paths = location_paths(db)
    for loc in db.scalars(
        select(Location).where(Location.id.in_(_ids(locations))).order_by(Location.code)
    ):
        items.append(
            LabelItem(
                url=qr_url("u", loc.code),
                code=loc.code,
                title=loc.name,
                detail=paths[loc.id],
            )
        )
    if not items:
        raise bad_request("No hay nada que imprimir")
    pdf = render_pdf(items * copies, template, skip)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="etiquetas-kapsul.pdf"'},
    )
