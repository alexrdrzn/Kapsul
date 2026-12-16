from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models import AttachmentKind, Lifecycle, LotSource, Mounting, Unit

HEX_COLOR = r"^#[0-9A-Fa-f]{6}$"


class FamilyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str
    filament: str
    sort_order: int


class FamilyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str = Field(pattern=HEX_COLOR)
    filament: str = ""
    sort_order: int = 0


class ParamSpec(BaseModel):
    key: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_]+$")
    label: str = Field(min_length=1, max_length=60)
    type: str = Field(pattern=r"^(quantity|text|int|choice)$")
    unit: str = ""
    options: list[str] = []


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: int | None
    family_id: int
    name: str
    ref_prefix: str
    icon: str
    default_symbol: str
    param_template: list[dict]
    sort_order: int


class CategoryIn(BaseModel):
    parent_id: int | None = None
    family_id: int
    name: str = Field(min_length=1, max_length=80)
    ref_prefix: str = Field(default="", max_length=8)
    icon: str = ""
    default_symbol: str = ""
    param_template: list[ParamSpec] = []
    sort_order: int = 0


class PackageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    mounting: Mounting
    pin_count: int | None
    footprints: dict[str, str]
    description: str


class PackageIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    mounting: Mounting
    pin_count: int | None = None
    footprints: dict[str, str] = {}
    description: str = ""


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    website: str
    sort_order: int


class SupplierIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    website: str = ""
    sort_order: int = 0


class ManufacturerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    website: str


class ManufacturerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    website: str = ""


# --- Piezas ---------------------------------------------------------------------------


class SupplierLinkIn(BaseModel):
    supplier_id: int
    sku: str = ""
    url: str = ""


class SupplierLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    supplier_id: int
    supplier_name: str
    sku: str
    url: str


class PartIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    category_id: int
    # Nombre del fabricante: se crea si no existe. Vacío = sin fabricante.
    manufacturer: str = Field(default="", max_length=120)
    mpn: str = Field(default="", max_length=120)
    package_id: int | None = None
    symbol_override: str = ""
    footprint_override: str = ""
    # {"resistance": "10k", "tolerance": "1%"}; se normalizan con la plantilla.
    params: dict[str, str | int | float | dict | None] = {}
    lifecycle: Lifecycle = Lifecycle.UNKNOWN
    unit: Unit = Unit.PCS
    min_stock: Decimal = Field(default=Decimal(0), ge=0)
    alert_enabled: bool = False
    msl: int | None = Field(default=None, ge=1, le=6)
    esd_sensitive: bool = False
    rohs: bool | None = None
    notes: str = ""
    tags: list[str] = []
    supplier_links: list[SupplierLinkIn] = []


class CategoryBrief(BaseModel):
    id: int
    name: str
    ref_prefix: str
    icon: str
    family_id: int
    family_name: str
    color: str


class PackageBrief(BaseModel):
    id: int
    name: str
    mounting: Mounting


class PartSummary(BaseModel):
    """Lo necesario para tarjetas y listas."""

    id: int
    code: str
    name: str
    description: str
    mpn: str
    manufacturer: str
    category: CategoryBrief
    package: PackageBrief | None
    value: str  # valor principal ("10 kΩ")
    params: dict
    unit: Unit
    stock: Decimal
    min_stock: Decimal
    stock_status: str  # ok | low | out
    lot_count: int
    photo_url: str | None
    tags: list[str]


class PartList(BaseModel):
    items: list[PartSummary]
    total: int


class AttachmentOut(BaseModel):
    id: int
    kind: AttachmentKind
    filename: str
    content_type: str
    size: int
    is_primary: bool
    source_url: str
    url: str
    thumb_url: str | None
    created_at: datetime


class LotBrief(BaseModel):
    id: int
    code: str
    location_id: int | None
    location_code: str | None
    location_path: str | None
    supplier_id: int | None
    supplier_name: str | None
    source: LotSource
    purchase_date: date | None
    initial_quantity: Decimal
    quantity: Decimal
    unit_price: Decimal | None
    currency: str
    order_ref: str
    expires_on: date | None
    opened_at: datetime | None
    approximate: bool
    notes: str
    created_at: datetime


class PartDetail(PartSummary):
    manufacturer_id: int | None
    category_id: int
    package_id: int | None
    symbol: str  # resuelto: override o el de la categoría
    footprint: str  # resuelto: override o el del encapsulado
    # ¿Existen en las bibliotecas de KiCad? None = bibliotecas sin sincronizar.
    symbol_found: bool | None = None
    footprint_found: bool | None = None
    symbol_override: str
    footprint_override: str
    lifecycle: Lifecycle
    alert_enabled: bool
    msl: int | None
    esd_sensitive: bool
    rohs: bool | None
    notes: str
    supplier_links: list[SupplierLinkOut]
    attachments: list[AttachmentOut]
    lots: list[LotBrief]
    last_price: Decimal | None
    last_currency: str | None
    created_at: datetime
    updated_at: datetime


class DuplicateCandidate(BaseModel):
    part: PartSummary
    reason: str
