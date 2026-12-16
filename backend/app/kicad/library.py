"""Bibliotecas oficiales de KiCad: descarga, índice en la base y lectura bajo demanda.

Dos fuentes posibles:
- Descarga (por defecto): los archivos `kicad-symbols` y `kicad-footprints` de GitLab
  en la versión `KAPSUL_KICAD_VERSION`, guardados en `<storage>/kicad/lib`.
- Carpeta local (`KAPSUL_KICAD_LIBRARY_DIR`): una instalación de KiCad con
  `symbols/`, `footprints/` y opcionalmente `3dmodels/` (p. ej. /usr/share/kicad).

Los modelos 3D (STEP) pesan varios GB en total; se descargan uno a uno cuando se piden.
"""

from __future__ import annotations

import logging
import re
import shutil
import tarfile
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

import httpx
from sqlalchemy import delete, func, insert, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.kicad.render import footprint_info, symbol_units
from app.kicad.sexpr import Node, parse
from app.models import AppSetting, KicadFootprint, KicadSymbol

log = logging.getLogger(__name__)

STATUS_KEY = "kicad_library"
MAX_MODEL_BYTES = 80 * 1024 * 1024


class LibraryError(Exception):
    pass


# --- Rutas ------------------------------------------------------------------------


def local_dir() -> Path | None:
    d = get_settings().kicad_library_dir
    return Path(d) if d else None


def lib_root() -> Path:
    return local_dir() or get_settings().storage_dir / "kicad" / "lib"


def symbols_dir() -> Path:
    return lib_root() / "symbols"


def footprints_dir() -> Path:
    return lib_root() / "footprints"


def models_cache_dir() -> Path:
    return get_settings().storage_dir / "kicad" / "3d"


# --- Estado -------------------------------------------------------------------------


def get_status(db: Session) -> dict[str, Any]:
    row = db.get(AppSetting, STATUS_KEY)
    status: dict[str, Any] = dict(row.value) if row else {"state": "empty"}
    status["source"] = "local" if local_dir() else "download"
    status["local_dir"] = str(local_dir() or "")
    status["target_version"] = get_settings().kicad_version
    return status


def _set_status(db: Session, **values: Any) -> None:
    row = db.get(AppSetting, STATUS_KEY)
    current = dict(row.value) if row else {}
    current.update(values)
    if row:
        row.value = current
    else:
        db.add(AppSetting(key=STATUS_KEY, value=current))
    db.commit()


def is_indexed(db: Session) -> bool:
    return db.scalar(select(KicadFootprint.id).limit(1)) is not None or (
        db.scalar(select(KicadSymbol.id).limit(1)) is not None
    )


# --- Descarga -------------------------------------------------------------------------


def _archive_url(repo: str, version: str) -> str:
    base = get_settings().kicad_library_url.rstrip("/")
    return f"{base}/{repo}/-/archive/{version}/{repo}-{version}.tar.gz"


def _download(client: httpx.Client, url: str, dest: Path) -> None:
    """Descarga con reintentos (GitLab limita con 429 a veces)."""
    for attempt in range(5):
        with client.stream("GET", url, follow_redirects=True, timeout=120) as r:
            if r.status_code == 429 or r.status_code >= 500:
                wait = int(r.headers.get("retry-after", "0") or 0) or 5 * (attempt + 1)
                log.warning("Descarga %s respondió %s; reintento en %ss", url, r.status_code, wait)
                time.sleep(min(wait, 60))
                continue
            if r.status_code != 200:
                raise LibraryError(f"No se pudo descargar {url} (HTTP {r.status_code})")
            with dest.open("wb") as fh:
                for chunk in r.iter_bytes(1 << 16):
                    fh.write(chunk)
            return
    raise LibraryError(f"El servidor sigue rechazando la descarga de {url}; intenta más tarde")


