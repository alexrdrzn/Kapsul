"""Bibliotecas de KiCad: estado, sincronización, búsqueda, SVG y modelos 3D."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.api.deps import DB, require
from app.core.db import SessionLocal
from app.core.permissions import Perm
from app.kicad import library
from app.kicad.render import footprint_dimensions, render_footprint, render_symbol
from app.kicad.sexpr import num
from app.models import KicadFootprint, KicadSymbol, User
from app.schemas.kicad import (
    FootprintDetail,
    FootprintDimensions,
    FootprintOut,
    LibraryStatus,
    ModelTransform,
    SymbolOut,
)

router = APIRouter(prefix="/kicad", tags=["kicad"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]
Admin = Annotated[User, Depends(require(Perm.SETTINGS_MANAGE))]

SVG_HEADERS = {
    "Cache-Control": "private, max-age=3600",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
}


def _footprint_out(row: KicadFootprint) -> FootprintOut:
    out = FootprintOut.model_validate(row)
    out.has_model = bool(row.model and library.model_relative_path(row.model))
    return out


def _not_found(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} no está en las bibliotecas de KiCad")


@router.get("/library")
def library_status(db: DB, _: Viewer) -> LibraryStatus:
    return LibraryStatus(**library.get_status(db))


@router.post("/library/sync", status_code=status.HTTP_202_ACCEPTED)
def library_sync(db: DB, _: Admin) -> LibraryStatus:
    if not library.start_sync(SessionLocal):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya hay una sincronización en curso")
    return LibraryStatus(**library.get_status(db))


@router.get("/symbols")
def search_symbols(
    db: DB,
    _: Viewer,
    q: str = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[SymbolOut]:
    return [SymbolOut.model_validate(s) for s in library.search(db, KicadSymbol, q, limit)]


@router.get("/footprints")
def search_footprints(
    db: DB,
    _: Viewer,
    q: str = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    filters: Annotated[str, Query(description="Filtros del símbolo, p. ej. «R_* *SOT?23*»")] = "",
) -> list[FootprintOut]:
    rows = library.search(db, KicadFootprint, q, limit, filters)
    return [_footprint_out(f) for f in rows]


@router.get("/symbol")
def get_symbol(db: DB, _: Viewer, id: str) -> SymbolOut:
    row = db.scalar(select(KicadSymbol).where(KicadSymbol.full_id == id))
    if row is None:
        raise _not_found("El símbolo")
    return SymbolOut.model_validate(row)


@router.get(
    "/symbol.svg", response_class=Response, responses={200: {"content": {"image/svg+xml": {}}}}
)
def symbol_svg(
    db: DB, _: Viewer, id: str, unit: Annotated[int, Query(ge=1, le=64)] = 1
) -> Response:
    try:
        loaded = library.load_symbol(db, id)
    except library.LibraryError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e)) from e
    if loaded is None:
        raise _not_found("El símbolo")
    svg = render_symbol(loaded.symbol, loaded.parent, unit=unit, title=id)
    return Response(svg, media_type="image/svg+xml", headers=SVG_HEADERS)


def _model_transform(fp) -> ModelTransform | None:
    model = fp.first("model")
    if model is None:
        return None

    def triple(tag: str, default: float) -> tuple[float, float, float]:
        node = model.first(tag)
        xyz = node.first("xyz") if node else None
        vals = [num(v, default) for v in xyz.atoms()] if xyz else []
        vals += [default] * (3 - len(vals))
        return (vals[0], vals[1], vals[2])

    return ModelTransform(
        offset=triple("offset", 0), scale=triple("scale", 1), rotate=triple("rotate", 0)
    )


@router.get("/footprint")
def get_footprint(db: DB, _: Viewer, id: str) -> FootprintDetail:
    try:
        loaded = library.load_footprint(db, id)
    except library.LibraryError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e)) from e
    if loaded is None:
        raise _not_found("El footprint")
    row, fp = loaded
    rel = library.model_relative_path(row.model) if row.model else None
    return FootprintDetail(
        **_footprint_out(row).model_dump(),
        model_url=f"/api/kicad/model?footprint={id}" if rel else None,
        model_transform=_model_transform(fp) if rel else None,
        dimensions=FootprintDimensions(**footprint_dimensions(fp)),
    )


@router.get(
    "/footprint.svg", response_class=Response, responses={200: {"content": {"image/svg+xml": {}}}}
)
def footprint_svg(db: DB, _: Viewer, id: str, dims: bool = False) -> Response:
    """Dibujo del footprint; con `dims` agrega las cotas (cuerpo y paso entre pads)."""
    try:
        loaded = library.load_footprint(db, id)
    except library.LibraryError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e)) from e
    if loaded is None:
        raise _not_found("El footprint")
    return Response(
        render_footprint(loaded[1], title=id, dims=dims),
        media_type="image/svg+xml",
        headers=SVG_HEADERS,
    )


@router.get("/model", response_class=FileResponse, responses={200: {"content": {"model/step": {}}}})
def footprint_model(db: DB, _: Viewer, footprint: str) -> FileResponse:
    row = db.scalar(select(KicadFootprint).where(KicadFootprint.full_id == footprint))
    if row is None:
        raise _not_found("El footprint")
    rel = library.model_relative_path(row.model) if row.model else None
    if rel is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Este footprint no tiene modelo 3D de KiCad")
    try:
        path = library.model_file(rel)
    except library.LibraryError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e)) from e
    return FileResponse(
        path,
        media_type="model/step",
        filename=path.name,
        headers={"Cache-Control": "private, max-age=86400"},
    )
