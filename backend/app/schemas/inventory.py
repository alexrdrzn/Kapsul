import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models import LocationKind, LotSource, MovementKind
from app.schemas.catalog import LotBrief, PartSummary

CODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,39}$"


class LocationIn(BaseModel):
    parent_id: int | None = None
    # Vacío = se genera automáticamente.
    code: str = Field(default="", max_length=40)
    name: str = Field(min_length=1, max_length=120)
    kind: LocationKind = LocationKind.OTHER
    layout: dict = {}
    notes: str = ""


class LocationOut(BaseModel):
    id: int
    parent_id: int | None
    code: str
    name: str
    kind: LocationKind
    layout: dict
    notes: str
    path: str
    lot_count: int  # lotes con stock directamente aquí
    child_count: int


class LocationDetail(LocationOut):
    ancestors: list[LocationOut]
    children: list[LocationOut]
    lots: list["LotWithPart"]


class GridIn(BaseModel):
    """Crea una cuadrícula de hijos: cajones de un organizador o bandejas Gridfinity."""

    cols: int = Field(ge=1, le=30)
    rows: int = Field(ge=1, le=30)
    kind: LocationKind = LocationKind.DRAWER
    # "letter-number" → A1, A2…  (fila con letra, columna con número)
    # "number" → 01, 02…
    naming: str = Field(default="letter-number", pattern="^(letter-number|number)$")


class LotWithPart(LotBrief):
    part: PartSummary


class IntakeIn(BaseModel):
    part_id: int
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    location_id: int | None = None
    supplier_id: int | None = None
    source: LotSource = LotSource.PURCHASE
    purchase_date: date | None = None
    unit_price: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="MXN", min_length=3, max_length=3)
    order_ref: str = ""
    expires_on: date | None = None
    approximate: bool = False
    notes: str = ""


class LotUpdate(BaseModel):
    """Datos del lote que no son cantidad ni ubicación (esas cambian con movimientos)."""

    supplier_id: int | None = None
    source: LotSource = LotSource.PURCHASE
    purchase_date: date | None = None
    unit_price: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="MXN", min_length=3, max_length=3)
    order_ref: str = ""
    expires_on: date | None = None
    opened_at: datetime | None = None
    approximate: bool = False
    notes: str = ""


class ConsumeIn(BaseModel):
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    part_id: int | None = None  # FIFO entre sus lotes
    lot_id: int | None = None  # o un lote concreto
    note: str = ""


class QuantityIn(BaseModel):
    lot_id: int
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    note: str = ""


class AdjustIn(BaseModel):
    lot_id: int
    new_quantity: Decimal = Field(ge=0, max_digits=12, decimal_places=3)
    note: str = ""


class TransferIn(BaseModel):
    lot_id: int
    location_id: int | None
    note: str = ""


class UndoIn(BaseModel):
    batch_id: uuid.UUID


class MovementOut(BaseModel):
    id: int
    batch_id: uuid.UUID
    kind: MovementKind
    delta: Decimal
    lot_id: int
    lot_code: str
    part_id: int
    part_name: str
    part_value: str
    unit: str
    from_location: str | None
    to_location: str | None
    user_name: str | None
    note: str
    reverses_id: int | None
    reversed: bool
    created_at: datetime


class OperationOut(BaseModel):
    """Resultado de una operación de stock: sirve para mostrar «Deshacer»."""

    batch_id: uuid.UUID | None
    movements: list[MovementOut]
    lot: LotBrief | None = None


class DashboardOut(BaseModel):
    part_count: int
    lot_count: int
    location_count: int
    value_by_currency: dict[str, Decimal]
    low_stock: list[PartSummary]
    expiring: list[LotWithPart]
    recent: list[MovementOut]


class ScanResult(BaseModel):
    kind: str  # lot | part | location
    id: int
    code: str


LocationDetail.model_rebuild()
