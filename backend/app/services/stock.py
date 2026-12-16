"""Movimientos de stock. Única forma de cambiar cantidades o ubicaciones de un lote.

Cada operación bloquea las filas de los lotes (SELECT … FOR UPDATE), escribe uno o
varios movimientos con el mismo batch_id y actualiza lots.quantity en la misma
transacción. La base de datos impide cantidades negativas.
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Location, Lot, LotSource, Movement, MovementKind, Part, Supplier, User


class StockError(ValueError):
    pass


def _q(value: Decimal | float | int) -> Decimal:
    return Decimal(value).quantize(Decimal("0.001"))


def _fmt(value: Decimal) -> str:
    return f"{value.normalize():f}"


def _lock_lot(db: Session, lot_id: int) -> Lot:
    lot = db.scalar(select(Lot).where(Lot.id == lot_id).with_for_update(of=Lot))
    if lot is None:
        raise StockError("Lote no encontrado")
    return lot


def _movement(
    db: Session,
    lot: Lot,
    kind: MovementKind,
    delta: Decimal,
    batch: uuid.UUID,
    user: User | None,
    note: str = "",
    from_location_id: int | None = None,
    to_location_id: int | None = None,
    reverses_id: int | None = None,
    project_id: int | None = None,
) -> Movement:
    new_qty = _q(lot.quantity) + _q(delta)
    if new_qty < 0:
        raise StockError(
            f"El lote {lot.code} solo tiene {_fmt(_q(lot.quantity))}; no se pueden sacar "
            f"{_fmt(-_q(delta))}"
        )
    lot.quantity = new_qty
    m = Movement(
        lot=lot,
        kind=kind,
        delta=_q(delta),
        batch_id=batch,
        user_id=user.id if user else None,
        note=note,
        from_location_id=from_location_id,
        to_location_id=to_location_id,
        reverses_id=reverses_id,
        project_id=project_id,
    )
    db.add(m)
    return m


def intake(
    db: Session,
    user: User | None,
    *,
    part: Part,
    quantity: Decimal,
    location: Location | None,
    supplier: Supplier | None = None,
    source: LotSource = LotSource.PURCHASE,
    purchase_date: date | None = None,
    unit_price: Decimal | None = None,
    currency: str = "MXN",
    order_ref: str = "",
    expires_on: date | None = None,
    approximate: bool = False,
    notes: str = "",
) -> tuple[Lot, Movement]:
    if quantity <= 0:
        raise StockError("La cantidad debe ser mayor que cero")
    lot = Lot(
        part=part,
        location=location,
        supplier=supplier,
        source=source,
        purchase_date=purchase_date,
        initial_quantity=_q(quantity),
        quantity=Decimal(0),
        unit_price=unit_price,
        currency=currency.upper(),
        order_ref=order_ref,
        expires_on=expires_on,
        approximate=approximate,
        notes=notes,
    )
    db.add(lot)
    db.flush()
    m = _movement(
        db,
        lot,
        MovementKind.INTAKE,
        quantity,
        uuid.uuid4(),
        user,
        to_location_id=location.id if location else None,
    )
    db.flush()
    return lot, m


def consume(
    db: Session,
    user: User | None,
    *,
    quantity: Decimal,
    part_id: int | None = None,
    lot_id: int | None = None,
    note: str = "",
    batch: uuid.UUID | None = None,
    project_id: int | None = None,
) -> list[Movement]:
    """Saca piezas de un lote concreto o, si no se indica, de los lotes de la pieza (FIFO).

    FIFO: primero los que caducan antes, luego los comprados antes. `batch` permite
    agrupar varias piezas en una sola operación (p. ej. armar placas de un proyecto).
    """
    if quantity <= 0:
        raise StockError("La cantidad debe ser mayor que cero")
    batch = batch or uuid.uuid4()
    extra = {"project_id": project_id}
    if lot_id is not None:
        lot = _lock_lot(db, lot_id)
        return [_movement(db, lot, MovementKind.CONSUME, -quantity, batch, user, note, **extra)]
    if part_id is None:
        raise StockError("Indica la pieza o el lote")
    lots = list(
        db.scalars(
            select(Lot)
            .where(Lot.part_id == part_id, Lot.quantity > 0)
            .order_by(
                Lot.expires_on.asc().nulls_last(),
                Lot.purchase_date.asc().nulls_last(),
                Lot.id,
            )
            .with_for_update(of=Lot)
        )
    )
    available = sum((_q(lot.quantity) for lot in lots), Decimal(0))
    if available < quantity:
        raise StockError(f"Solo hay {_fmt(available)} disponibles")
    movements, remaining = [], _q(quantity)
    for lot in lots:
        if remaining <= 0:
            break
        take = min(_q(lot.quantity), remaining)
        movements.append(
            _movement(db, lot, MovementKind.CONSUME, -take, batch, user, note, **extra)
        )
        remaining -= take
    return movements


def return_to_lot(
    db: Session, user: User | None, *, lot_id: int, quantity: Decimal, note: str = ""
) -> Movement:
    if quantity <= 0:
        raise StockError("La cantidad debe ser mayor que cero")
    lot = _lock_lot(db, lot_id)
    return _movement(db, lot, MovementKind.RETURN, quantity, uuid.uuid4(), user, note)


def adjust(
    db: Session, user: User | None, *, lot_id: int, new_quantity: Decimal, note: str = ""
) -> Movement | None:
    """Corrige la cantidad tras un conteo físico. Devuelve None si no hay diferencia."""
    if new_quantity < 0:
        raise StockError("La cantidad no puede ser negativa")
    lot = _lock_lot(db, lot_id)
    delta = _q(new_quantity) - _q(lot.quantity)
    if delta == 0:
        return None
    return _movement(db, lot, MovementKind.ADJUST, delta, uuid.uuid4(), user, note)


def scrap(
    db: Session, user: User | None, *, lot_id: int, quantity: Decimal, note: str = ""
) -> Movement:
    if quantity <= 0:
        raise StockError("La cantidad debe ser mayor que cero")
    lot = _lock_lot(db, lot_id)
    return _movement(db, lot, MovementKind.SCRAP, -quantity, uuid.uuid4(), user, note)


def transfer(
    db: Session, user: User | None, *, lot_id: int, location: Location | None, note: str = ""
) -> Movement:
    lot = _lock_lot(db, lot_id)
    new_id = location.id if location else None
    if lot.location_id == new_id:
        raise StockError("El lote ya está en esa ubicación")
    m = _movement(
        db,
        lot,
        MovementKind.TRANSFER,
        Decimal(0),
        uuid.uuid4(),
        user,
        note,
        from_location_id=lot.location_id,
        to_location_id=new_id,
    )
    lot.location_id = new_id
    return m


def undo(db: Session, user: User | None, *, batch_id: uuid.UUID) -> list[Movement]:
    """Deshace una operación completa creando los movimientos inversos.

    Deshacer un ingreso borra el lote si no tuvo otros movimientos.
    """
    originals = list(
        db.scalars(
            select(Movement)
            .where(Movement.batch_id == batch_id, Movement.reverses_id.is_(None))
            .order_by(Movement.id)
        )
    )
    if not originals:
        raise StockError("Operación no encontrada")
    already = db.scalar(
        select(func.count(Movement.id)).where(Movement.reverses_id.in_([m.id for m in originals]))
    )
    if already:
        raise StockError("Esta operación ya se deshizo")

    # Ingreso sin más movimientos: se elimina el lote completo.
    if len(originals) == 1 and originals[0].kind == MovementKind.INTAKE:
        lot = _lock_lot(db, originals[0].lot_id)
        others = db.scalar(
            select(func.count(Movement.id)).where(
                Movement.lot_id == lot.id, Movement.id != originals[0].id
            )
        )
        if others == 0:
            db.delete(originals[0])
            db.flush()
            db.delete(lot)
            return []

    new_batch = uuid.uuid4()
    reversed_ = []
    for m in originals:
        lot = _lock_lot(db, m.lot_id)
        if m.kind == MovementKind.TRANSFER:
            if lot.location_id != m.to_location_id:
                raise StockError(f"El lote {lot.code} ya se movió otra vez")
            rev = _movement(
                db,
                lot,
                MovementKind.TRANSFER,
                Decimal(0),
                new_batch,
                user,
                "Deshacer",
                from_location_id=m.to_location_id,
                to_location_id=m.from_location_id,
                reverses_id=m.id,
            )
            lot.location_id = m.from_location_id
        else:
            rev = _movement(
                db,
                lot,
                m.kind,
                -_q(m.delta),
                new_batch,
                user,
                "Deshacer",
                reverses_id=m.id,
                project_id=m.project_id,
            )
        reversed_.append(rev)
    return reversed_
