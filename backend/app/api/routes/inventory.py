"""Ubicaciones, lotes, movimientos, tablero y escaneo."""

import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import DB, require
from app.api.utils import bad_request, flush_or_409, get_or_404
from app.core.permissions import Perm
from app.models import Location, Lot, Movement, Part, Supplier, User
from app.schemas.catalog import LotBrief
from app.schemas.inventory import (
    AdjustIn,
    ConsumeIn,
    DashboardOut,
    GridIn,
    IntakeIn,
    LocationDetail,
    LocationIn,
    LocationOut,
    LotUpdate,
    LotWithPart,
    MovementOut,
    OperationOut,
    QuantityIn,
    ScanResult,
    TransferIn,
    UndoIn,
)
from app.services import stock
from app.services.audit import audit
from app.services.catalog import lot_brief, summaries
from app.services.locations import descendant_ids, location_paths
from app.services.units import primary_value

router = APIRouter(tags=["inventario"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]
LocationEditor = Annotated[User, Depends(require(Perm.LOCATION_EDIT))]
Intake = Annotated[User, Depends(require(Perm.STOCK_INTAKE))]
Consumer = Annotated[User, Depends(require(Perm.STOCK_CONSUME))]
Mover = Annotated[User, Depends(require(Perm.STOCK_TRANSFER))]
Adjuster = Annotated[User, Depends(require(Perm.STOCK_ADJUST))]


def _stock_error(e: stock.StockError) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(e))


# --- Ubicaciones -----------------------------------------------------------------------


def _location_rows(db: Session, locations: list[Location]) -> list[LocationOut]:
    paths = location_paths(db)
    ids = [loc.id for loc in locations]
    lots = dict(
        db.execute(
            select(Lot.location_id, func.count(Lot.id))
            .where(Lot.location_id.in_(ids), Lot.quantity > 0)
            .group_by(Lot.location_id)
        ).all()
    )
    children = dict(
        db.execute(
            select(Location.parent_id, func.count(Location.id))
            .where(Location.parent_id.in_(ids))
            .group_by(Location.parent_id)
        ).all()
    )
    return [
        LocationOut(
            id=loc.id,
            parent_id=loc.parent_id,
            code=loc.code,
            name=loc.name,
            kind=loc.kind,
            layout=loc.layout,
            notes=loc.notes,
            path=paths[loc.id],
            lot_count=lots.get(loc.id, 0),
            child_count=children.get(loc.id, 0),
        )
        for loc in locations
    ]


def _lots_with_part(db: Session, lots: list[Lot]) -> list[LotWithPart]:
    paths = location_paths(db)
    parts = {s.id: s for s in summaries(db, list({lot.part_id: lot.part for lot in lots}.values()))}
    return [
        LotWithPart(**lot_brief(lot, paths).model_dump(), part=parts[lot.part_id]) for lot in lots
    ]


