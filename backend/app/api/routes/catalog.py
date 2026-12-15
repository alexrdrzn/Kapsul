"""Catálogo: familias, categorías, encapsulados, proveedores, fabricantes y piezas."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import DB, require
from app.api.utils import bad_request, flush_or_409, get_or_404
from app.core.permissions import Perm
from app.models import (
    Attachment,
    Category,
    Family,
    Lot,
    Manufacturer,
    Package,
    Part,
    PartSupplierLink,
    Supplier,
    User,
)
from app.schemas.catalog import (
    CategoryIn,
    CategoryOut,
    DuplicateCandidate,
    FamilyIn,
    FamilyOut,
    ManufacturerIn,
    ManufacturerOut,
    PackageIn,
    PackageOut,
    PartDetail,
    PartIn,
    PartList,
    SupplierIn,
    SupplierOut,
)
from app.services import catalog as svc
from app.services.audit import audit
from app.services.files import delete_attachment_files
from app.services.locations import descendant_ids
from app.services.units import ParamsError, normalize_params

router = APIRouter(tags=["catálogo"])

Viewer = Annotated[User, Depends(require(Perm.CATALOG_VIEW))]
Editor = Annotated[User, Depends(require(Perm.CATALOG_EDIT))]


# --- Familias ---------------------------------------------------------------------------


@router.get("/families", response_model=list[FamilyOut])
def list_families(db: DB, _: Viewer) -> list[Family]:
    return list(db.scalars(select(Family).order_by(Family.sort_order, Family.name)))


@router.post("/families", response_model=FamilyOut, status_code=201)
def create_family(body: FamilyIn, db: DB, user: Editor) -> Family:
    fam = Family(**body.model_dump())
    db.add(fam)
    flush_or_409(db, "Ya existe una familia con ese nombre")
    audit(db, user, "create", "family", fam.id, body.model_dump())
    db.commit()
    return fam


@router.patch("/families/{family_id}", response_model=FamilyOut)
def update_family(family_id: int, body: FamilyIn, db: DB, user: Editor) -> Family:
    fam = get_or_404(db, Family, family_id, "Familia")
    for k, v in body.model_dump().items():
        setattr(fam, k, v)
    flush_or_409(db, "Ya existe una familia con ese nombre")
    audit(db, user, "update", "family", fam.id, body.model_dump())
    db.commit()
    return fam


@router.delete("/families/{family_id}", status_code=204)
def delete_family(family_id: int, db: DB, user: Editor) -> None:
    fam = get_or_404(db, Family, family_id, "Familia")
    if db.scalar(select(func.count(Category.id)).where(Category.family_id == fam.id)):
        raise bad_request("La familia tiene categorías")
    db.delete(fam)
    audit(db, user, "delete", "family", family_id, {"name": fam.name})
    db.commit()


# --- Categorías ----------------------------------------------------------------------------


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: DB, _: Viewer) -> list[Category]:
    return list(db.scalars(select(Category).order_by(Category.sort_order, Category.name)))


def _check_category_parent(db: Session, category_id: int | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    get_or_404(db, Category, parent_id, "Categoría padre")
    if category_id is not None:
        current: int | None = parent_id
        seen = set()
        while current is not None and current not in seen:
            if current == category_id:
                raise bad_request("Una categoría no puede quedar dentro de sí misma")
            seen.add(current)
            current = db.scalar(select(Category.parent_id).where(Category.id == current))


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, db: DB, user: Editor) -> Category:
    get_or_404(db, Family, body.family_id, "Familia")
    _check_category_parent(db, None, body.parent_id)
    data = body.model_dump()
    cat = Category(**data)
    db.add(cat)
    flush_or_409(db, "Ya existe una categoría con ese nombre en ese nivel")
    audit(db, user, "create", "category", cat.id, data)
    db.commit()
    return cat


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, body: CategoryIn, db: DB, user: Editor) -> Category:
    cat = get_or_404(db, Category, category_id, "Categoría")
    get_or_404(db, Family, body.family_id, "Familia")
    _check_category_parent(db, cat.id, body.parent_id)
    data = body.model_dump()
    for k, v in data.items():
        setattr(cat, k, v)
    flush_or_409(db, "Ya existe una categoría con ese nombre en ese nivel")
    audit(db, user, "update", "category", cat.id, data)
    db.commit()
    return cat


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: int, db: DB, user: Editor) -> None:
    cat = get_or_404(db, Category, category_id, "Categoría")
    if db.scalar(select(func.count(Part.id)).where(Part.category_id == cat.id)):
        raise bad_request("La categoría tiene piezas")
    if db.scalar(select(func.count(Category.id)).where(Category.parent_id == cat.id)):
        raise bad_request("La categoría tiene subcategorías")
    db.delete(cat)
    audit(db, user, "delete", "category", category_id, {"name": cat.name})
    db.commit()


# --- Encapsulados -------------------------------------------------------------------------


@router.get("/packages", response_model=list[PackageOut])
def list_packages(db: DB, _: Viewer) -> list[Package]:
    return list(db.scalars(select(Package).order_by(Package.mounting, Package.name)))


@router.post("/packages", response_model=PackageOut, status_code=201)
def create_package(body: PackageIn, db: DB, user: Editor) -> Package:
    pkg = Package(**body.model_dump())
    db.add(pkg)
    flush_or_409(db, "Ya existe un encapsulado con ese nombre")
    audit(db, user, "create", "package", pkg.id, body.model_dump(mode="json"))
    db.commit()
    return pkg


@router.patch("/packages/{package_id}", response_model=PackageOut)
def update_package(package_id: int, body: PackageIn, db: DB, user: Editor) -> Package:
    pkg = get_or_404(db, Package, package_id, "Encapsulado")
    for k, v in body.model_dump().items():
        setattr(pkg, k, v)
    flush_or_409(db, "Ya existe un encapsulado con ese nombre")
    audit(db, user, "update", "package", pkg.id, body.model_dump(mode="json"))
    db.commit()
    return pkg


@router.delete("/packages/{package_id}", status_code=204)
def delete_package(package_id: int, db: DB, user: Editor) -> None:
    pkg = get_or_404(db, Package, package_id, "Encapsulado")
    if db.scalar(select(func.count(Part.id)).where(Part.package_id == pkg.id)):
        raise bad_request("Hay piezas con este encapsulado")
    db.delete(pkg)
    audit(db, user, "delete", "package", package_id, {"name": pkg.name})
    db.commit()


# --- Proveedores y fabricantes ----------------------------------------------------------------


@router.get("/suppliers", response_model=list[SupplierOut])
def list_suppliers(db: DB, _: Viewer) -> list[Supplier]:
    return list(db.scalars(select(Supplier).order_by(Supplier.sort_order, Supplier.name)))


@router.post("/suppliers", response_model=SupplierOut, status_code=201)
def create_supplier(body: SupplierIn, db: DB, user: Editor) -> Supplier:
    sup = Supplier(**body.model_dump())
    db.add(sup)
    flush_or_409(db, "Ya existe un proveedor con ese nombre")
    audit(db, user, "create", "supplier", sup.id, body.model_dump())
    db.commit()
    return sup


@router.patch("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(supplier_id: int, body: SupplierIn, db: DB, user: Editor) -> Supplier:
    sup = get_or_404(db, Supplier, supplier_id, "Proveedor")
    for k, v in body.model_dump().items():
        setattr(sup, k, v)
    flush_or_409(db, "Ya existe un proveedor con ese nombre")
    audit(db, user, "update", "supplier", sup.id, body.model_dump())
    db.commit()
    return sup


@router.get("/manufacturers", response_model=list[ManufacturerOut])
def list_manufacturers(db: DB, _: Viewer) -> list[Manufacturer]:
    return list(db.scalars(select(Manufacturer).order_by(Manufacturer.name)))


@router.patch("/manufacturers/{manufacturer_id}", response_model=ManufacturerOut)
def update_manufacturer(
    manufacturer_id: int, body: ManufacturerIn, db: DB, user: Editor
) -> Manufacturer:
    man = get_or_404(db, Manufacturer, manufacturer_id, "Fabricante")
    man.name, man.website = body.name, body.website
    flush_or_409(db, "Ya existe un fabricante con ese nombre")
    audit(db, user, "update", "manufacturer", man.id, body.model_dump())
    db.commit()
    return man


# --- Piezas --------------------------------------------------------------------------------


def _manufacturer(db: Session, name: str) -> Manufacturer | None:
    name = name.strip()
    if not name:
        return None
    man = db.scalar(select(Manufacturer).where(func.lower(Manufacturer.name) == name.lower()))
    if man is None:
        man = Manufacturer(name=name)
        db.add(man)
        db.flush()
    return man


def _apply_part(db: Session, part: Part, body: PartIn) -> None:
    category = get_or_404(db, Category, body.category_id, "Categoría")
    if body.package_id is not None:
        get_or_404(db, Package, body.package_id, "Encapsulado")
    try:
        params = normalize_params(body.params, category.param_template)
    except ParamsError as e:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, {"message": str(e), "fields": e.errors}
        ) from None
    part.name = body.name.strip()
    part.description = body.description
    part.category = category
    part.manufacturer = _manufacturer(db, body.manufacturer)
    part.mpn = body.mpn.strip()
    part.package_id = body.package_id
    part.symbol_override = body.symbol_override.strip()
    part.footprint_override = body.footprint_override.strip()
    part.params = params
    part.lifecycle = body.lifecycle
    part.unit = body.unit
    part.min_stock = body.min_stock
    part.alert_enabled = body.alert_enabled
    part.msl = body.msl
    part.esd_sensitive = body.esd_sensitive
    part.rohs = body.rohs
    part.notes = body.notes
    part.tags = sorted({t.strip() for t in body.tags if t.strip()})
    for link in body.supplier_links:
        get_or_404(db, Supplier, link.supplier_id, "Proveedor")
    part.supplier_links = [PartSupplierLink(**link.model_dump()) for link in body.supplier_links]


@router.get("/parts", response_model=PartList)
def list_parts(
    db: DB,
    _: Viewer,
    q: str = "",
    category_id: int | None = None,
    family_id: int | None = None,
    package_id: int | None = None,
    mounting: str | None = Query(default=None, pattern="^(smd|tht|other)$"),
    location_id: int | None = None,
    stock: str | None = Query(default=None, pattern="^(in|low|out)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PartList:
    parts, total = svc.search_parts(
        db,
        q=q,
        category_id=category_id,
        family_id=family_id,
        package_id=package_id,
        mounting=mounting,
        location_ids=descendant_ids(db, location_id) if location_id else None,
        stock=stock,
        limit=limit,
        offset=offset,
    )
    return PartList(items=svc.summaries(db, parts), total=total)


@router.post("/parts/check-duplicates", response_model=list[DuplicateCandidate])
def check_duplicates(
    body: PartIn, db: DB, _: Viewer, exclude_id: int | None = None
) -> list[DuplicateCandidate]:
    category = get_or_404(db, Category, body.category_id, "Categoría")
    try:
        params = normalize_params(body.params, category.param_template)
    except ParamsError:
        params = {}
    found = svc.find_duplicates(
        db,
        name=body.name,
        mpn=body.mpn,
        category_id=body.category_id,
        package_id=body.package_id,
        params=params,
        exclude_id=exclude_id,
    )
    sums = svc.summaries(db, [p for p, _ in found])
    return [DuplicateCandidate(part=s, reason=r) for s, (_, r) in zip(sums, found, strict=True)]


@router.post("/parts", response_model=PartDetail, status_code=201)
def create_part(body: PartIn, db: DB, user: Editor) -> PartDetail:
    part = Part(created_by_id=user.id)
    _apply_part(db, part, body)
    db.add(part)
    db.flush()
    audit(db, user, "create", "part", part.id, body.model_dump(mode="json"))
    db.commit()
    return svc.part_detail(db, part)


@router.get("/parts/{part_id}", response_model=PartDetail)
def get_part(part_id: int, db: DB, _: Viewer) -> PartDetail:
    return svc.part_detail(db, get_or_404(db, Part, part_id, "Pieza"))


@router.put("/parts/{part_id}", response_model=PartDetail)
def update_part(part_id: int, body: PartIn, db: DB, user: Editor) -> PartDetail:
    part = get_or_404(db, Part, part_id, "Pieza")
    _apply_part(db, part, body)
    audit(db, user, "update", "part", part.id, body.model_dump(mode="json"))
    db.commit()
    db.refresh(part)
    return svc.part_detail(db, part)


@router.delete("/parts/{part_id}", status_code=204)
def delete_part(part_id: int, db: DB, user: Editor) -> None:
    part = get_or_404(db, Part, part_id, "Pieza")
    if db.scalar(select(func.count(Lot.id)).where(Lot.part_id == part.id)):
        raise bad_request("La pieza tiene lotes registrados; no se puede borrar")
    attachments = list(db.scalars(select(Attachment).where(Attachment.part_id == part.id)))
    db.delete(part)
    audit(db, user, "delete", "part", part_id, {"name": part.name, "mpn": part.mpn})
    db.commit()
    delete_attachment_files(db, attachments)
