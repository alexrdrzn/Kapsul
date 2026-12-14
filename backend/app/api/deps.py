"""Dependencias comunes: base de datos, usuario actual y permisos."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.permissions import Perm
from app.models import User, UserSession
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


def get_current_user(session: CurrentSession) -> User:
    return session.user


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
