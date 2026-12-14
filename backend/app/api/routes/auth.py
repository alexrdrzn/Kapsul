from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import func, select, text

from app.api.deps import DB, CurrentSession, CurrentUser, get_token
from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.models import Role, User
from app.schemas.auth import (
    ChangePasswordIn,
    LoginIn,
    LoginOut,
    MeOut,
    SetupIn,
    SetupStatusOut,
)
from app.services import auth as auth_service
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])


def me_out(user: User) -> MeOut:
    data = MeOut.model_validate(user, from_attributes=True).model_dump(exclude={"permissions"})
    return MeOut(**data, permissions=sorted(user.permissions))


def _set_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def _login_response(db: DB, user: User, request: Request, response: Response) -> LoginOut:
    token, _ = auth_service.create_session(db, user, request.headers.get("user-agent", ""))
    audit(db, user, "login", "user", user.id)
    db.commit()
    _set_cookie(response, token)
    return LoginOut(token=token, user=me_out(user))


@router.get("/setup", response_model=SetupStatusOut)
def setup_status(db: DB) -> SetupStatusOut:
    """Indica si falta crear la primera cuenta de administrador."""
    return SetupStatusOut(needs_setup=db.scalar(select(func.count(User.id))) == 0)


@router.post("/setup", response_model=LoginOut, status_code=status.HTTP_201_CREATED)
def setup(body: SetupIn, db: DB, request: Request, response: Response) -> LoginOut:
    """Crea la primera cuenta (administrador). Solo funciona si no existe ningún usuario."""
    # Candado para que dos peticiones simultáneas no creen dos administradores.
    db.execute(text("SELECT pg_advisory_xact_lock(4242)"))
    if db.scalar(select(func.count(User.id))) > 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "La configuración inicial ya se realizó")
    admin_role = db.scalar(select(Role).where(Role.name == "admin"))
    if admin_role is None:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Falta el rol admin")
    user = User(
        username=body.username,
        display_name=body.display_name,
        email=body.email,
        password_hash=hash_password(body.password),
        role=admin_role,
    )
    db.add(user)
    db.flush()
    audit(db, user, "create", "user", user.id, {"setup": True})
    return _login_response(db, user, request, response)


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, db: DB, request: Request, response: Response) -> LoginOut:
    if auth_service.is_locked_out(body.username):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Demasiados intentos fallidos. Espera un minuto.",
        )
    user = auth_service.authenticate(db, body.username, body.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario o contraseña incorrectos")
    return _login_response(db, user, request, response)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(db: DB, request: Request, response: Response) -> None:
    token = get_token(request)
    if token:
        auth_service.revoke_session(db, token)
        db.commit()
    response.delete_cookie(get_settings().session_cookie_name, path="/")


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser) -> MeOut:
    return me_out(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: ChangePasswordIn, session: CurrentSession, db: DB) -> None:
    user = session.user
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La contraseña actual no es correcta")
    user.password_hash = hash_password(body.new_password)
    # Cierra las demás sesiones abiertas.
    auth_service.revoke_user_sessions(db, user.id, keep_session_id=session.id)
    audit(db, user, "change_password", "user", user.id)
    db.commit()
