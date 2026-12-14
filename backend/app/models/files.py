"""Archivos adjuntos: fotos, datasheets, footprints, modelos 3D."""

import enum

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.catalog import _enum


class AttachmentKind(enum.StrEnum):
    PHOTO = "photo"
    DATASHEET = "datasheet"
    FOOTPRINT = "footprint"
    MODEL_3D = "model_3d"
    OTHER = "other"


class Attachment(Base, TimestampMixin):
    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint(
            "(part_id IS NOT NULL) <> (package_id IS NOT NULL)", name="exactly_one_owner"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    part_id: Mapped[int | None] = mapped_column(
        ForeignKey("parts.id", ondelete="CASCADE"), index=True
    )
    package_id: Mapped[int | None] = mapped_column(
        ForeignKey("packages.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[AttachmentKind] = mapped_column(_enum(AttachmentKind, "attachment_kind"))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    # Ruta relativa dentro de KAPSUL_STORAGE_DIR.
    storage_path: Mapped[str] = mapped_column(String(255))
    # Foto principal / datasheet principal.
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="")
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