def _extract(archive: Path, dest: Path, keep: Callable[[PurePosixPath], bool]) -> int:
    """Extrae solo los archivos útiles, quitando la carpeta raíz del archivo."""
    count = 0
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            parts = PurePosixPath(member.name).parts[1:]
            if not parts or ".." in parts:
                continue
            rel = PurePosixPath(*parts)
            if not keep(rel):
                continue
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            src = tar.extractfile(member)
            if src is None:
                continue
            with src, target.open("wb") as fh:
                shutil.copyfileobj(src, fh)
            count += 1
    return count


def _is_symbol_file(rel: PurePosixPath) -> bool:
    return rel.suffix == ".kicad_sym" and len(rel.parts) <= 2


def _is_footprint_file(rel: PurePosixPath) -> bool:
    return rel.suffix == ".kicad_mod" and len(rel.parts) == 2 and rel.parts[0].endswith(".pretty")


def download_libraries(client: httpx.Client | None = None, version: str | None = None) -> None:
    version = version or get_settings().kicad_version
    root = get_settings().storage_dir / "kicad"
    root.mkdir(parents=True, exist_ok=True)
    staging = root / "lib.new"
    shutil.rmtree(staging, ignore_errors=True)
    own_client = client is None
    client = client or httpx.Client()
    try:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            for repo, sub, keep in (
                ("kicad-symbols", "symbols", _is_symbol_file),
                ("kicad-footprints", "footprints", _is_footprint_file),
            ):
                archive = Path(tmp) / f"{repo}.tar.gz"
                _download(client, _archive_url(repo, version), archive)
                if _extract(archive, staging / sub, keep) == 0:
                    raise LibraryError(f"El archivo de {repo} no contiene bibliotecas")
                archive.unlink()
    finally:
        if own_client:
            client.close()
    final = root / "lib"
    old = root / "lib.old"
    shutil.rmtree(old, ignore_errors=True)
    if final.exists():
        final.rename(old)
    staging.rename(final)
    shutil.rmtree(old, ignore_errors=True)


# --- Índice ---------------------------------------------------------------------------------


def _symbol_files(base: Path) -> Iterator[tuple[str, Path]]:
    """(biblioteca, archivo) para el formato de carpeta (KiCad 10) y el de archivo único."""
    if not base.is_dir():
        return
    for entry in sorted(base.iterdir()):
        if entry.is_dir() and entry.suffix == ".kicad_symdir":
            for f in sorted(entry.glob("*.kicad_sym")):
                yield entry.stem, f
        elif entry.is_file() and entry.suffix == ".kicad_sym":
            yield entry.stem, entry


def _count_pins(symbol: Node) -> int:
    numbers = set()
    for sub in symbol.children("symbol"):
        for pin in sub.children("pin"):
            n = pin.first("number")
            numbers.add(n.value(0) if n else id(pin))
    return len(numbers)


