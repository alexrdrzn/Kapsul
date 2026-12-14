from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, require
from app.core.permissions import PERMISSION_LABELS, Perm
from app.core.security import hash_password
from app.models import Role, User
from app.schemas.auth import UserOut
from app.schemas.users import (
    PermissionOut,
    RoleCreate,
    RoleOut,
    RoleUpdate,
    UserCreate,
    UserUpdate,
)
from app.services.audit import audit
from app.services.auth import revoke_user_sessions

router = APIRouter(tags=["usuarios"])

UserAdmin = Annotated[User, Depends(require(Perm.USER_MANAGE))]
RoleAdmin = Annotated[User, Depends(require(Perm.ROLE_MANAGE))]


def _get_role(db: DB, role_id: int) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El rol no existe")
    return role


def _active_user_managers(db: DB) -> int:
    """Usuarios activos que pueden administrar usuarios (evita quedarse sin admin)."""
    return db.scalar(
        select(func.count(User.id))
        .join(Role)
        .where(User.is_active, Role.permissions.contains([Perm.USER_MANAGE.value]))
    )


def _validate_perms(perms: list[str]) -> list[str]:
    valid = {p.value for p in Perm}
    unknown = sorted(set(perms) - valid)
    if unknown:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Permisos desconocidos: {', '.join(unknown)}"
        )
    return sorted(set(perms))


# --- Usuarios --------------------------------------------------------------------


@router.get("/users", response_model=list[UserOut])
def list_users(db: DB, _: UserAdmin) -> list[User]:
    return list(db.scalars(select(User).order_by(User.username)))


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, db: DB, admin: UserAdmin) -> User:
    user = User(
        username=body.username,
        display_name=body.display_name,
        email=body.email,
        password_hash=hash_password(body.password),
        role=_get_role(db, body.role_id),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ese nombre de usuario ya existe") from None
    audit(db, admin, "create", "user", user.id, {"username": user.username})
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, db: DB, admin: UserAdmin) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuario no encontrado")

    changes = body.model_dump(exclude_unset=True)
    if "display_name" in changes:
        user.display_name = body.display_name
    if "email" in changes:
        user.email = body.email
    if body.role_id is not None:
        user.role = _get_role(db, body.role_id)
    if body.is_active is not None:
        if not body.is_active and user.id == admin.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "No puedes desactivarte a ti mismo")
        user.is_active = body.is_active
    if body.password is not None:
        user.password_hash = hash_password(body.password)

    db.flush()
    if _active_user_managers(db) == 0:
        db.rollback()
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Debe quedar al menos un usuario activo que pueda administrar usuarios",
        )
    if body.password is not None or body.is_active is False:
        revoke_user_sessions(db, user.id)

    changes.pop("password", None)
    audit(db, admin, "update", "user", user.id, changes)
    db.commit()
    return user


# --- Roles y permisos ----------------------------------------------------------------


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(_: UserAdmin) -> list[PermissionOut]:
    return [PermissionOut(code=p.value, label=PERMISSION_LABELS[p]) for p in Perm]


@router.get("/roles", response_model=list[RoleOut])
def list_roles(db: DB, _: UserAdmin) -> list[Role]:
    return list(db.scalars(select(Role).order_by(Role.id)))


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(body: RoleCreate, db: DB, admin: RoleAdmin) -> Role:
    role = Role(
        name=body.name,
        description=body.description,
        permissions=_validate_perms(body.permissions),
    )
    db.add(role)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un rol con ese nombre") from None
    audit(db, admin, "create", "role", role.id, body.model_dump())
    db.commit()
    return role


@router.patch("/roles/{role_id}", response_model=RoleOut)
def update_role(role_id: int, body: RoleUpdate, db: DB, admin: RoleAdmin) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rol no encontrado")
    if role.is_system and role.name == "admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El rol admin no se puede modificar")
    if body.name is not None:
        role.name = body.name
    if body.description is not None:
        role.description = body.description
    if body.permissions is not None:
        role.permissions = _validate_perms(body.permissions)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un rol con ese nombre") from None
    if _active_user_managers(db) == 0:
        db.rollback()
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Debe quedar al menos un usuario activo que pueda administrar usuarios",
        )
    audit(db, admin, "update", "role", role.id, body.model_dump(exclude_unset=True))
    db.commit()
    return role


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_role(role_id: int, db: DB, admin: RoleAdmin) -> None:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rol no encontrado")
    if role.is_system:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Los roles de sistema no se pueden borrar")
    if db.scalar(select(func.count(User.id)).where(User.role_id == role.id)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Hay usuarios con este rol")
    db.delete(role)
    audit(db, admin, "delete", "role", role_id, {"name": role.name})
    db.commit()
