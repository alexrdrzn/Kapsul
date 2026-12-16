"""Inventario: ubicaciones, lotes (cada compra) y movimientos (libro de stock)."""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.catalog import Part, Supplier, _enum


class LocationKind(enum.StrEnum):
    ROOM = "room"  # taller
    CABINET = "cabinet"  # organizador ORG-64, caja HDX
    DRAWER = "drawer"  # cajón / nivel
    BIN = "bin"  # bandeja Gridfinity
    COMPARTMENT = "compartment"
    OTHER = "other"


class Location(Base, TimestampMixin):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="RESTRICT"), index=True
    )
    # Código corto e impreso en la etiqueta, p. ej. "ORG-A3" o "HDX-1-B2".
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[LocationKind] = mapped_column(
        _enum(LocationKind, "location_kind"), default=LocationKind.OTHER
    )
    # Distribución para el mapa visual.
    # Contenedor: {"cols": 8, "rows": 8}. Hijo: {"x": 0, "y": 0, "w": 1, "h": 1}.
    layout: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")

    parent: Mapped["Location | None"] = relationship(remote_side="Location.id")


class LotSource(enum.StrEnum):
    PURCHASE = "purchase"
    SAMPLE = "sample"
    SALVAGED = "salvaged"  # recuperada / desoldada
    GIFT = "gift"
    UNKNOWN = "unknown"


class Lot(Base, TimestampMixin):
    """Un lote = una compra (o entrada) de una pieza. Las cantidades viven aquí."""

    __tablename__ = "lots"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="quantity_non_negative"),
        CheckConstraint("initial_quantity >= 0", name="initial_quantity_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    part_id: Mapped[int] = mapped_column(ForeignKey("parts.id", ondelete="RESTRICT"), index=True)
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="RESTRICT"), index=True
    )
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"))
    source: Mapped[LotSource] = mapped_column(
        _enum(LotSource, "lot_source"), default=LotSource.PURCHASE
    )
    purchase_date: Mapped[date | None] = mapped_column(Date)
    initial_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    # Caché de la suma de movimientos; se actualiza en la misma transacción.
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=0)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 5))
    currency: Mapped[str] = mapped_column(String(3), default="MXN")
    order_ref: Mapped[str] = mapped_column(String(120), default="")
    expires_on: Mapped[date | None] = mapped_column(Date)
    # Para piezas MSL: cuándo se abrió la bolsa sellada.
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Cantidad estimada (cinta cortada, carretes…).
    approximate: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")

    part: Mapped[Part] = relationship(lazy="joined")
    location: Mapped[Location | None] = relationship(lazy="joined")
    supplier: Mapped[Supplier | None] = relationship(lazy="joined")

    @property
    def code(self) -> str:
        return f"L-{self.id:06d}"


class MovementKind(enum.StrEnum):
    INTAKE = "intake"
    CONSUME = "consume"
    RETURN = "return"
    ADJUST = "adjust"
    TRANSFER = "transfer"
    SCRAP = "scrap"


class Movement(Base):
    """Registro inmutable de cada cambio de stock o de ubicación de un lote."""

    __tablename__ = "movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    lot_id: Mapped[int] = mapped_column(ForeignKey("lots.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[MovementKind] = mapped_column(_enum(MovementKind, "movement_kind"))
    # Positivo = entra, negativo = sale. 0 en traslados.
    delta: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=0)
    from_location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL")
    )
    to_location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL")
    )
    # Movimientos hechos en una sola operación (p. ej. un consumo FIFO que toca varios
    # lotes) comparten batch_id; se deshacen juntos.
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    # Movimiento que este deshace (si aplica).
    reverses_id: Mapped[int | None] = mapped_column(
        ForeignKey("movements.id", ondelete="RESTRICT"), unique=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Proyecto para el que se consumió (armado de placas).
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    lot: Mapped[Lot] = relationship()
