"""Almacenamiento de archivos adjuntos en disco (deduplicados por sha256)."""

import hashlib
import mimetypes
import os
import tempfile
from pathlib import Path
from typing import BinaryIO
from urllib.parse import unquote, urlparse

import httpx
from PIL import Image, ImageOps
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Attachment

MAX_UPLOAD = 100 * 1024 * 1024  # 100 MB
THUMB_SIZE = 600


class FileTooLarge(ValueError):
    pass


def storage_root() -> Path:
    root = get_settings().storage_dir
    root.mkdir(parents=True, exist_ok=True)
    return root


def file_path(a: Attachment) -> Path:
    return storage_root() / a.storage_path


def thumb_path(sha256: str) -> Path:
    return storage_root() / "thumbs" / f"{sha256}.webp"


def store_stream(stream: BinaryIO, filename: str, content_type: str | None) -> dict:
    """Guarda el contenido y devuelve los campos para crear el Attachment."""
    root = storage_root()
    digest = hashlib.sha256()
    size = 0
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as tmp:
        try:
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise FileTooLarge("El archivo supera los 100 MB")
                digest.update(chunk)
                tmp.write(chunk)
        except BaseException:
            tmp.close()
            os.unlink(tmp.name)
            raise
    sha = digest.hexdigest()
    ext = Path(filename).suffix.lower()[:10]
    rel = f"{sha[:2]}/{sha}{ext}"
    dest = root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        os.unlink(tmp.name)
    else:
        os.replace(tmp.name, dest)
    ctype = content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return {
        "filename": Path(filename).name[:255] or "archivo",
        "content_type": ctype,
        "size": size,
        "sha256": sha,
        "storage_path": rel,
    }


def make_thumbnail(a: Attachment) -> bool:
    """Miniatura webp para fotos. Devuelve False si no es una imagen legible."""
    dest = thumb_path(a.sha256)
    if dest.exists():
        return True
    try:
        with Image.open(file_path(a)) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((THUMB_SIZE, THUMB_SIZE))
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            dest.parent.mkdir(parents=True, exist_ok=True)
            img.save(dest, "WEBP", quality=82)
        return True
    except (OSError, Image.DecompressionBombError):
        return False


def download(url: str) -> tuple[BinaryIO, str, str | None]:
    """Descarga un archivo (p. ej. un datasheet) y devuelve (archivo, nombre, content-type)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Solo se aceptan enlaces http o https")
    # Se devuelve abierto al llamador, que lo cierra con "with".
    tmp = tempfile.TemporaryFile()  # noqa: SIM115
    headers = {"User-Agent": "Mozilla/5.0 (Kapsul inventario)"}
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=30, headers=headers) as r:
            if r.status_code >= 400:
                raise ValueError(f"El servidor respondió con error {r.status_code}")
            size = 0
            for chunk in r.iter_bytes():
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise FileTooLarge("El archivo supera los 100 MB")
                tmp.write(chunk)
            ctype = r.headers.get("content-type", "").split(";")[0].strip() or None
            final = urlparse(str(r.url))
    except BaseException:
        tmp.close()
        raise
    tmp.seek(0)
    name = unquote(Path(final.path).name) or "descarga"
    if "." not in name and ctype:
        name += mimetypes.guess_extension(ctype) or ""
    return tmp, name, ctype


def delete_attachment_files(db: Session, attachments: list[Attachment]) -> None:
    """Borra del disco los archivos que ya no usa ningún adjunto (llamar tras el commit)."""
    for a in attachments:
        still_used = db.scalar(
            select(func.count(Attachment.id)).where(Attachment.sha256 == a.sha256)
        )
        if still_used:
            continue
        for path in (storage_root() / a.storage_path, thumb_path(a.sha256)):
            path.unlink(missing_ok=True)
