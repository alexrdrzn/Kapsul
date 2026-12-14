from pydantic import BaseModel, ConfigDict


class FamilyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str
    filament: str
    sort_order: int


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


class PackageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    mounting: str
    pin_count: int | None
    footprints: dict[str, str]
    description: str


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    website: str
    sort_order: int
