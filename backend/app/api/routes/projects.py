"""Proyectos de KiCad: BOM, faltantes y armado de placas."""

import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import DB, require
from app.api.routes.inventory import _operation
from app.api.utils import flush_or_409, get_or_404
from app.core.permissions import Perm
from app.kicad.bom import BomError, group_items, parse_csv, parse_schematics
from app.models import MatchMethod, Part, Project, ProjectLine, User
from app.schemas.projects import (
    BuildIn,
    BuildOut,
    LineLinkIn,
    ProjectDetail,
    ProjectLineOut,
    ProjectSummary,
    ProjectUpdate,
)
from app.services import projects as svc
from app.services.audit import audit
from app.services.catalog import summaries

router = APIRouter(prefix="/projects", tags=["proyectos"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]
Editor = Annotated[User, Depends(require(Perm.PROJECT_EDIT))]
Builder = Annotated[User, Depends(require(Perm.STOCK_CONSUME))]

MAX_FILE_BYTES = 20 * 1024 * 1024
Builds = Annotated[int, Query(ge=1, le=10000)]


# --- Utilidades ------------------------------------------------------------------------


def _summary(db: Session, p: Project) -> ProjectSummary:
    status_1 = svc.analyze(db, p, 1)
    return ProjectSummary(
        id=p.id,
        name=p.name,
        description=p.description,
        line_count=len(p.lines),
        component_count=sum(ln.quantity for ln in p.lines if not ln.dnp),
        unmatched=sum(1 for s in status_1.values() if s.status == "unmatched"),
        short=sum(1 for s in status_1.values() if s.status == "short"),
        max_builds=svc.max_builds(db, p),
        updated_at=p.updated_at,
    )


def _detail(db: Session, p: Project, builds: int = 1) -> ProjectDetail:
    db.refresh(p)
    status_n = svc.analyze(db, p, builds)
    parts = {s.id: s for s in summaries(db, [ln.part for ln in p.lines if ln.part])}
    lines = []
    for ln in p.lines:
        st = status_n[ln.id]
        lines.append(
            ProjectLineOut(
                id=ln.id,
                references=ln.references,
                quantity=ln.quantity,
                value=ln.value,
                footprint=ln.footprint,
                symbol=ln.symbol,
                mpn=ln.mpn,
                manufacturer=ln.manufacturer,
                kapsul_id=ln.kapsul_id,
                description=ln.description,
                dnp=ln.dnp,
                fields=ln.fields,
                match=ln.match,
                part=parts.get(ln.part_id) if ln.part_id else None,
                needed=st.needed,
                available=st.available,
                missing=st.missing,
                status=st.status,
            )
        )
    return ProjectDetail(
        **_summary(db, p).model_dump(),
        source=p.source,
        warnings=p.warnings,
        builds=builds,
        lines=lines,
    )


async def _read_bom(files: list[UploadFile]):
    """Lee los archivos subidos y devuelve (líneas agrupadas, advertencias, nombres)."""
    schematics: dict[str, str] = {}
    csv_text: str | None = None
    names: list[str] = []
    for f in files:
        name = (f.filename or "").rsplit("/", 1)[-1]
        data = await f.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, f"«{name}» es demasiado grande")
        lower = name.lower()
        if lower.endswith((".kicad_pro", ".kicad_pcb", ".kicad_prl")):
            continue  # se aceptan junto al proyecto, pero no hacen falta
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        if lower.endswith(".kicad_sch"):
            schematics[name] = text
        elif lower.endswith((".csv", ".tsv", ".txt")):
            if csv_text is not None:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Sube un solo archivo CSV")
            csv_text = text
        else:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"«{name}»: formato no reconocido. Sube los .kicad_sch del proyecto o un BOM .csv",
            )
        names.append(name)
    if schematics and csv_text is not None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Sube los esquemáticos o un CSV, no ambos a la vez"
        )
    if not schematics and csv_text is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No se recibió ningún archivo útil")
    try:
        items, warnings = parse_schematics(schematics) if schematics else parse_csv(csv_text or "")
    except BomError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None
    return group_items(items), warnings, names


def _get(db: Session, project_id: int) -> Project:
    return get_or_404(db, Project, project_id, "Proyecto")


# --- Rutas -------------------------------------------------------------------------------


