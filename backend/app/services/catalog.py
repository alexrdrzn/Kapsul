"""Lógica del catálogo: serialización de piezas, búsqueda y duplicados."""

import json
import re
from decimal import Decimal

from sqlalchemy import Select, and_, cast, func, literal, or_, select
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH
from sqlalchemy.orm import Session

from app.models import (
    Attachment,
    AttachmentKind,
    Category,
    KicadFootprint,
    KicadSymbol,
    Lot,
    Manufacturer,
    Package,
    Part,
    PartSupplierLink,
)
from app.schemas.catalog import (
    AttachmentOut,
    CategoryBrief,
    LotBrief,
    PackageBrief,
    PartDetail,
    PartSummary,
    SupplierLinkOut,
)
from app.services.locations import location_paths
from app.services.units import ValueParseError, parse_quantity, primary_value

# --- Stock ---------------------------------------------------------------------------


def stock_totals(db: Session, part_ids: list[int]) -> dict[int, tuple[Decimal, int]]:
    if not part_ids:
        return {}
    rows = db.execute(
        select(Lot.part_id, func.coalesce(func.sum(Lot.quantity), 0), func.count(Lot.id))
        .where(Lot.part_id.in_(part_ids))
        .group_by(Lot.part_id)
    )
    return {pid: (Decimal(total), count) for pid, total, count in rows}


def stock_status(stock: Decimal, min_stock: Decimal) -> str:
    if stock <= 0:
        return "out"
    if min_stock > 0 and stock <= min_stock:
        return "low"
    return "ok"


def primary_photos(db: Session, part_ids: list[int]) -> dict[int, int]:
    """id del adjunto de la foto principal de cada pieza (o la primera foto)."""
    if not part_ids:
        return {}
    rows = db.execute(
        select(Attachment.part_id, Attachment.id)
        .where(Attachment.part_id.in_(part_ids), Attachment.kind == AttachmentKind.PHOTO)
        .order_by(Attachment.part_id, Attachment.is_primary.desc(), Attachment.id)
    )
    result: dict[int, int] = {}
    for pid, aid in rows:
        result.setdefault(pid, aid)
    return result


# --- Serialización ----------------------------------------------------------------


def category_brief(c: Category) -> CategoryBrief:
    return CategoryBrief(
        id=c.id,
        name=c.name,
        ref_prefix=c.ref_prefix,
        icon=c.icon,
        family_id=c.family_id,
        family_name=c.family.name,
        color=c.family.color,
    )


def attachment_out(a: Attachment) -> AttachmentOut:
    return AttachmentOut(
        id=a.id,
        kind=a.kind,
        filename=a.filename,
        content_type=a.content_type,
        size=a.size,
        is_primary=a.is_primary,
        source_url=a.source_url,
        url=f"/api/attachments/{a.id}/file",
        thumb_url=f"/api/attachments/{a.id}/thumb" if a.kind == AttachmentKind.PHOTO else None,
        created_at=a.created_at,
    )


def summaries(db: Session, parts: list[Part]) -> list[PartSummary]:
    ids = [p.id for p in parts]
    totals = stock_totals(db, ids)
    photos = primary_photos(db, ids)
    out = []
    for p in parts:
        stock, lot_count = totals.get(p.id, (Decimal(0), 0))
        out.append(
            PartSummary(
                id=p.id,
                code=p.code,
                name=p.name,
                description=p.description,
                mpn=p.mpn,
                manufacturer=p.manufacturer.name if p.manufacturer else "",
                category=category_brief(p.category),
                package=PackageBrief(
                    id=p.package.id, name=p.package.name, mounting=p.package.mounting
                )
                if p.package
                else None,
                value=primary_value(p.params, p.category.param_template),
                params=p.params,
                unit=p.unit,
                stock=stock,
                min_stock=Decimal(p.min_stock),
                stock_status=stock_status(stock, Decimal(p.min_stock)),
                lot_count=lot_count,
                photo_url=f"/api/attachments/{photos[p.id]}/thumb" if p.id in photos else None,
                tags=p.tags,
            )
        )
    return out


def lot_brief(lot: Lot, paths: dict[int, str]) -> LotBrief:
    return LotBrief(
        id=lot.id,
        code=lot.code,
        location_id=lot.location_id,
        location_code=lot.location.code if lot.location else None,
        location_path=paths.get(lot.location_id) if lot.location_id else None,
        supplier_id=lot.supplier_id,
        supplier_name=lot.supplier.name if lot.supplier else None,
        source=lot.source,
        purchase_date=lot.purchase_date,
        initial_quantity=lot.initial_quantity,
        quantity=lot.quantity,
        unit_price=lot.unit_price,
        currency=lot.currency,
        order_ref=lot.order_ref,
        expires_on=lot.expires_on,
        opened_at=lot.opened_at,
        approximate=lot.approximate,
        notes=lot.notes,
        created_at=lot.created_at,
    )


