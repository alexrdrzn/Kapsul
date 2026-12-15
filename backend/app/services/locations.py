from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Location


def location_paths(db: Session) -> dict[int, str]:
    """Ruta legible de cada ubicación: "Taller › ORG-64 › A3". Pocas filas: se cargan todas."""
    rows = {loc.id: loc for loc in db.scalars(select(Location))}
    cache: dict[int, str] = {}

    def path(loc_id: int, depth: int = 0) -> str:
        if loc_id in cache:
            return cache[loc_id]
        loc = rows[loc_id]
        if loc.parent_id is None or depth > 50:
            result = loc.name
        else:
            result = f"{path(loc.parent_id, depth + 1)} › {loc.name}"
        cache[loc_id] = result
        return result

    return {loc_id: path(loc_id) for loc_id in rows}


def descendant_ids(db: Session, root_id: int) -> set[int]:
    """La ubicación y todas las que cuelgan de ella."""
    children: dict[int | None, list[int]] = {}
    for loc_id, parent_id in db.execute(select(Location.id, Location.parent_id)):
        children.setdefault(parent_id, []).append(loc_id)
    result, stack = set(), [root_id]
    while stack:
        current = stack.pop()
        if current in result:
            continue
        result.add(current)
        stack.extend(children.get(current, []))
    return result
