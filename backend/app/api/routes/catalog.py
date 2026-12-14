"""Listas de referencia del catálogo (solo lectura en la fase 0)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import DB, require
from app.core.permissions import Perm
from app.models import Category, Family, Package, Supplier, User
from app.schemas.catalog import CategoryOut, FamilyOut, PackageOut, SupplierOut

router = APIRouter(tags=["catálogo"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]


@router.get("/families", response_model=list[FamilyOut])
def list_families(db: DB, _: Viewer) -> list[Family]:
    return list(db.scalars(select(Family).order_by(Family.sort_order, Family.name)))


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: DB, _: Viewer) -> list[Category]:
    return list(db.scalars(select(Category).order_by(Category.sort_order, Category.name)))


@router.get("/packages", response_model=list[PackageOut])
def list_packages(db: DB, _: Viewer) -> list[Package]:
    return list(db.scalars(select(Package).order_by(Package.name)))


@router.get("/suppliers", response_model=list[SupplierOut])
def list_suppliers(db: DB, _: Viewer) -> list[Supplier]:
    return list(db.scalars(select(Supplier).order_by(Supplier.sort_order, Supplier.name)))
