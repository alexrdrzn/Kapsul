"""Importa todos los modelos para que Alembic y SQLAlchemy los registren."""

from app.models.audit import AuditLog
from app.models.auth import ApiToken, Role, User, UserSession
from app.models.base import Base
from app.models.catalog import (
    Category,
    Family,
    Lifecycle,
    Manufacturer,
    Mounting,
    Package,
    Part,
    PartAlternate,
    PartSupplierLink,
    Supplier,
    Unit,
)
from app.models.files import Attachment, AttachmentKind
from app.models.inventory import Location, LocationKind, Lot, LotSource, Movement, MovementKind
from app.models.kicad import AppSetting, KicadFootprint, KicadSymbol
from app.models.projects import MatchMethod, Project, ProjectLine

__all__ = [
    "ApiToken",
    "AppSetting",
    "KicadFootprint",
    "KicadSymbol",
    "MatchMethod",
    "Project",
    "ProjectLine",
    "Attachment",
    "AttachmentKind",
    "AuditLog",
    "Base",
    "Category",
    "Family",
    "Lifecycle",
    "Location",
    "LocationKind",
    "Lot",
    "LotSource",
    "Manufacturer",
    "Mounting",
    "Movement",
    "MovementKind",
    "Package",
    "Part",
    "PartAlternate",
    "PartSupplierLink",
    "Role",
    "Supplier",
    "Unit",
    "User",
    "UserSession",
]
