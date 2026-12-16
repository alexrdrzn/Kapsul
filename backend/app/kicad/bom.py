"""Lista de materiales (BOM) a partir de esquemáticos de KiCad o de un CSV.

Esquemáticos (.kicad_sch): se recorre la jerarquía desde la hoja raíz. Una hoja usada
varias veces aparece varias veces (cada uso tiene su ruta y sus referencias propias,
guardadas en `(instances (project … (path "/raíz/hoja" (reference "R201")))))`.
Se omiten símbolos de alimentación (#PWR, power:…) y los marcados «excluir del BOM»;
los DNP se conservan marcados.

CSV: el BOM que exporta KiCad u otros (JLCPCB, hojas propias). Se reconocen columnas
por nombre: referencia, valor, footprint, cantidad, MPN, fabricante, KAPSUL_ID, DNP.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.kicad.sexpr import Node, SExprError, parse


class BomError(ValueError):
    pass


@dataclass
class BomItem:
    reference: str
    value: str = ""
    footprint: str = ""
    symbol: str = ""
    description: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    dnp: bool = False
    quantity: int = 1


@dataclass
class BomLine:
    references: list[str]
    quantity: int
    value: str
    footprint: str
    symbol: str
    mpn: str
    manufacturer: str
    kapsul_id: str
    description: str
    dnp: bool
    fields: dict[str, str]

    @property
    def signature(self) -> tuple[str, str, str, str]:
        """Identidad de la línea entre importaciones (para conservar vínculos manuales)."""
        return (self.kapsul_id.upper(), self.mpn.upper(), self.value.upper(), self.footprint)


# --- Campos ------------------------------------------------------------------------

_STANDARD = {"reference", "value", "footprint", "datasheet", "description", "ki_keywords"}
_MPN_KEYS = (
    "mpn",
    "manufacturer_part_number",
    "manufacturer part number",
    "mfr part number",
    "mfr. part #",
    "mfr_pn",
    "mfrpn",
    "part number",
    "partnumber",
    "pn",
)
_MANUFACTURER_KEYS = ("manufacturer", "mfr", "manufacturer_name", "manufacturer name", "fabricante")
_KAPSUL_KEYS = ("kapsul_id", "kapsul id", "kapsul")


def _pick(fields: dict[str, str], keys: tuple[str, ...]) -> str:
    lowered = {k.strip().lower(): v for k, v in fields.items()}
    for k in keys:
        v = lowered.get(k, "").strip()
        if v and v not in ("~", "-"):
            return v
    return ""


_REF = re.compile(r"^([A-Za-z_#]+)(\d*)(.*)$")


def ref_prefix(reference: str) -> str:
    m = _REF.match(reference)
    return m.group(1).upper() if m else ""


def _ref_key(reference: str) -> tuple:
    m = _REF.match(reference)
    if not m:
        return (reference, 0, "")
    return (m.group(1), int(m.group(2) or 0), m.group(3))


def group_items(items: list[BomItem]) -> list[BomLine]:
    """Agrupa componentes iguales en una línea por valor, footprint y número de parte."""
    groups: dict[tuple, BomLine] = {}
    for it in items:
        extra = {k: v for k, v in it.fields.items() if k.lower() not in _STANDARD and v}
        mpn = _pick(it.fields, _MPN_KEYS)
        manufacturer = _pick(it.fields, _MANUFACTURER_KEYS)
        kapsul_id = _pick(it.fields, _KAPSUL_KEYS).upper()
        key = (kapsul_id, mpn.upper(), it.value, it.footprint, it.symbol, it.dnp)
        line = groups.get(key)
        if line is None:
            line = groups[key] = BomLine(
                references=[],
                quantity=0,
                value=it.value,
                footprint=it.footprint,
                symbol=it.symbol,
                mpn=mpn,
                manufacturer=manufacturer,
                kapsul_id=kapsul_id,
                description=it.description,
                dnp=it.dnp,
                fields=extra,
            )
        if it.reference:
            line.references.append(it.reference)
        line.quantity += it.quantity
    lines = list(groups.values())
    for line in lines:
        line.references.sort(key=_ref_key)
    lines.sort(key=lambda ln: (ln.dnp, _ref_key(ln.references[0]) if ln.references else ("~",)))
    return lines


# --- Esquemáticos ------------------------------------------------------------------


def _symbol_instances(sym: Node) -> dict[str, str]:
    """Ruta de hoja → referencia, de todos los proyectos que aparezcan."""
    out: dict[str, str] = {}
    inst = sym.first("instances")
    if inst is None:
        return out
    for project in inst.children("project"):
        for path in project.children("path"):
            ref = path.get("reference")
            if ref:
                out[path.value(0)] = ref
    return out


def _is_power(sym: Node, reference: str) -> bool:
    lib_id = sym.get("lib_id")
    return reference.startswith("#") or lib_id.lower().startswith("power:")


def _sheet_children(tree: Node) -> list[tuple[str, str, str]]:
    """(uuid, archivo, nombre) de las hojas jerárquicas de un esquemático."""
    out = []
    for sheet in tree.children("sheet"):
        props = sheet.properties()
        filename = props.get("Sheetfile") or props.get("Sheet file", "")
        out.append((sheet.get("uuid"), filename, props.get("Sheetname", filename)))
    return out


def parse_schematics(files: dict[str, str]) -> tuple[list[BomItem], list[str]]:
    """Recorre la jerarquía. `files` es nombre de archivo → contenido."""
    if not files:
        raise BomError("No se recibió ningún esquemático")
    trees: dict[str, Node] = {}
    for name, text in files.items():
        try:
            tree = parse(text)
        except SExprError as e:
            raise BomError(f"«{name}» no es un esquemático válido: {e}") from e
        if tree.tag != "kicad_sch":
            raise BomError(f"«{name}» no es un esquemático de KiCad (.kicad_sch)")
        trees[PurePosixPath(name).name] = tree

    referenced = {PurePosixPath(f).name for t in trees.values() for _, f, _ in _sheet_children(t)}
    roots = [n for n in trees if n not in referenced]
    warnings: list[str] = []
    if not roots:
        raise BomError("No se encontró la hoja raíz (hay referencias circulares)")
    if len(roots) > 1:
        warnings.append(
            "Hay más de una hoja raíz; se usó «" + roots[0] + "». Sube solo los archivos de un "
            "proyecto."
        )
    root = roots[0]

    # (archivo, ruta) de cada uso de hoja.
    visits: list[tuple[str, str]] = []
    missing: set[str] = set()

    def walk(filename: str, path: str, depth: int) -> None:
        if depth > 32:
            raise BomError("La jerarquía es demasiado profunda (¿referencia circular?)")
        visits.append((filename, path))
        for sheet_uuid, child, sheet_name in _sheet_children(trees[filename]):
            child_name = PurePosixPath(child).name
            if child_name not in trees:
                missing.add(f"«{sheet_name}» ({child_name})")
                continue
            walk(child_name, f"{path}/{sheet_uuid}", depth + 1)

    walk(root, "/" + trees[root].get("uuid"), 0)
    for m in sorted(missing):
        warnings.append(f"Falta la hoja {m}: sus componentes no se contaron")

    items: list[BomItem] = []
    for filename, path in visits:
        seen: set[str] = set()
        for sym in trees[filename].children("symbol"):
            if sym.first("lib_id") is None:
                continue
            props = sym.properties()
            instances = _symbol_instances(sym)
            reference = instances.get(path) or props.get("Reference", "")
            if not reference or _is_power(sym, reference):
                continue
            if sym.first("in_bom") is not None and not sym.flag("in_bom"):
                continue
            # Varias unidades (U1A, U1B) son un solo componente.
            if reference in seen:
                continue
            seen.add(reference)
            items.append(
                BomItem(
                    reference=reference,
                    value=props.get("Value", ""),
                    footprint=props.get("Footprint", ""),
                    symbol=sym.get("lib_id"),
                    description=props.get("Description", ""),
                    fields=props,
                    dnp=sym.flag("dnp"),
                )
            )
    if any(ref.endswith("?") for ref in (i.reference for i in items)):
        warnings.append("Hay componentes sin anotar (R?, U?); anota el esquemático en KiCad")
    return items, warnings


# --- CSV -----------------------------------------------------------------------------

_COLUMNS = {
    "reference": (
        "reference",
        "references",
        "ref",
        "refs",
        "designator",
        "designators",
        "referencia",
        "referencias",
    ),
    "value": ("value", "val", "comment", "valor"),
    "footprint": ("footprint", "package", "footprint name", "encapsulado"),
    "quantity": ("qty", "quantity", "cantidad", "count", "cant"),
    "symbol": ("lib id", "libid", "symbol", "símbolo", "simbolo"),
    "description": ("description", "descripción", "descripcion"),
    "dnp": ("dnp", "do not populate", "do not place", "no montar"),
}

_RANGE = re.compile(r"^([A-Za-z_]+)(\d+)\s*-\s*(?:\1)?(\d+)$")


def _split_refs(cell: str) -> list[str]:
    refs: list[str] = []
    for token in re.split(r"[,;\s]+", cell.strip()):
        if not token:
            continue
        m = _RANGE.match(token)
        if m and int(m.group(3)) >= int(m.group(2)) and int(m.group(3)) - int(m.group(2)) < 1000:
            refs.extend(f"{m.group(1)}{n}" for n in range(int(m.group(2)), int(m.group(3)) + 1))
        else:
            refs.append(token)
    return refs


def _truthy(value: str) -> bool:
    return value.strip().lower() in ("1", "yes", "y", "true", "sí", "si", "x", "dnp")


def parse_csv(text: str) -> tuple[list[BomItem], list[str]]:
    text = text.lstrip("﻿")
    if not text.strip():
        raise BomError("El archivo CSV está vacío")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    if not rows:
        raise BomError("El archivo CSV está vacío")
    header = [h.strip() for h in rows[0]]
    lowered = [h.lower() for h in header]
    col: dict[str, int] = {}
    for key, names in _COLUMNS.items():
        for i, h in enumerate(lowered):
            if h in names:
                col[key] = i
                break
    if "reference" not in col and "quantity" not in col:
        raise BomError(
            "No se encontraron columnas de referencia ni de cantidad. Encabezados: "
            + ", ".join(header)
        )
    if "value" not in col and "footprint" not in col and not any(h in _MPN_KEYS for h in lowered):
        raise BomError("No se encontró ninguna columna de valor, footprint o número de parte")

    warnings: list[str] = []
    items: list[BomItem] = []
    for n, row in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in row):
            continue
        cells = {header[i]: row[i].strip() for i in range(min(len(header), len(row)))}

        def get(key: str, cells=cells) -> str:
            return cells.get(header[col[key]], "") if key in col else ""

        refs = _split_refs(get("reference")) if "reference" in col else []
        qty_text = get("quantity")
        qty = 0
        if qty_text:
            try:
                qty = int(float(qty_text.replace(",", ".")))
            except ValueError:
                warnings.append(f"Fila {n}: cantidad «{qty_text}» no válida; se ignoró")
                continue
        dnp = _truthy(get("dnp")) if "dnp" in col else False
        common = {
            "value": get("value"),
            "footprint": get("footprint"),
            "symbol": get("symbol"),
            "description": get("description"),
            "fields": cells,
            "dnp": dnp,
        }
        if refs:
            if qty and qty != len(refs):
                warnings.append(
                    f"Fila {n}: la cantidad ({qty}) no coincide con las referencias "
                    f"({len(refs)}); se usaron las referencias"
                )
            items.extend(BomItem(reference=r, **common) for r in refs)
        elif qty > 0:
            items.append(BomItem(reference="", quantity=qty, **common))
        else:
            warnings.append(f"Fila {n}: sin referencias ni cantidad; se ignoró")
    if not items:
        raise BomError("El CSV no tiene componentes")
    return items, warnings
