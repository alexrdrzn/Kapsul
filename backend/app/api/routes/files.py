"""Adjuntos de piezas: fotos, datasheets y otros archivos."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from app.api.deps import DB, require
from app.api.utils import bad_request, get_or_404
from app.core.permissions import Perm
from app.models import Attachment, AttachmentKind, Part, User
from app.schemas.catalog import AttachmentOut
from app.services import files as fs
from app.services.audit import audit
from app.services.catalog import attachment_out

router = APIRouter(tags=["archivos"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]
Uploader = Annotated[User, Depends(require(Perm.FILE_UPLOAD))]


class FromUrlIn(BaseModel):
    url: str = Field(min_length=8, max_length=1000)
    kind: AttachmentKind = AttachmentKind.DATASHEET


def _save(db: DB, part: Part, user: User, kind: AttachmentKind, stored: dict, source_url=""):
    if kind == AttachmentKind.PHOTO and not stored["content_type"].startswith("image/"):
        raise bad_request("La foto debe ser una imagen")
    has_primary = db.scalar(
        select(Attachment.id).where(
            Attachment.part_id == part.id, Attachment.kind == kind, Attachment.is_primary
        )
    )
    a = Attachment(
        part_id=part.id,
        kind=kind,
        is_primary=has_primary is None,
        source_url=source_url,
        uploaded_by_id=user.id,
        **stored,
    )
    if kind == AttachmentKind.PHOTO and not fs.make_thumbnail(a):
        raise bad_request("No se pudo leer la imagen (¿formato HEIC? usa JPG o PNG)")
    db.add(a)
    db.flush()
    audit(db, user, "create", "attachment", a.id, {"part_id": part.id, "kind": kind})
    db.commit()
    return attachment_out(a)


@router.post("/parts/{part_id}/attachments", response_model=AttachmentOut, status_code=201)
def upload_attachment(
    part_id: int,
    db: DB,
    user: Uploader,
    file: UploadFile,
    kind: Annotated[AttachmentKind, Form()] = AttachmentKind.OTHER,
) -> AttachmentOut:
    part = get_or_404(db, Part, part_id, "Pieza")
    try:
        stored = fs.store_stream(file.file, file.filename or "archivo", file.content_type)
    except fs.FileTooLarge as e:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(e)) from None
    return _save(db, part, user, kind, stored)


@router.post("/parts/{part_id}/attachments/from-url", response_model=AttachmentOut, status_code=201)
def attachment_from_url(part_id: int, body: FromUrlIn, db: DB, user: Uploader) -> AttachmentOut:
    """Descarga y guarda el archivo (los enlaces de datasheets se rompen con el tiempo)."""
    part = get_or_404(db, Part, part_id, "Pieza")
    try:
        stream, name, ctype = fs.download(body.url)
        with stream:
            stored = fs.store_stream(stream, name, ctype)
    except fs.FileTooLarge as e:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(e)) from None
    except ValueError as e:
        raise bad_request(str(e)) from None
    except Exception:
        raise bad_request("No se pudo descargar el archivo de ese enlace") from None
    return _save(db, part, user, body.kind, stored, source_url=body.url)


@router.get("/attachments/{attachment_id}/file", include_in_schema=False)
def get_attachment_file(attachment_id: int, db: DB, _: Viewer) -> FileResponse:
    a = get_or_404(db, Attachment, attachment_id, "Archivo")
    path = fs.file_path(a)
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El archivo no está en el disco")
    return FileResponse(
        path, media_type=a.content_type, filename=a.filename, content_disposition_type="inline"
    )


@router.get("/attachments/{attachment_id}/thumb", include_in_schema=False)
def get_attachment_thumb(attachment_id: int, db: DB, _: Viewer) -> FileResponse:
    a = get_or_404(db, Attachment, attachment_id, "Archivo")
    if a.kind != AttachmentKind.PHOTO or not fs.make_thumbnail(a):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sin miniatura")
    return FileResponse(
        fs.thumb_path(a.sha256),
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.post("/attachments/{attachment_id}/primary", response_model=AttachmentOut)
def set_primary(attachment_id: int, db: DB, user: Uploader) -> AttachmentOut:
    a = get_or_404(db, Attachment, attachment_id, "Archivo")
    db.execute(
        update(Attachment)
        .where(Attachment.part_id == a.part_id, Attachment.kind == a.kind)
        .values(is_primary=False)
    )
    a.is_primary = True
    audit(db, user, "update", "attachment", a.id, {"is_primary": True})
    db.commit()
    return attachment_out(a)


@router.delete("/attachments/{attachment_id}", status_code=204)
def delete_attachment(attachment_id: int, db: DB, user: Uploader) -> None:
    a = get_or_404(db, Attachment, attachment_id, "Archivo")
    was_primary, part_id, kind = a.is_primary, a.part_id, a.kind
    db.delete(a)
    db.flush()
    if was_primary:
        nxt = db.scalar(
            select(Attachment)
            .where(Attachment.part_id == part_id, Attachment.kind == kind)
            .order_by(Attachment.id)
        )
        if nxt:
            nxt.is_primary = True
    audit(db, user, "delete", "attachment", attachment_id, {"filename": a.filename})
    db.commit()
    fs.delete_attachment_files(db, [a])