def _check_parent(db: Session, loc_id: int | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    get_or_404(db, Location, parent_id, "Ubicación padre")
    if loc_id is not None and parent_id in descendant_ids(db, loc_id):
        raise bad_request("Una ubicación no puede quedar dentro de sí misma")


@router.get("/locations", response_model=list[LocationOut])
def list_locations(db: DB, _: Viewer) -> list[LocationOut]:
    return _location_rows(db, list(db.scalars(select(Location).order_by(Location.code))))


@router.get("/locations/{location_id}", response_model=LocationDetail)
def get_location(location_id: int, db: DB, _: Viewer) -> LocationDetail:
    loc = get_or_404(db, Location, location_id, "Ubicación")
    ancestors: list[Location] = []
    current = loc.parent
    while current is not None and len(ancestors) < 50:
        ancestors.insert(0, current)
        current = current.parent
    children = list(
        db.scalars(select(Location).where(Location.parent_id == loc.id).order_by(Location.code))
    )
    lots = list(
        db.scalars(
            select(Lot)
            .where(Lot.location_id == loc.id, Lot.quantity > 0)
            .order_by(Lot.part_id, Lot.id)
        )
    )
    row = _location_rows(db, [loc])[0]
    return LocationDetail(
        **row.model_dump(),
        ancestors=_location_rows(db, ancestors),
        children=_location_rows(db, children),
        lots=_lots_with_part(db, lots),
    )


@router.post("/locations", response_model=LocationOut, status_code=201)
def create_location(body: LocationIn, db: DB, user: LocationEditor) -> LocationOut:
    _check_parent(db, None, body.parent_id)
    code = body.code.strip()
    if code and not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$", code):
        raise bad_request("El código solo puede tener letras, números, punto, guion y guion bajo")
    loc = Location(**(body.model_dump() | {"code": code or f"tmp-{id(body)}"}))
    db.add(loc)
    flush_or_409(db, "Ya existe una ubicación con ese código")
    if not code:
        loc.code = f"U{loc.id:04d}"
        flush_or_409(db, "Ya existe una ubicación con ese código")
    audit(db, user, "create", "location", loc.id, body.model_dump(mode="json"))
    db.commit()
    return _location_rows(db, [loc])[0]


@router.post("/locations/{location_id}/grid", response_model=list[LocationOut], status_code=201)
def create_grid(location_id: int, body: GridIn, db: DB, user: LocationEditor) -> list[LocationOut]:
    """Crea los cajones de un organizador (p. ej. ORG-64) como ubicaciones hijas."""
    parent = get_or_404(db, Location, location_id, "Ubicación")
    if body.naming == "letter-number" and body.rows > 26:
        raise bad_request("Con letras solo caben 26 filas")
    created = []
    for r in range(body.rows):
        for c in range(body.cols):
            if body.naming == "letter-number":
                label = f"{chr(65 + r)}{c + 1}"
            else:
                label = f"{r * body.cols + c + 1:02d}"
            loc = Location(
                parent_id=parent.id,
                code=f"{parent.code}-{label}",
                name=label,
                kind=body.kind,
                layout={"x": c, "y": r, "w": 1, "h": 1},
            )
            db.add(loc)
            created.append(loc)
    parent.layout = {**parent.layout, "cols": body.cols, "rows": body.rows}
    flush_or_409(db, "Algunos códigos ya existen; ¿ya creaste esta cuadrícula?")
    audit(db, user, "create_grid", "location", parent.id, body.model_dump(mode="json"))
    db.commit()
    return _location_rows(db, created)


@router.patch("/locations/{location_id}", response_model=LocationOut)
def update_location(
    location_id: int, body: LocationIn, db: DB, user: LocationEditor
) -> LocationOut:
    loc = get_or_404(db, Location, location_id, "Ubicación")
    _check_parent(db, loc.id, body.parent_id)
    data = body.model_dump()
    if not data["code"].strip():
        data["code"] = loc.code
    for k, v in data.items():
        setattr(loc, k, v)
    flush_or_409(db, "Ya existe una ubicación con ese código")
    audit(db, user, "update", "location", loc.id, body.model_dump(mode="json"))
    db.commit()
    return _location_rows(db, [loc])[0]


@router.delete("/locations/{location_id}", status_code=204)
def delete_location(location_id: int, db: DB, user: LocationEditor) -> None:
    loc = get_or_404(db, Location, location_id, "Ubicación")
    if db.scalar(select(func.count(Location.id)).where(Location.parent_id == loc.id)):
        raise bad_request("La ubicación tiene ubicaciones dentro")
    if db.scalar(select(func.count(Lot.id)).where(Lot.location_id == loc.id, Lot.quantity > 0)):
        raise bad_request("La ubicación tiene piezas; trasládalas primero")
    # Los lotes vacíos que apuntaban aquí quedan sin ubicación.
    for lot in db.scalars(select(Lot).where(Lot.location_id == loc.id)):
        lot.location_id = None
    db.delete(loc)
    audit(db, user, "delete", "location", location_id, {"code": loc.code})
    db.commit()


# --- Movimientos ------------------------------------------------------------------------


def movement_rows(db: Session, movements: list[Movement]) -> list[MovementOut]:
    if not movements:
        return []
    paths = location_paths(db)
    users = dict(db.execute(select(User.id, User.display_name)).all())
    reversed_ids = set(
        db.scalars(
            select(Movement.reverses_id).where(Movement.reverses_id.in_([m.id for m in movements]))
        )
    )
    out = []
    for m in movements:
        lot = m.lot
        part = lot.part
        out.append(
            MovementOut(
                id=m.id,
                batch_id=m.batch_id,
                kind=m.kind,
                delta=m.delta,
                lot_id=lot.id,
                lot_code=lot.code,
                part_id=part.id,
                part_name=part.name,
                part_value=primary_value(part.params, part.category.param_template),
                unit=part.unit,
                from_location=paths.get(m.from_location_id) if m.from_location_id else None,
                to_location=paths.get(m.to_location_id) if m.to_location_id else None,
                user_name=users.get(m.user_id),
                note=m.note,
                reverses_id=m.reverses_id,
                reversed=m.id in reversed_ids,
                created_at=m.created_at,
            )
        )
    return out


def _operation(db: Session, movements: list[Movement], lot: Lot | None = None) -> OperationOut:
    db.commit()
    paths = location_paths(db) if lot else {}
    return OperationOut(
        batch_id=movements[0].batch_id if movements else None,
        movements=movement_rows(db, movements),
        lot=lot_brief(lot, paths) if lot else None,
    )


@router.get("/movements", response_model=list[MovementOut])
def list_movements(
    db: DB,
    _: Viewer,
    part_id: int | None = None,
    lot_id: int | None = None,
    project_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=500),
) -> list[MovementOut]:
    stmt = select(Movement).order_by(Movement.id.desc()).limit(limit)
    if project_id:
        stmt = stmt.where(Movement.project_id == project_id)
    if lot_id:
        stmt = stmt.where(Movement.lot_id == lot_id)
    if part_id:
        stmt = stmt.where(Movement.lot.has(Lot.part_id == part_id))
    return movement_rows(db, list(db.scalars(stmt)))


