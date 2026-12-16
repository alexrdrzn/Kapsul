from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import (
    auth,
    catalog,
    files,
    inventory,
    kicad,
    kicad_http,
    labels,
    projects,
    tokens,
    users,
)
from app.core.config import get_settings

app = FastAPI(
    title="Kapsul",
    description="Inventario de componentes electrónicos",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)

settings = get_settings()
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

api = APIRouter(prefix="/api")


@api.get("/health", tags=["sistema"])
def health() -> dict[str, str]:
    return {"status": "ok"}


api.include_router(auth.router)
api.include_router(users.router)
api.include_router(catalog.router)
api.include_router(files.router)
api.include_router(inventory.router)
api.include_router(labels.router)
api.include_router(kicad.router)
api.include_router(kicad_http.router)
api.include_router(tokens.router)
api.include_router(projects.router)
app.include_router(api)

# En producción el frontend compilado se sirve desde aquí (ver Dockerfile).
_static = (Path(__file__).resolve().parent.parent / "static").resolve()
if _static.is_dir():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        # Archivos de la raíz (favicon, manifest…) o, si no existen, la SPA.
        candidate = (_static / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(_static):
            return FileResponse(candidate)
        return FileResponse(_static / "index.html")
