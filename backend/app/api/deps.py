"""Dependencias comunes: base de datos, usuario actual y permisos."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.permissions import Perm
from app.core.security import hash_token
from app.models import ApiToken, User, UserSession
from app.services.auth import get_session_by_token

DB = Annotated[Session, Depends(get_db)]


def get_token(request: Request) -> str | None:
    """Toma el token del header Authorization (apps) o de la cookie (web)."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return request.cookies.get(get_settings().session_cookie_name)


def get_current_session(request: Request, db: DB) -> UserSession:
    token = get_token(request)
    session = get_session_by_token(db, token) if token else None
    if session is None or not session.user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión no válida o expirada")
    return session


CurrentSession = Annotated[UserSession, Depends(get_current_session)]


API_TOKEN_PREFIX = "kps_"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _user_from_api_token(db: Session, token: str, method: str) -> User:
    api_token = db.scalar(select(ApiToken).where(ApiToken.token_hash == hash_token(token)))
    if api_token is None or not api_token.user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token de API no válido")
    if method not in SAFE_METHODS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Los tokens de API solo permiten consultar")
    now = datetime.now(UTC)
    if api_token.last_used_at is None or now - api_token.last_used_at > timedelta(minutes=5):
        api_token.last_used_at = now
        db.commit()
    return api_token.user


def get_current_user(request: Request, db: DB) -> User:
    """Usuario de la sesión (cookie o Bearer) o de un token de API.

    KiCad manda los tokens como `Authorization: Token <token>`; también se aceptan
    como Bearer si empiezan con `kps_`.
    """
    auth = request.headers.get("authorization", "")
    scheme, _, value = auth.partition(" ")
    value = value.strip()
    if scheme.lower() == "token" or (
        scheme.lower() == "bearer" and value.startswith(API_TOKEN_PREFIX)
    ):
        return _user_from_api_token(db, value, request.method)
    return get_current_session(request, db).user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(*perms: Perm) -> Callable[[User], User]:
    """Exige que el usuario tenga todos los permisos indicados."""

    def checker(user: CurrentUser) -> User:
        missing = [p for p in perms if p not in user.permissions]
        if missing:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"Permiso requerido: {', '.join(missing)}"
            )
        return user

    return checker