def part_detail(db: Session, p: Part) -> PartDetail:
    summary = summaries(db, [p])[0]
    lots = list(
        db.scalars(
            select(Lot)
            .where(Lot.part_id == p.id)
            .order_by(Lot.quantity == 0, Lot.purchase_date.desc().nulls_last(), Lot.id.desc())
        )
    )
    attachments = list(
        db.scalars(
            select(Attachment)
            .where(Attachment.part_id == p.id)
            .order_by(Attachment.kind, Attachment.is_primary.desc(), Attachment.id)
        )
    )
    paths = location_paths(db)
    priced = [lot for lot in lots if lot.unit_price is not None]
    last = max(
        priced, key=lambda lot: (lot.purchase_date or lot.created_at.date(), lot.id), default=None
    )
    symbol, footprint = resolved_symbol(p), resolved_footprint(p)
    return PartDetail(
        **summary.model_dump(),
        manufacturer_id=p.manufacturer_id,
        category_id=p.category_id,
        package_id=p.package_id,
        symbol=symbol,
        footprint=footprint,
        symbol_found=kicad_exists(db, KicadSymbol, symbol),
        footprint_found=kicad_exists(db, KicadFootprint, footprint),
        symbol_override=p.symbol_override,
        footprint_override=p.footprint_override,
        lifecycle=p.lifecycle,
        alert_enabled=p.alert_enabled,
        msl=p.msl,
        esd_sensitive=p.esd_sensitive,
        rohs=p.rohs,
        notes=p.notes,
        supplier_links=[
            SupplierLinkOut(
                id=link.id,
                supplier_id=link.supplier_id,
                supplier_name=link.supplier.name,
                sku=link.sku,
                url=link.url,
            )
            for link in p.supplier_links
        ],
        attachments=[attachment_out(a) for a in attachments],
        lots=[lot_brief(lot, paths) for lot in lots],
        last_price=last.unit_price if last else None,
        last_currency=last.currency if last else None,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


def resolved_symbol(p: Part) -> str:
    """Símbolo KiCad efectivo: el propio de la pieza o el de su categoría."""
    return p.symbol_override or p.category.default_symbol


def resolved_footprint(p: Part) -> str:
    """Footprint KiCad efectivo: el propio o el del encapsulado para su prefijo."""
    if p.footprint_override:
        return p.footprint_override
    return p.package.footprint_for(p.category.ref_prefix) if p.package else ""


def kicad_exists(db: Session, model: type, full_id: str) -> bool | None:
    """¿Existe en las bibliotecas indexadas? None si aún no se han sincronizado."""
    if not full_id:
        return None
    if db.scalar(select(model.id).limit(1)) is None:
        return None
    return db.scalar(select(model.id).where(model.full_id == full_id)) is not None


# --- Búsqueda -----------------------------------------------------------------------

_CODE = re.compile(r"^[PpLl]-?0*(\d+)$")


def _category_ids_with_descendants(db: Session, category_id: int) -> list[int]:
    rows = db.execute(select(Category.id, Category.parent_id)).all()
    children: dict[int | None, list[int]] = {}
    for cid, parent in rows:
        children.setdefault(parent, []).append(cid)
    result, stack = [], [category_id]
    while stack:
        c = stack.pop()
        if c in result:
            continue
        result.append(c)
        stack.extend(children.get(c, []))
    return result


def _token_condition(token: str):
    """Un término de búsqueda: coincide por texto o, si parece un valor, por parámetro."""
    like = f"%{token}%"
    conds = [
        Part.name.ilike(like),
        Part.mpn.ilike(like),
        Part.description.ilike(like),
        Part.notes.ilike(like),
        Part.manufacturer.has(Manufacturer.name.ilike(like)),
        Part.package.has(Package.name.ilike(like)),
        Part.category.has(Category.name.ilike(like)),
        func.array_to_string(Part.tags, " ").ilike(like),
        Part.supplier_links.any(PartSupplierLink.sku.ilike(like)),
    ]
    m = _CODE.match(token)
    if m and token[0] in "Pp":
        conds.append(Part.id == int(m.group(1)))

    # "10k", "100nF", "4k7": compara contra los parámetros numéricos (±0.1 %).
    unit_match = re.match(r"^(.*?)(Ω|ohm|F|H|V|A|W|Hz)$", token, re.IGNORECASE)
    candidates = [(token, None)]
    if unit_match and unit_match.group(1):
        unit = unit_match.group(2)
        unit = {"ohm": "Ω"}.get(unit.lower(), unit)
        candidates.append((unit_match.group(1), "Hz" if unit.lower() == "hz" else unit))
    for txt, unit in candidates:
        try:
            value = parse_quantity(txt)
        except ValueParseError:
            continue
        if value == 0:
            continue
        lo, hi = sorted((value * 0.999, value * 1.001))
        path = "$.* ? (@.value >= $lo && @.value <= $hi" + (" && @.unit == $u)" if unit else ")")
        vars_ = {"lo": lo, "hi": hi} | ({"u": unit} if unit else {})
        conds.append(
            func.jsonb_path_exists(
                Part.params, cast(literal(path), JSONPATH), cast(literal(json.dumps(vars_)), JSONB)
            )
        )
    return or_(*conds)


def search_parts(
    db: Session,
    *,
    q: str = "",
    category_id: int | None = None,
    family_id: int | None = None,
    package_id: int | None = None,
    mounting: str | None = None,
    location_ids: set[int] | None = None,
    stock: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Part], int]:
    stmt: Select = select(Part)
    tokens = [t for t in re.split(r"\s+", q.strip()) if t]
    for token in tokens:
        stmt = stmt.where(_token_condition(token))
    if category_id:
        stmt = stmt.where(Part.category_id.in_(_category_ids_with_descendants(db, category_id)))
    if family_id:
        stmt = stmt.where(Part.category.has(Category.family_id == family_id))
    if package_id:
        stmt = stmt.where(Part.package_id == package_id)
    if mounting:
        stmt = stmt.where(Part.package.has(Package.mounting == mounting))
    if location_ids is not None:
        stmt = stmt.where(
            Part.id.in_(
                select(Lot.part_id).where(Lot.location_id.in_(location_ids), Lot.quantity > 0)
            )
        )
    if stock:
        total = (
            select(func.coalesce(func.sum(Lot.quantity), 0))
            .where(Lot.part_id == Part.id)
            .scalar_subquery()
        )
        if stock == "out":
            stmt = stmt.where(total <= 0)
        elif stock == "low":
            stmt = stmt.where(and_(total > 0, Part.min_stock > 0, total <= Part.min_stock))
        elif stock == "in":
            stmt = stmt.where(total > 0)

    total_count = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    if tokens:
        joined = " ".join(tokens)
        stmt = stmt.order_by(
            func.greatest(
                func.similarity(Part.name, joined), func.similarity(Part.mpn, joined)
            ).desc(),
            Part.name,
        )
    else:
        stmt = stmt.order_by(Part.updated_at.desc())
    parts = list(db.scalars(stmt.limit(limit).offset(offset)).unique())
    return parts, total_count


