"""Proyectos: importar el BOM, vincular cada línea con el inventario y armar placas."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.kicad.bom import BomLine, ref_prefix
from app.models import Category, MatchMethod, Part, Project, ProjectLine, User
from app.services import stock as stock_service
from app.services.catalog import resolved_footprint, stock_totals
from app.services.units import parse_quantity

_CODE = re.compile(r"^P-?0*(\d+)$", re.I)


def _norm_mpn(mpn: str) -> str:
    return re.sub(r"[\s\-_./]", "", mpn).upper()


# --- Coincidencias ------------------------------------------------------------------


def _primary_spec(category: Category) -> dict | None:
    return next((p for p in category.param_template if p.get("type") == "quantity"), None)


def _parse_value(raw: str, unit: str) -> float | None:
    token = re.split(r"[/\s]+", raw.strip())[0] if raw.strip() else ""
    if not token:
        return None
    try:
        return parse_quantity(token, unit)
    except (ValueError, ArithmeticError):
        return None


class Matcher:
    """Busca la pieza de cada línea: KAPSUL_ID → MPN → valor + footprint (pasivos)."""

    def __init__(self, db: Session):
        self.db = db
        self._by_mpn: dict[str, list[Part]] | None = None
        self._by_prefix: dict[str, list[tuple[Part, float]]] = {}
        self._stock: dict[int, Decimal] = {}

    def _parts(self):
        return select(Part).options(selectinload(Part.category), selectinload(Part.package))

    def _stock_of(self, parts: list[Part]) -> dict[int, Decimal]:
        missing = [p.id for p in parts if p.id not in self._stock]
        for pid, (total, _) in stock_totals(self.db, missing).items():
            self._stock[pid] = total
        return {p.id: self._stock.get(p.id, Decimal(0)) for p in parts}

    def _best(self, parts: list[Part]) -> Part:
        stock = self._stock_of(parts)
        return max(parts, key=lambda p: (stock[p.id], -p.id))

    def by_kapsul_id(self, code: str) -> Part | None:
        m = _CODE.match(code.strip())
        return self.db.get(Part, int(m.group(1))) if m else None

    def by_mpn(self, mpn: str) -> Part | None:
        if self._by_mpn is None:
            self._by_mpn = {}
            for p in self.db.scalars(self._parts().where(Part.mpn != "")):
                self._by_mpn.setdefault(_norm_mpn(p.mpn), []).append(p)
        found = self._by_mpn.get(_norm_mpn(mpn), [])
        return self._best(found) if found else None

    def by_value(self, line: BomLine) -> Part | None:
        prefix = ref_prefix(line.references[0]) if line.references else ""
        if not prefix or not line.value:
            return None
        if prefix not in self._by_prefix:
            candidates: list[tuple[Part, float]] = []
            stmt = self._parts().join(Part.category).where(Category.ref_prefix == prefix)
            for p in self.db.scalars(stmt):
                spec = _primary_spec(p.category)
                entry = (p.params or {}).get(spec["key"]) if spec else None
                if entry and isinstance(entry.get("value"), int | float):
                    candidates.append((p, float(entry["value"])))
            self._by_prefix[prefix] = candidates
        candidates = self._by_prefix[prefix]
        if not candidates:
            return None
        unit = _primary_spec(candidates[0][0].category)["unit"]
        wanted = _parse_value(line.value, unit)
        if wanted is None:
            return None
        tol = abs(wanted) * 0.001 + 1e-15
        same_value = [p for p, v in candidates if abs(v - wanted) <= tol]
        if line.footprint:
            same_value = [p for p in same_value if resolved_footprint(p) == line.footprint]
        return self._best(same_value) if same_value else None

    def match(self, line: BomLine) -> tuple[Part | None, MatchMethod]:
        if line.kapsul_id:
            part = self.by_kapsul_id(line.kapsul_id)
            if part:
                return part, MatchMethod.KAPSUL_ID
        if line.mpn:
            part = self.by_mpn(line.mpn)
            if part:
                return part, MatchMethod.MPN
        part = self.by_value(line)
        if part:
            return part, MatchMethod.VALUE
        return None, MatchMethod.NONE


# --- Importación ---------------------------------------------------------------------


def _signature(line: ProjectLine | BomLine) -> tuple[str, str, str, str]:
    return (line.kapsul_id.upper(), line.mpn.upper(), line.value.upper(), line.footprint)


def replace_lines(db: Session, project: Project, lines: list[BomLine]) -> None:
    """Sustituye el BOM. Los vínculos hechos a mano se conservan si la línea sigue igual."""
    manual = {
        _signature(ln): ln.part_id
        for ln in project.lines
        if ln.match == MatchMethod.MANUAL and ln.part_id
    }
    project.lines.clear()
    db.flush()
    matcher = Matcher(db)
    for position, bl in enumerate(lines):
        part_id = manual.get(_signature(bl))
        if part_id is not None and db.get(Part, part_id) is not None:
            method = MatchMethod.MANUAL
        else:
            part, method = matcher.match(bl)
            part_id = part.id if part else None
        project.lines.append(
            ProjectLine(
                position=position,
                references=bl.references,
                quantity=bl.quantity,
                value=bl.value[:200],
                footprint=bl.footprint[:300],
                symbol=bl.symbol[:300],
                mpn=bl.mpn[:100],
                manufacturer=bl.manufacturer[:200],
                kapsul_id=bl.kapsul_id[:30],
                description=bl.description,
                dnp=bl.dnp,
                fields=bl.fields,
                part_id=part_id,
                match=method,
            )
        )


def rematch(db: Session, project: Project) -> int:
    """Vuelve a buscar las líneas no vinculadas a mano (p. ej. tras dar de alta piezas)."""
    matcher = Matcher(db)
    changed = 0
    for ln in project.lines:
        if ln.match == MatchMethod.MANUAL:
            continue
        bl = BomLine(
            references=list(ln.references),
            quantity=ln.quantity,
            value=ln.value,
            footprint=ln.footprint,
            symbol=ln.symbol,
            mpn=ln.mpn,
            manufacturer=ln.manufacturer,
            kapsul_id=ln.kapsul_id,
            description=ln.description,
            dnp=ln.dnp,
            fields=dict(ln.fields),
        )
        part, method = matcher.match(bl)
        new_id = part.id if part else None
        if new_id != ln.part_id or method != ln.match:
            ln.part_id, ln.match = new_id, method
            changed += 1
    return changed


# --- Análisis ------------------------------------------------------------------------


@dataclass
class LineStatus:
    needed: Decimal
    available: Decimal
    missing: Decimal
    # ok, short, unmatched, dnp
    status: str


def analyze(db: Session, project: Project, builds: int) -> dict[int, LineStatus]:
    """Disponibilidad de cada línea para armar `builds` placas.

    Si dos líneas usan la misma pieza, comparten el stock: se reparte en orden.
    """
    part_ids = [ln.part_id for ln in project.lines if ln.part_id]
    totals = {pid: total for pid, (total, _) in stock_totals(db, part_ids).items()}
    remaining = dict(totals)
    out: dict[int, LineStatus] = {}
    for ln in project.lines:
        needed = Decimal(ln.quantity * builds)
        if ln.dnp:
            out[ln.id] = LineStatus(Decimal(0), Decimal(0), Decimal(0), "dnp")
            continue
        if ln.part_id is None:
            out[ln.id] = LineStatus(needed, Decimal(0), needed, "unmatched")
            continue
        available = remaining.get(ln.part_id, Decimal(0))
        take = min(available, needed)
        remaining[ln.part_id] = available - take
        missing = needed - take
        out[ln.id] = LineStatus(needed, available, missing, "short" if missing > 0 else "ok")
    return out


def max_builds(db: Session, project: Project) -> int:
    """Cuántas placas completas se pueden armar con lo vinculado (ignora no encontradas)."""
    per_part: dict[int, int] = {}
    for ln in project.lines:
        if ln.part_id and not ln.dnp:
            per_part[ln.part_id] = per_part.get(ln.part_id, 0) + ln.quantity
    if not per_part:
        return 0
    totals = {pid: total for pid, (total, _) in stock_totals(db, list(per_part)).items()}
    return min(int(totals.get(pid, Decimal(0)) // need) for pid, need in per_part.items())


# --- Armar placas ----------------------------------------------------------------------


class BuildError(stock_service.StockError):
    pass


def build(
    db: Session, user: User, project: Project, builds: int, note: str = ""
) -> tuple[uuid.UUID, list, int]:
    """Consume todo lo vinculado para `builds` placas en una sola operación deshacible.

    Las líneas sin pieza vinculada se omiten (se devuelven contadas); si falta stock de
    alguna, no se consume nada.
    """
    status = analyze(db, project, builds)
    short = [ln for ln in project.lines if status[ln.id].status == "short"]
    if short:
        detail = ", ".join(
            f"{','.join(ln.references[:3]) or ln.value} (faltan {status[ln.id].missing:f})"
            for ln in short[:5]
        )
        raise BuildError(f"No alcanza el stock: {detail}")
    per_part: dict[int, int] = {}
    for ln in project.lines:
        if ln.part_id and not ln.dnp:
            per_part[ln.part_id] = per_part.get(ln.part_id, 0) + ln.quantity * builds
    if not per_part:
        raise BuildError("Ninguna línea está vinculada con el inventario")
    batch = uuid.uuid4()
    text = note.strip() or f"{project.name} × {builds}"
    movements = []
    for part_id, qty in per_part.items():
        movements += stock_service.consume(
            db,
            user,
            quantity=Decimal(qty),
            part_id=part_id,
            note=text,
            batch=batch,
            project_id=project.id,
        )
    skipped = sum(1 for ln in project.lines if not ln.dnp and ln.part_id is None)
    return batch, movements, skipped
