"""Índice de las bibliotecas de KiCad (símbolos y footprints) y ajustes generales."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, Integer, Numeric, SmallInteger, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AppSetting(Base):
    """Valores de configuración o de estado guardados en la base (clave → JSON)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class KicadSymbol(Base):
    __tablename__ = "kicad_symbols"
    __table_args__ = (
        Index(
            "ix_kicad_symbols_full_id_trgm",
            "full_id",
            postgresql_using="gin",
            postgresql_ops={"full_id": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # "Device:R"
    full_id: Mapped[str] = mapped_column(String(300), unique=True)
    lib: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    keywords: Mapped[str] = mapped_column(Text, default="")
    # Filtros de footprint sugeridos por el símbolo ("R_*").
    fp_filters: Mapped[str] = mapped_column(Text, default="")
    extends: Mapped[str] = mapped_column(String(200), default="")
    units: Mapped[int] = mapped_column(SmallInteger, default=1)
    pin_count: Mapped[int] = mapped_column(Integer, default=0)
    # Archivo relativo a la carpeta de símbolos.
    path: Mapped[str] = mapped_column(String(500))


class KicadFootprint(Base):
    __tablename__ = "kicad_footprints"
    __table_args__ = (
        Index(
            "ix_kicad_footprints_full_id_trgm",
            "full_id",
            postgresql_using="gin",
            postgresql_ops={"full_id": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # "Resistor_SMD:R_0805_2012Metric"
    full_id: Mapped[str] = mapped_column(String(300), unique=True)
    lib: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(Text, default="")
    # "smd", "tht" o "" (otros)
    mounting: Mapped[str] = mapped_column(String(10), default="")
    pad_count: Mapped[int] = mapped_column(Integer, default=0)
    # Tamaño del patio (courtyard) en mm.
    width: Mapped[float | None] = mapped_column(Numeric(8, 2))
    height: Mapped[float | None] = mapped_column(Numeric(8, 2))
    # Ruta del modelo 3D tal como viene en el footprint (${KICAD10_3DMODEL_DIR}/…).
    model: Mapped[str] = mapped_column(String(500), default="")
    path: Mapped[str] = mapped_column(String(500))