# --- Duplicados ------------------------------------------------------------------------


def _norm_mpn(mpn: str) -> str:
    return re.sub(r"[\s\-_./]", "", mpn).upper()


def find_duplicates(
    db: Session,
    *,
    name: str,
    mpn: str,
    category_id: int,
    package_id: int | None,
    params: dict,
    exclude_id: int | None = None,
) -> list[tuple[Part, str]]:
    """Piezas que probablemente son la misma. Devuelve (pieza, motivo)."""
    found: dict[int, tuple[Part, str]] = {}

    def add(parts, reason: str) -> None:
        for p in parts:
            if p.id != exclude_id and p.id not in found:
                found[p.id] = (p, reason)

    if mpn.strip():
        norm = _norm_mpn(mpn)
        add(
            db.scalars(
                select(Part).where(
                    func.upper(func.regexp_replace(Part.mpn, r"[\s\-_./]", "", "g")) == norm
                )
            ).unique(),
            "Mismo número de parte (MPN)",
        )

    # Mismos valores numéricos, misma categoría y mismo encapsulado (pasivos típicos).
    numeric = {k: v["value"] for k, v in params.items() if isinstance(v.get("value"), int | float)}
    if numeric and package_id:
        stmt = select(Part).where(Part.category_id == category_id, Part.package_id == package_id)
        for key, value in numeric.items():
            lo, hi = sorted((value * 0.999, value * 1.001))
            stmt = stmt.where(Part.params[key]["value"].as_float().between(lo, hi))
        add(db.scalars(stmt).unique(), "Mismos valores y encapsulado")

    if name.strip():
        add(
            db.scalars(
                select(Part)
                .where(Part.category_id == category_id, func.similarity(Part.name, name) > 0.6)
                .limit(5)
            ).unique(),
            "Nombre muy parecido en la misma categoría",
        )
    return list(found.values())