@router.post("/stock/intake", response_model=OperationOut, status_code=201)
def intake(body: IntakeIn, db: DB, user: Intake) -> OperationOut:
    part = get_or_404(db, Part, body.part_id, "Pieza")
    location = get_or_404(db, Location, body.location_id, "Ubicación") if body.location_id else None
    supplier = get_or_404(db, Supplier, body.supplier_id, "Proveedor") if body.supplier_id else None
    try:
        lot, m = stock.intake(
            db,
            user,
            part=part,
            quantity=body.quantity,
            location=location,
            supplier=supplier,
            source=body.source,
            purchase_date=body.purchase_date,
            unit_price=body.unit_price,
            currency=body.currency,
            order_ref=body.order_ref,
            expires_on=body.expires_on,
            approximate=body.approximate,
            notes=body.notes,
        )
    except stock.StockError as e:
        raise _stock_error(e) from None
    return _operation(db, [m], lot)


@router.post("/stock/consume", response_model=OperationOut)
def consume(body: ConsumeIn, db: DB, user: Consumer) -> OperationOut:
    try:
        ms = stock.consume(
            db,
            user,
            quantity=body.quantity,
            part_id=body.part_id,
            lot_id=body.lot_id,
            note=body.note,
        )
    except stock.StockError as e:
        raise _stock_error(e) from None
    return _operation(db, ms)


@router.post("/stock/return", response_model=OperationOut)
def return_stock(body: QuantityIn, db: DB, user: Consumer) -> OperationOut:
    try:
        m = stock.return_to_lot(
            db, user, lot_id=body.lot_id, quantity=body.quantity, note=body.note
        )
    except stock.StockError as e:
        raise _stock_error(e) from None
    return _operation(db, [m])


@router.post("/stock/adjust", response_model=OperationOut)
def adjust(body: AdjustIn, db: DB, user: Adjuster) -> OperationOut:
    try:
        m = stock.adjust(
            db, user, lot_id=body.lot_id, new_quantity=body.new_quantity, note=body.note
        )
    except stock.StockError as e:
        raise _stock_error(e) from None
    return _operation(db, [m] if m else [])


@router.post("/stock/scrap", response_model=OperationOut)
def scrap(body: QuantityIn, db: DB, user: Adjuster) -> OperationOut:
    try:
        m = stock.scrap(db, user, lot_id=body.lot_id, quantity=body.quantity, note=body.note)
    except stock.StockError as e:
        raise _stock_error(e) from None
    return _operation(db, [m])


@router.post("/stock/transfer", response_model=OperationOut)
def transfer(body: TransferIn, db: DB, user: Mover) -> OperationOut:
    location = get_or_404(db, Location, body.location_id, "Ubicación") if body.location_id else None
    try:
        m = stock.transfer(db, user, lot_id=body.lot_id, location=location, note=body.note)
    except stock.StockError as e:
        raise _stock_error(e) from None
    return _operation(db, [m])


@router.post("/stock/undo", response_model=OperationOut)
def undo(body: UndoIn, db: DB, user: Consumer) -> OperationOut:
    """Deshace una operación. Requiere además el permiso del tipo de operación original."""
    kinds = set(db.scalars(select(Movement.kind).where(Movement.batch_id == body.batch_id)))
    needed = {
        "intake": Perm.STOCK_INTAKE,
        "consume": Perm.STOCK_CONSUME,
        "return": Perm.STOCK_CONSUME,
        "transfer": Perm.STOCK_TRANSFER,
        "adjust": Perm.STOCK_ADJUST,
        "scrap": Perm.STOCK_ADJUST,
    }
    if any(needed[k] not in user.permissions for k in kinds):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No tienes permiso para deshacer esto")
    try:
        ms = stock.undo(db, user, batch_id=body.batch_id)
    except stock.StockError as e:
        raise _stock_error(e) from None
    return _operation(db, ms)


# --- Lotes ------------------------------------------------------------------------------


