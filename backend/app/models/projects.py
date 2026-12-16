"""Proyectos de KiCad: lista de materiales (BOM) y su relación con el inventario."""

import enum

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.catalog import Part, _enum


class MatchMethod(enum.StrEnum):
    KAPSUL_ID = "kapsul_id"  # campo KAPSUL_ID del esquemático
    MPN = "mpn"
    VALUE = "value"  # valor + footprint (pasivos)
    MANUAL = "manual"  # vinculado a mano
    NONE = "none"


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    # Archivos de los que salió la última importación.
    source: Mapped[str] = mapped_column(Text, default="")
    # Advertencias de la última importación (hojas faltantes, filas ignoradas…).
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list)

    lines: Mapped[list["ProjectLine"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ProjectLine.position",
    )


class ProjectLine(Base):
    """Una línea del BOM: componentes iguales agrupados (R1, R2, R7 → 10k 0805)."""

    __tablename__ = "project_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    references: Mapped[list[str]] = mapped_column(ARRAY(String(50)), default=list)
    # Cantidad por placa.
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    value: Mapped[str] = mapped_column(String(200), default="")
    footprint: Mapped[str] = mapped_column(String(300), default="")
    symbol: Mapped[str] = mapped_column(String(300), default="")
    mpn: Mapped[str] = mapped_column(String(100), default="")
    manufacturer: Mapped[str] = mapped_column(String(200), default="")
    kapsul_id: Mapped[str] = mapped_column(String(30), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    # No montar (DNP): se lista pero no cuenta para faltantes ni consumo.
    dnp: Mapped[bool] = mapped_column(Boolean, default=False)
    # Otros campos del esquemático.
    fields: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    part_id: Mapped[int | None] = mapped_column(
        ForeignKey("parts.id", ondelete="SET NULL"), index=True
    )
    match: Mapped[MatchMethod] = mapped_column(
        _enum(MatchMethod, "match_method"), default=MatchMethod.NONE
    )

    project: Mapped[Project] = relationship(back_populates="lines")
    part: Mapped[Part | None] = relationship()
