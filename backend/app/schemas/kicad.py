from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LibraryStatus(BaseModel):
    # empty, running, ready, error
    state: str
    step: str = ""
    message: str = ""
    version: str = ""
    target_version: str
    symbols: int = 0
    footprints: int = 0
    synced_at: str = ""
    started_at: str = ""
    # download o local
    source: str
    local_dir: str = ""


class SymbolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_id: str
    description: str
    keywords: str
    fp_filters: str
    units: int
    pin_count: int


class FootprintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_id: str
    description: str
    tags: str
    mounting: str
    pad_count: int
    width: float | None
    height: float | None
    has_model: bool = False


class ModelTransform(BaseModel):
    offset: tuple[float, float, float] = (0, 0, 0)
    scale: tuple[float, float, float] = (1, 1, 1)
    rotate: tuple[float, float, float] = (0, 0, 0)


class FootprintDimensions(BaseModel):
    # Ancho × alto en mm. Cuerpo = capa F.Fab; patio = F.CrtYd.
    body: tuple[float, float] | None = None
    courtyard: tuple[float, float] | None = None
    # Distancia entre el pad 1 y el pad vecino más cercano.
    pitch: float | None = None
    # Distancia entre filas de pads (centro a centro), p. ej. 7.62 en un DIP.
    rows: float | None = None


class FootprintDetail(FootprintOut):
    model_url: str | None = None
    model_transform: ModelTransform | None = None
    dimensions: FootprintDimensions = FootprintDimensions()


class ApiTokenIn(BaseModel):
    name: str


class ApiTokenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None


class ApiTokenCreated(ApiTokenOut):
    # Solo se muestra una vez.
    token: str