@router.get("/lots/{lot_id}", response_model=LotWithPart)
def get_lot(lot_id: int, db: DB, _: Viewer) -> LotWithPart:
    return _lots_with_part(db, [get_or_404(db, Lot, lot_id, "Lote")])[0]


@router.patch("/lots/{lot_id}", response_model=LotBrief)
def update_lot(lot_id: int, body: LotUpdate, db: DB, user: Intake) -> LotBrief:
    lot = get_or_404(db, Lot, lot_id, "Lote")
    if body.supplier_id:
        get_or_404(db, Supplier, body.supplier_id, "Proveedor")
    data = body.model_dump()
    data["currency"] = data["currency"].upper()
    for k, v in data.items():
        setattr(lot, k, v)
    audit(db, user, "update", "lot", lot.id, body.model_dump(mode="json"))
    db.commit()
    return lot_brief(lot, location_paths(db))


@router.get("/lots", response_model=list[LotWithPart])
def list_lots(
    db: DB,
    _: Viewer,
    expiring_days: int | None = Query(default=None, ge=0, le=3650),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[LotWithPart]:
    stmt = select(Lot).where(Lot.quantity > 0)
    if expiring_days is not None:
        stmt = stmt.where(
            Lot.expires_on.is_not(None),
            Lot.expires_on <= date.today() + timedelta(days=expiring_days),
        ).order_by(Lot.expires_on)
    else:
        stmt = stmt.order_by(Lot.id.desc())
    return _lots_with_part(db, list(db.scalars(stmt.limit(limit))))


# --- Tablero ------------------------------------------------------------------------------


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DB, _: Viewer) -> DashboardOut:
    total = (
        select(func.coalesce(func.sum(Lot.quantity), 0))
        .where(Lot.part_id == Part.id)
        .scalar_subquery()
    )
    low = list(
        db.scalars(
            select(Part)
            .where(Part.alert_enabled, Part.min_stock > 0, total <= Part.min_stock)
            .order_by(Part.name)
            .limit(20)
        ).unique()
    )
    expiring = list(
        db.scalars(
            select(Lot)
            .where(
                Lot.quantity > 0,
                Lot.expires_on.is_not(None),
                Lot.expires_on <= date.today() + timedelta(days=60),
            )
            .order_by(Lot.expires_on)
            .limit(20)
        )
    )
    value = {
        cur: Decimal(v).quantize(Decimal("0.01"))
        for cur, v in db.execute(
            select(Lot.currency, func.sum(Lot.quantity * Lot.unit_price))
            .where(Lot.unit_price.is_not(None), Lot.quantity > 0)
            .group_by(Lot.currency)
        )
    }
    recent = list(db.scalars(select(Movement).order_by(Movement.id.desc()).limit(10)))
    return DashboardOut(
        part_count=db.scalar(select(func.count(Part.id))),
        lot_count=db.scalar(select(func.count(Lot.id)).where(Lot.quantity > 0)),
        location_count=db.scalar(select(func.count(Location.id))),
        value_by_currency=value,
        low_stock=summaries(db, low),
        expiring=_lots_with_part(db, expiring),
        recent=movement_rows(db, recent),
    )


# --- Escaneo ---------------------------------------------------------------------------

_SCAN_PATH = re.compile(r"/(l|p|u)/([^/?#]+)/?$", re.IGNORECASE)
_SCAN_CODE = re.compile(r"^([LP])-?0*(\d+)$", re.IGNORECASE)


@router.get("/scan/resolve", response_model=ScanResult)
def resolve_scan(db: DB, _: Viewer, code: str = Query(min_length=1, max_length=500)) -> ScanResult:
    """Interpreta lo escaneado: URL de una etiqueta, código de lote/pieza o de ubicación."""
    text = code.strip()
    kind_hint = None
    m = _SCAN_PATH.search(urlparse(text).path if "://" in text else text)
    if m:
        kind_hint, text = m.group(1).lower(), m.group(2)

    if kind_hint in (None, "l", "p"):
        m = _SCAN_CODE.match(text)
        if m:
            obj_id = int(m.group(2))
            if m.group(1).upper() == "L" and (lot := db.get(Lot, obj_id)):
                return ScanResult(kind="lot", id=lot.id, code=lot.code)
            if m.group(1).upper() == "P" and (part := db.get(Part, obj_id)):
                return ScanResult(kind="part", id=part.id, code=part.code)
    if kind_hint in (None, "u"):
        loc = db.scalar(select(Location).where(func.lower(Location.code) == text.lower()))
        if loc:
            return ScanResult(kind="location", id=loc.id, code=loc.code)
    raise HTTPException(status.HTTP_404_NOT_FOUND, f"No reconozco el código «{code}»")
