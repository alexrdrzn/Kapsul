from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models import MatchMethod
from app.schemas.catalog import PartSummary
from app.schemas.inventory import OperationOut


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None


class ProjectSummary(BaseModel):
    id: int
    name: str
    description: str
    line_count: int
    component_count: int
    # Para una placa:
    unmatched: int
    short: int
    max_builds: int
    updated_at: datetime


class ProjectLineOut(BaseModel):
    id: int
    references: list[str]
    quantity: int
    value: str
    footprint: str
    symbol: str
    mpn: str
    manufacturer: str
    kapsul_id: str
    description: str
    dnp: bool
    fields: dict[str, str]
    match: MatchMethod
    part: PartSummary | None
    needed: Decimal
    available: Decimal
    missing: Decimal
    # ok, short, unmatched, dnp
    status: str


class ProjectDetail(ProjectSummary):
    source: str
    warnings: list[str]
    builds: int
    lines: list[ProjectLineOut]


class LineLinkIn(BaseModel):
    part_id: int | None


class BuildIn(BaseModel):
    builds: int = Field(ge=1, le=10000)
    note: str = Field(default="", max_length=500)


class BuildOut(OperationOut):
    # Líneas sin pieza vinculada que no se consumieron.
    skipped: int
