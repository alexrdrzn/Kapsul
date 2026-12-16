"""Tokens de API de solo lectura (para la biblioteca HTTP de KiCad y otras integraciones)."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import API_TOKEN_PREFIX, DB, require
from app.api.utils import get_or_404
from app.core.permissions import Perm
from app.core.security import hash_token
from app.models import ApiToken, User
from app.schemas.kicad import ApiTokenCreated, ApiTokenIn, ApiTokenOut
from app.services.audit import audit

router = APIRouter(prefix="/api-tokens", tags=["tokens"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]


@router.get("")
def list_tokens(db: DB, user: Viewer) -> list[ApiTokenOut]:
    rows = db.scalars(select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.id))
    return [ApiTokenOut.model_validate(t) for t in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_token(body: ApiTokenIn, db: DB, user: Viewer) -> ApiTokenCreated:
    name = body.name.strip()
    if not name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ponle un nombre al token")
    token = API_TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = ApiToken(
        user_id=user.id, name=name[:100], token_hash=hash_token(token), prefix=token[:10]
    )
    db.add(row)
    db.flush()
    audit(db, user, "create", "api_token", row.id, {"name": row.name})
    db.commit()
    return ApiTokenCreated(**ApiTokenOut.model_validate(row).model_dump(), token=token)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_token(token_id: int, db: DB, user: Viewer) -> None:
    row = get_or_404(db, ApiToken, token_id, "Token")
    if row.user_id != user.id and Perm.USER_MANAGE not in user.permissions:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Token no encontrado")
    audit(db, user, "delete", "api_token", row.id, {"name": row.name})
    db.delete(row)
    db.commit()