def index_symbols(db: Session) -> int:
    base = symbols_dir()
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for lib, path in _symbol_files(base):
        try:
            tree = parse(path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as e:
            log.warning("Símbolo ilegible %s: %s", path, e)
            continue
        for sym in tree.children("symbol"):
            name = sym.value(0)
            full_id = f"{lib}:{name}"
            if not name or full_id in seen:
                continue
            seen.add(full_id)
            props = sym.properties()
            rows.append(
                {
                    "full_id": full_id,
                    "lib": lib,
                    "name": name,
                    "description": props.get("Description", ""),
                    "keywords": props.get("ki_keywords", ""),
                    "fp_filters": props.get("ki_fp_filters", ""),
                    "extends": sym.get("extends"),
                    "units": symbol_units(sym),
                    "pin_count": _count_pins(sym),
                    "path": path.relative_to(base).as_posix(),
                }
            )
    db.execute(delete(KicadSymbol))
    for i in range(0, len(rows), 2000):
        db.execute(insert(KicadSymbol), rows[i : i + 2000])
    # Los derivados (extends) heredan unidades y pines del base.
    by_id = {r["full_id"]: r for r in rows}
    for r in rows:
        if r["extends"]:
            parent = by_id.get(f"{r['lib']}:{r['extends']}")
            if parent:
                db.execute(
                    KicadSymbol.__table__.update()
                    .where(KicadSymbol.full_id == r["full_id"])
                    .values(units=parent["units"], pin_count=parent["pin_count"])
                )
    return len(rows)


def index_footprints(db: Session) -> int:
    base = footprints_dir()
    rows: list[dict[str, Any]] = []
    if base.is_dir():
        for lib_dir in sorted(p for p in base.iterdir() if p.is_dir() and p.suffix == ".pretty"):
            for path in sorted(lib_dir.glob("*.kicad_mod")):
                try:
                    fp = parse(path.read_text(encoding="utf-8"))
                except (ValueError, OSError) as e:
                    log.warning("Footprint ilegible %s: %s", path, e)
                    continue
                info = footprint_info(fp)
                size = info["size"]
                rows.append(
                    {
                        "full_id": f"{lib_dir.stem}:{path.stem}",
                        "lib": lib_dir.stem,
                        "name": path.stem,
                        "description": fp.get("descr"),
                        "tags": fp.get("tags"),
                        "mounting": info["mounting"],
                        "pad_count": info["pad_count"],
                        "width": size[0] if size else None,
                        "height": size[1] if size else None,
                        "model": info["model"],
                        "path": path.relative_to(base).as_posix(),
                    }
                )
    db.execute(delete(KicadFootprint))
    for i in range(0, len(rows), 2000):
        db.execute(insert(KicadFootprint), rows[i : i + 2000])
    return len(rows)


def sync(db: Session, client: httpx.Client | None = None) -> dict[str, Any]:
    """Descarga (si aplica) e indexa. Bloquea; para la web usa `start_sync`."""
    version = get_settings().kicad_version
    _set_status(db, state="running", message="", started_at=datetime.now(UTC).isoformat())
    try:
        if local_dir() is None:
            _set_status(db, step="Descargando bibliotecas")
            download_libraries(client, version)
        elif not symbols_dir().is_dir() and not footprints_dir().is_dir():
            raise LibraryError(f"No hay carpetas symbols/ ni footprints/ en {local_dir()}")
        _set_status(db, step="Indexando símbolos")
        n_sym = index_symbols(db)
        db.commit()
        _set_status(db, step="Indexando footprints")
        n_fp = index_footprints(db)
        db.commit()
        _load_cached.cache_clear()
        _set_status(
            db,
            state="ready",
            step="",
            version=version if local_dir() is None else "local",
            symbols=n_sym,
            footprints=n_fp,
            synced_at=datetime.now(UTC).isoformat(),
        )
    except Exception as e:
        db.rollback()
        log.exception("Falló la sincronización de bibliotecas KiCad")
        message = str(e) if isinstance(e, LibraryError) else f"Error inesperado: {e}"
        _set_status(db, state="error", step="", message=message)
        raise
    return get_status(db)


_sync_lock = threading.Lock()


def start_sync(session_factory: Callable[[], Session]) -> bool:
    """Lanza la sincronización en un hilo. Devuelve False si ya hay una en curso."""
    if not _sync_lock.acquire(blocking=False):
        return False

    def run() -> None:
        try:
            with session_factory() as db:
                sync(db)
        except Exception:  # ya quedó registrado en el estado
            pass
        finally:
            _sync_lock.release()

    with session_factory() as db:
        _set_status(db, state="running", step="En cola", message="")
    threading.Thread(target=run, name="kicad-sync", daemon=True).start()
    return True


# --- Búsqueda ---------------------------------------------------------------------------------


def _glob_to_like(pattern: str) -> str:
    escaped = pattern.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    return escaped.replace("*", "%").replace("?", "_")


def search(db: Session, model: type, q: str, limit: int = 20, filters: str = "") -> list[Any]:
    stmt = select(model)
    text_cols = [model.full_id, model.description]
    text_cols.append(model.keywords if model is KicadSymbol else model.tags)
    for token in q.split():
        like = f"%{token}%"
        stmt = stmt.where(or_(*(c.ilike(like) for c in text_cols)))
    if filters and model is KicadFootprint:
        stmt = stmt.where(or_(*(model.name.like(_glob_to_like(f)) for f in filters.split())))
    if q:
        stmt = stmt.order_by(func.similarity(model.full_id, q).desc(), func.length(model.full_id))
    else:
        stmt = stmt.order_by(model.full_id)
    return list(db.scalars(stmt.limit(limit)))


# --- Lectura de archivos -------------------------------------------------------------------------


@lru_cache(maxsize=256)
def _load_cached(path: str, mtime: float) -> Node:
    return parse(Path(path).read_text(encoding="utf-8"))


def _load(path: Path) -> Node:
    try:
        return _load_cached(str(path), path.stat().st_mtime)
    except FileNotFoundError as e:
        raise LibraryError("El archivo ya no está; vuelve a sincronizar las bibliotecas") from e


@dataclass
class LoadedSymbol:
    row: KicadSymbol
    symbol: Node
    parent: Node | None


def _find_symbol(tree: Node, name: str) -> Node | None:
    return next((s for s in tree.children("symbol") if s.value(0) == name), None)


def load_symbol(db: Session, full_id: str) -> LoadedSymbol | None:
    row = db.scalar(select(KicadSymbol).where(KicadSymbol.full_id == full_id))
    if row is None:
        return None
    path = symbols_dir() / row.path
    symbol = _find_symbol(_load(path), row.name)
    if symbol is None:
        return None
    parent = None
    if row.extends:
        parent_row = db.scalar(
            select(KicadSymbol).where(KicadSymbol.full_id == f"{row.lib}:{row.extends}")
        )
        if parent_row:
            parent = _find_symbol(_load(symbols_dir() / parent_row.path), parent_row.name)
    return LoadedSymbol(row, symbol, parent)


def load_footprint(db: Session, full_id: str) -> tuple[KicadFootprint, Node] | None:
    row = db.scalar(select(KicadFootprint).where(KicadFootprint.full_id == full_id))
    if row is None:
        return None
    return row, _load(footprints_dir() / row.path)


# --- Modelos 3D ---------------------------------------------------------------------------------

_MODEL_VAR = re.compile(r"^\$\{KICAD\d*_3DMODEL_DIR\}/")


def model_relative_path(model: str) -> str | None:
    """`${KICAD10_3DMODEL_DIR}/Lib.3dshapes/X.wrl` → `Lib.3dshapes/X.step`."""
    if not _MODEL_VAR.match(model):
        return None
    rel = PurePosixPath(_MODEL_VAR.sub("", model))
    if ".." in rel.parts or len(rel.parts) != 2:
        return None
    # La biblioteca 3D de KiCad 10 trae STEP; los .wrl antiguos ya no existen.
    return str(rel.with_suffix(".step"))


def model_file(rel: str, client: httpx.Client | None = None) -> Path:
    """Ruta local del modelo; lo descarga la primera vez."""
    local = local_dir()
    if local and (local / "3dmodels" / rel).is_file():
        return local / "3dmodels" / rel
    cached = models_cache_dir() / rel
    if cached.is_file():
        return cached
    settings = get_settings()
    base = settings.kicad_library_url.rstrip("/")
    url = f"{base}/kicad-packages3D/-/raw/{settings.kicad_version}/{rel}"
    own_client = client is None
    client = client or httpx.Client()
    try:
        r = client.get(url, follow_redirects=True, timeout=60)
    finally:
        if own_client:
            client.close()
    if r.status_code == 404:
        raise LibraryError("KiCad no tiene modelo 3D para este footprint")
    if r.status_code != 200:
        raise LibraryError(f"No se pudo descargar el modelo 3D (HTTP {r.status_code})")
    if len(r.content) > MAX_MODEL_BYTES:
        raise LibraryError("El modelo 3D es demasiado grande")
    cached.parent.mkdir(parents=True, exist_ok=True)
    tmp = cached.with_suffix(".part")
    tmp.write_bytes(r.content)
    tmp.rename(cached)
    return cached
