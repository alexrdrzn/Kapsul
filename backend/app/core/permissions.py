"""Catálogo de permisos y roles predefinidos.

Los permisos viven en código; los roles (en la BD) son conjuntos editables de permisos.
"""

from enum import StrEnum


class Perm(StrEnum):
    # Catálogo: piezas, categorías, encapsulados, fabricantes, proveedores
    CATALOG_VIEW = "catalog.view"
    CATALOG_EDIT = "catalog.edit"
    # Ubicaciones
    LOCATION_EDIT = "location.edit"
    # Stock
    STOCK_INTAKE = "stock.intake"  # dar de alta lotes
    STOCK_CONSUME = "stock.consume"  # consumir y devolver
    STOCK_TRANSFER = "stock.transfer"
    STOCK_ADJUST = "stock.adjust"  # ajustes y bajas
    # Archivos
    FILE_UPLOAD = "file.upload"
    # Proyectos de KiCad (importar BOM, vincular piezas)
    PROJECT_EDIT = "project.edit"
    # Administración
    USER_MANAGE = "user.manage"
    ROLE_MANAGE = "role.manage"
    AUDIT_VIEW = "audit.view"
    SETTINGS_MANAGE = "settings.manage"


PERMISSION_LABELS: dict[Perm, str] = {
    Perm.CATALOG_VIEW: "Consultar catálogo e inventario",
    Perm.CATALOG_EDIT: "Crear y editar piezas, categorías y encapsulados",
    Perm.LOCATION_EDIT: "Crear y editar ubicaciones",
    Perm.STOCK_INTAKE: "Dar de alta lotes (ingresos)",
    Perm.STOCK_CONSUME: "Consumir y devolver piezas",
    Perm.STOCK_TRANSFER: "Trasladar lotes entre ubicaciones",
    Perm.STOCK_ADJUST: "Ajustar stock y dar de baja",
    Perm.FILE_UPLOAD: "Subir fotos, datasheets y modelos",
    Perm.PROJECT_EDIT: "Crear e importar proyectos de KiCad",
    Perm.USER_MANAGE: "Administrar usuarios",
    Perm.ROLE_MANAGE: "Administrar roles",
    Perm.AUDIT_VIEW: "Ver registro de auditoría",
    Perm.SETTINGS_MANAGE: "Cambiar la configuración",
}

ALL_PERMS = frozenset(Perm)

# Roles creados por la semilla inicial. `is_system=True` impide borrarlos.
DEFAULT_ROLES: dict[str, tuple[str, frozenset[Perm]]] = {
    "admin": ("Acceso total", ALL_PERMS),
    "editor": (
        "Edita catálogo, ubicaciones y stock",
        frozenset(
            {
                Perm.CATALOG_VIEW,
                Perm.CATALOG_EDIT,
                Perm.LOCATION_EDIT,
                Perm.STOCK_INTAKE,
                Perm.STOCK_CONSUME,
                Perm.STOCK_TRANSFER,
                Perm.STOCK_ADJUST,
                Perm.FILE_UPLOAD,
                Perm.PROJECT_EDIT,
            }
        ),
    ),
    "operador": (
        "Consume, devuelve y traslada piezas",
        frozenset({Perm.CATALOG_VIEW, Perm.STOCK_CONSUME, Perm.STOCK_TRANSFER}),
    ),
    "lector": ("Solo consulta", frozenset({Perm.CATALOG_VIEW})),
}
