"""Siembra idempotente: solo inserta lo que falta. Se ejecuta en cada arranque."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import DEFAULT_ROLES
from app.models import Category, Family, Mounting, Package, Role, Supplier
from app.seed import data


def seed_roles(db: Session) -> None:
    existing = set(db.scalars(select(Role.name)))
    for name, (description, perms) in DEFAULT_ROLES.items():
        if name not in existing:
            db.add(
                Role(
                    name=name,
                    description=description,
                    permissions=sorted(perms),
                    is_system=True,
                )
            )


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
