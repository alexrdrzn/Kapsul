"""Siembra idempotente: solo inserta lo que falta. Se ejecuta en cada arranque."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import ALL_PERMS, DEFAULT_ROLES
from app.models import AppSetting, Category, Family, Mounting, Package, Role, Supplier
from app.seed import data


def seed_roles(db: Session) -> None:
    """Crea los roles de sistema y les reparte los permisos nuevos de cada versión.

    Un permiso que aparece en una actualización se añade a los roles que lo tienen por
    defecto; los que ya existían no se tocan, para respetar lo que el usuario editó.
    """
    known_setting = db.get(AppSetting, "known_permissions")
    known = set(known_setting.value) if known_setting else None
    roles = {r.name: r for r in db.scalars(select(Role))}
    for name, (description, perms) in DEFAULT_ROLES.items():
        role = roles.get(name)
        if role is None:
            db.add(
                Role(
                    name=name,
                    description=description,
                    permissions=sorted(perms),
                    is_system=True,
                )
            )
        elif known is not None:
            new = {p for p in perms if p not in known} - set(role.permissions)
            if new:
                role.permissions = sorted(set(role.permissions) | new)
    all_perms = sorted(ALL_PERMS)
    if known_setting is None:
        # Bases creadas antes de este registro: se asume que conocían todo menos lo
        # añadido después (proyectos).
        legacy = set(all_perms) - {"project.edit"} if roles else set(all_perms)
        db.add(AppSetting(key="known_permissions", value=sorted(legacy)))
        db.flush()
        if roles:
            seed_roles(db)
    elif set(known_setting.value) != set(all_perms):
        known_setting.value = all_perms


def seed_catalog(db: Session) -> None:
    """Familias, categorías, encapsulados y proveedores, solo si la tabla está vacía.

    Así no se reinsertan cosas que el usuario borró a propósito.
    """
    if db.scalar(select(Family.id).limit(1)) is None:
        families: dict[str, Family] = {}
        for order, (name, color, filament) in enumerate(data.FAMILIES):
            families[name] = Family(name=name, color=color, filament=filament, sort_order=order)
            db.add(families[name])
        db.flush()

        for order, (fam, name, prefix, icon, symbol, params, children) in enumerate(
            data.CATEGORIES
        ):
            parent = Category(
                family=families[fam],
                name=name,
                ref_prefix=prefix,
                icon=icon,
                default_symbol=symbol,
                param_template=params,
                sort_order=order,
            )
            db.add(parent)
            for child_order, (c_name, c_prefix, c_icon, c_symbol, c_params) in enumerate(children):
                db.add(
                    Category(
                        family=families[fam],
                        parent=parent,
                        name=c_name,
                        ref_prefix=c_prefix,
                        icon=c_icon,
                        default_symbol=c_symbol,
                        param_template=c_params,
                        sort_order=child_order,
                    )
                )

    if db.scalar(select(Package.id).limit(1)) is None:
        for name, mounting, pins, footprints in data.PACKAGES:
            db.add(
                Package(
                    name=name, mounting=Mounting(mounting), pin_count=pins, footprints=footprints
                )
            )

    if db.scalar(select(Supplier.id).limit(1)) is None:
        for order, (name, website) in enumerate(data.SUPPLIERS):
            db.add(Supplier(name=name, website=website, sort_order=order))


def run_seed(db: Session) -> None:
    seed_roles(db)
    seed_catalog(db)
    db.commit()