@router.get("")
def list_projects(db: DB, _: Viewer) -> list[ProjectSummary]:
    projects = db.scalars(select(Project).order_by(Project.updated_at.desc()))
    return [_summary(db, p) for p in projects]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_project(
    db: DB,
    user: Editor,
    name: Annotated[str, Form(min_length=1, max_length=200)],
    description: Annotated[str, Form()] = "",
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> ProjectDetail:
    name = name.strip()
    if db.scalar(select(Project.id).where(func.lower(Project.name) == name.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un proyecto con ese nombre")
    project = Project(name=name, description=description, warnings=[])
    db.add(project)
    if files:
        lines, warnings, names = await _read_bom(files)
        project.source = ", ".join(names)
        project.warnings = warnings
        flush_or_409(db, "Ya existe un proyecto con ese nombre")
        svc.replace_lines(db, project, lines)
    flush_or_409(db, "Ya existe un proyecto con ese nombre")
    audit(db, user, "create", "project", project.id, {"name": project.name})
    db.commit()
    return _detail(db, project)


@router.get("/{project_id}")
def get_project(project_id: int, db: DB, _: Viewer, builds: Builds = 1) -> ProjectDetail:
    return _detail(db, _get(db, project_id), builds)


@router.patch("/{project_id}")
def update_project(project_id: int, body: ProjectUpdate, db: DB, user: Editor) -> ProjectDetail:
    project = _get(db, project_id)
    if body.name is not None:
        project.name = body.name.strip()
    if body.description is not None:
        project.description = body.description
    flush_or_409(db, "Ya existe un proyecto con ese nombre")
    audit(db, user, "update", "project", project.id, body.model_dump(exclude_none=True))
    db.commit()
    return _detail(db, project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, db: DB, user: Editor) -> None:
    project = _get(db, project_id)
    audit(db, user, "delete", "project", project.id, {"name": project.name})
    db.delete(project)
    db.commit()


@router.post("/{project_id}/import")
async def import_bom(
    project_id: int,
    db: DB,
    user: Editor,
    files: Annotated[list[UploadFile], File()],
) -> ProjectDetail:
    """Reemplaza el BOM. Los vínculos hechos a mano se conservan."""
    project = _get(db, project_id)
    lines, warnings, names = await _read_bom(files)
    svc.replace_lines(db, project, lines)
    project.source = ", ".join(names)
    project.warnings = warnings
    project.updated_at = func.now()
    audit(db, user, "import", "project", project.id, {"files": names, "lines": len(lines)})
    db.commit()
    return _detail(db, project)


@router.post("/{project_id}/rematch")
def rematch(project_id: int, db: DB, user: Editor) -> ProjectDetail:
    project = _get(db, project_id)
    svc.rematch(db, project)
    db.commit()
    return _detail(db, project)


@router.put("/{project_id}/lines/{line_id}")
def link_line(
    project_id: int, line_id: int, body: LineLinkIn, db: DB, user: Editor, builds: Builds = 1
) -> ProjectDetail:
    project = _get(db, project_id)
    line = db.get(ProjectLine, line_id)
    if line is None or line.project_id != project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Línea no encontrada")
    if body.part_id is None:
        line.part_id, line.match = None, MatchMethod.NONE
    else:
        get_or_404(db, Part, body.part_id, "Pieza")
        line.part_id, line.match = body.part_id, MatchMethod.MANUAL
    audit(db, user, "link", "project_line", line.id, {"part_id": body.part_id})
    db.commit()
    return _detail(db, project, builds)


@router.get(
    "/{project_id}/shortages.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def shortages_csv(
    project_id: int, db: DB, _: Viewer, builds: Builds = 1, all: bool = False
) -> Response:
    """Faltantes para comprar (o el BOM completo con `all=true`), listo para Excel."""
    project = _get(db, project_id)
    status_n = svc.analyze(db, project, builds)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "Referencias",
            "Valor",
            "Footprint",
            "MPN",
            "Fabricante",
            "Pieza Kapsul",
            "Necesarias",
            "Disponibles",
            "Faltan",
            "Estado",
            "Proveedores",
        ]
    )
    labels = {"ok": "Completo", "short": "Falta", "unmatched": "No está en inventario"}
    for ln in project.lines:
        st = status_n[ln.id]
        if st.status == "dnp" or (not all and st.status == "ok"):
            continue
        suppliers = (
            "; ".join(f"{link.supplier.name} {link.sku}".strip() for link in ln.part.supplier_links)
            if ln.part
            else ""
        )
        w.writerow(
            [
                " ".join(ln.references),
                ln.value,
                ln.footprint,
                ln.mpn or (ln.part.mpn if ln.part else ""),
                ln.manufacturer,
                ln.part.code if ln.part else "",
                f"{st.needed:f}",
                f"{min(st.available, st.needed):f}",
                f"{st.missing:f}",
                labels.get(st.status, st.status),
                suppliers,
            ]
        )
    filename = f"faltantes-{project.name}-x{builds}.csv".replace(" ", "_").replace('"', "")
    # BOM UTF-8 para que Excel muestre bien acentos y Ω.
    return Response(
        "﻿" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{project_id}/build")
def build(project_id: int, body: BuildIn, db: DB, user: Builder) -> BuildOut:
    """Consume las piezas para armar N placas. Se puede deshacer como cualquier operación."""
    project = _get(db, project_id)
    try:
        _, movements, skipped = svc.build(db, user, project, body.builds, body.note)
    except svc.BuildError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    audit(db, user, "build", "project", project.id, {"builds": body.builds})
    op = _operation(db, movements)
    return BuildOut(**op.model_dump(), skipped=skipped)
