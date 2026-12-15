"""Catálogo: qué es cada pieza (sin cantidades ni precios)."""

import enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    # Guarda el valor ("smd") y no el nombre ("SMD") del enum.
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class Mounting(enum.StrEnum):
    SMD = "smd"
    THT = "tht"
    OTHER = "other"  # módulos, chasis, cables…


class Lifecycle(enum.StrEnum):
    ACTIVE = "active"
    NRND = "nrnd"  # no recomendado para diseños nuevos
    OBSOLETE = "obsolete"
    UNKNOWN = "unknown"


class Unit(enum.StrEnum):
    PCS = "pcs"
    M = "m"
    G = "g"
    ML = "ml"


class Family(Base, TimestampMixin):
    """Agrupa categorías con un color (bandejas). Pensado para deuteranopia."""

    __tablename__ = "families"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    color: Mapped[str] = mapped_column(String(7))  # #RRGGBB
    filament: Mapped[str] = mapped_column(String(60), default="")
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)

    categories: Mapped[list["Category"]] = relationship(back_populates="family")


class Category(Base, TimestampMixin):
    __tablename__ = "categories"
    # NULLS NOT DISTINCT: tampoco se repiten nombres entre categorías raíz.
    __table_args__ = (UniqueConstraint("parent_id", "name", postgresql_nulls_not_distinct=True),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(80))
    # Prefijo de referencia KiCad (R, C, U, SW…). Es la "letra" de la bandeja.
    ref_prefix: Mapped[str] = mapped_column(String(8), default="")
    icon: Mapped[str] = mapped_column(String(40), default="")
    # Símbolo KiCad por defecto, p. ej. "Device:R".
    default_symbol: Mapped[str] = mapped_column(String(200), default="")
    # Plantilla de parámetros: [{"key","label","unit","type"}]
    param_template: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)

    family: Mapped[Family] = relationship(back_populates="categories", lazy="joined")
    parent: Mapped["Category | None"] = relationship(remote_side="Category.id")


class Package(Base, TimestampMixin):
    """Encapsulado (0805, SOT-23, DIP-8). Define el footprint KiCad por defecto.

    Los footprints estándar de KiCad ya referencian su modelo 3D; un modelo propio para
    el visor web se guarda como adjunto del encapsulado.
    """

    __tablename__ = "packages"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    mounting: Mapped[Mounting] = mapped_column(_enum(Mounting, "mounting"))
    pin_count: Mapped[int | None] = mapped_column(SmallInteger)
    # Footprint KiCad por prefijo de referencia, porque un 0805 de resistencia y uno de
    # capacitor usan footprints distintos. "*" es el valor por defecto.
    # {"R": "Resistor_SMD:R_0805_2012Metric", "C": "Capacitor_SMD:C_0805_2012Metric"}
    footprints: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    description: Mapped[str] = mapped_column(Text, default="")

    def footprint_for(self, ref_prefix: str) -> str:
        return self.footprints.get(ref_prefix) or self.footprints.get("*", "")


class Manufacturer(Base, TimestampMixin):
    __tablename__ = "manufacturers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    website: Mapped[str] = mapped_column(String(255), default="")


class Supplier(Base, TimestampMixin):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    website: Mapped[str] = mapped_column(String(255), default="")
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)


class Part(Base, TimestampMixin):
    __tablename__ = "parts"
    __table_args__ = (
        CheckConstraint("min_stock >= 0", name="min_stock_non_negative"),
        # Búsqueda difusa (requiere la extensión pg_trgm, creada en la migración inicial).
        Index(
            "ix_parts_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index(
            "ix_parts_mpn_trgm",
            "mpn",
            postgresql_using="gin",
            postgresql_ops={"mpn": "gin_trgm_ops"},
        ),
        Index("ix_parts_params", "params", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )
    manufacturer_id: Mapped[int | None] = mapped_column(
        ForeignKey("manufacturers.id", ondelete="SET NULL")
    )
    mpn: Mapped[str] = mapped_column(String(120), default="", index=True)
    package_id: Mapped[int | None] = mapped_column(ForeignKey("packages.id", ondelete="SET NULL"))
    # Si están vacíos se usan los de la categoría (símbolo) y el encapsulado (footprint).
    symbol_override: Mapped[str] = mapped_column(String(200), default="")
    footprint_override: Mapped[str] = mapped_column(String(200), default="")
    # {"resistance": {"value": 10000, "unit": "Ω", "display": "10k"}}
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    lifecycle: Mapped[Lifecycle] = mapped_column(
        _enum(Lifecycle, "lifecycle"), default=Lifecycle.UNKNOWN
    )
    unit: Mapped[Unit] = mapped_column(_enum(Unit, "unit"), default=Unit.PCS)
    min_stock: Mapped[float] = mapped_column(Numeric(12, 3), default=0)
    alert_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    msl: Mapped[int | None] = mapped_column(SmallInteger)  # nivel de sensibilidad a humedad 1-6
    esd_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    rohs: Mapped[bool | None] = mapped_column(Boolean)
    notes: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(50)), default=list)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    category: Mapped[Category] = relationship(lazy="joined")
    manufacturer: Mapped[Manufacturer | None] = relationship(lazy="joined")
    package: Mapped[Package | None] = relationship(lazy="joined")
    supplier_links: Mapped[list["PartSupplierLink"]] = relationship(
        back_populates="part", cascade="all, delete-orphan"
    )

    @property
    def code(self) -> str:
        return f"P-{self.id:06d}"


class PartSupplierLink(Base):
    """SKU / enlace de una pieza en un proveedor (C-number de LCSC, link de AliExpress…)."""

    __tablename__ = "part_supplier_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    part_id: Mapped[int] = mapped_column(ForeignKey("parts.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"))
    sku: Mapped[str] = mapped_column(String(120), default="")
    url: Mapped[str] = mapped_column(Text, default="")

    part: Mapped[Part] = relationship(back_populates="supplier_links")
    supplier: Mapped[Supplier] = relationship(lazy="joined")


class PartAlternate(Base):
    """Piezas equivalentes (relación simétrica: se guarda con part_id < alternate_id)."""

    __tablename__ = "part_alternates"
    __table_args__ = (CheckConstraint("part_id < alternate_id", name="ordered_pair"),)

    part_id: Mapped[int] = mapped_column(
        ForeignKey("parts.id", ondelete="CASCADE"), primary_key=True
    )
    alternate_id: Mapped[int] = mapped_column(
        ForeignKey("parts.id", ondelete="CASCADE"), primary_key=True
    )
    note: Mapped[str] = mapped_column(String(255), default="")


__all__ = [
    "Category",
    "Family",
    "Lifecycle",
    "Manufacturer",
    "Mounting",
    "Package",
    "Part",
    "PartAlternate",
    "PartSupplierLink",
    "Supplier",
    "Unit",
]
