"""Inicio de sesión, sesiones y limitación de intentos fallidos."""

import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.models import User, UserSession

# Hash ficticio para que comprobar un usuario inexistente tarde lo mismo que uno real.
_DUMMY_HASH = hash_password("kapsul-dummy-password")

# Limitación simple en memoria: suficiente para un servidor casero de un solo proceso.
MAX_FAILURES = 5
LOCKOUT_SECONDS = 60
_failures: dict[str, list[float]] = defaultdict(list)


def is_locked_out(username: str) -> bool:
    now = time.monotonic()
    recent = [t for t in _failures[username.lower()] if now - t < LOCKOUT_SECONDS]
    _failures[username.lower()] = recent
    return len(recent) >= MAX_FAILURES


def _register_failure(username: str) -> None:
    _failures[username.lower()].append(time.monotonic())


def reset_failures() -> None:
    _failures.clear()


def authenticate(db: Session, username: str, password: str) -> User | None:
    user = db.scalar(select(User).where(func.lower(User.username) == username.lower()))
    if user is None:
        verify_password(_DUMMY_HASH, password)
        _register_failure(username)
        return None
    if not verify_password(user.password_hash, password) or not user.is_active:
        _register_failure(username)
        return None
    _failures.pop(username.lower(), None)
    return user


def create_session(db: Session, user: User, user_agent: str = "") -> tuple[str, UserSession]:
    token = new_session_token()
    now = datetime.now(UTC)
    session = UserSession(
        token_hash=hash_token(token),
        user_id=user.id,
        expires_at=now + timedelta(days=get_settings().session_days),
        user_agent=user_agent[:255],
    )
    user.last_login_at = now
    db.add(session)
    # Limpia sesiones vencidas de paso.
    db.execute(delete(UserSession).where(UserSession.expires_at < now))
    return token, session


def get_session_by_token(db: Session, token: str) -> UserSession | None:
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None or session.expires_at < datetime.now(UTC):
        return None
    return session


def revoke_session(db: Session, token: str) -> None:
    db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))


def revoke_user_sessions(db: Session, user_id: int, keep_session_id: int | None = None) -> None:
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if keep_session_id is not None:
        stmt = stmt.where(UserSession.id != keep_session_id)
    db.execute(stmt)
