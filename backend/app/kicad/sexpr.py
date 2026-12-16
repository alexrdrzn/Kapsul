"""Lector mínimo del formato S-expression de KiCad (.kicad_sym, .kicad_mod, .kicad_sch).

Cada lista se convierte en `Node`: `tag` es el primer átomo y `args` el resto.
Las cadenas entre comillas y los átomos sueltos llegan como `str`; no se convierten
números automáticamente (usa `num()`), porque en KiCad "1" puede ser un número de pin.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)
_ESCAPES = re.compile(r"\\(.)", re.S)
_ESCAPE_MAP = {"n": "\n", "t": "\t", "r": "\r"}


class SExprError(ValueError):
    pass


class Node:
    __slots__ = ("args", "tag")

    def __init__(self, tag: str, args: list[Node | str]):
        self.tag = tag
        self.args = args

    def __repr__(self) -> str:  # pragma: no cover - ayuda al depurar
        return f"Node({self.tag!r}, {len(self.args)} args)"

    # --- navegación ---------------------------------------------------------
    def children(self, tag: str | None = None) -> Iterator[Node]:
        for a in self.args:
            if isinstance(a, Node) and (tag is None or a.tag == tag):
                yield a

    def first(self, tag: str) -> Node | None:
        return next(self.children(tag), None)

    def atoms(self) -> list[str]:
        return [a for a in self.args if isinstance(a, str)]

    def value(self, index: int = 0, default: str = "") -> str:
        atoms = self.atoms()
        return atoms[index] if index < len(atoms) else default

    def get(self, tag: str, default: str = "") -> str:
        """Primer átomo del hijo `tag`: `(layer "F.Cu")` → "F.Cu"."""
        node = self.first(tag)
        return node.value(0, default) if node else default

    def flag(self, tag: str) -> bool:
        """`(hide yes)`, `(hide)` o el átomo suelto `hide` cuentan como verdadero."""
        if tag in self.atoms():
            return True
        node = self.first(tag)
        if node is None:
            return False
        return node.value(0, "yes") not in ("no", "false")

    def xy(self, tag: str = "at") -> tuple[float, float, float]:
        """Coordenadas `(at x y [ángulo])`; faltantes valen 0."""
        node = self.first(tag)
        if node is None:
            return (0.0, 0.0, 0.0)
        vals = [num(v) for v in node.atoms()[:3]]
        vals += [0.0] * (3 - len(vals))
        return (vals[0], vals[1], vals[2])

    def properties(self) -> dict[str, str]:
        return {p.value(0): p.value(1) for p in self.children("property")}


def num(text: str, default: float = 0.0) -> float:
    try:
        return float(text)
    except (TypeError, ValueError):
        return default


def _unescape(text: str) -> str:
    if "\\" not in text:
        return text
    return _ESCAPES.sub(lambda m: _ESCAPE_MAP.get(m.group(1), m.group(1)), text)


def parse(text: str) -> Node:
    """Convierte el texto en un árbol. Devuelve el primer nodo de nivel superior."""
    stack: list[Node] = []
    root: Node | None = None
    pos, end = 0, len(text)
    while pos < end:
        m = _TOKEN.match(text, pos)
        if m is None:
            if text[pos:].strip() == "":
                break
            raise SExprError(f"Carácter inesperado en la posición {pos}")
        pos = m.end()
        if m.group(1):  # "("
            tag_match = _TOKEN.match(text, pos)
            if tag_match is None or tag_match.group(4) is None:
                raise SExprError(f"Lista sin etiqueta en la posición {pos}")
            pos = tag_match.end()
            node = Node(tag_match.group(4), [])
            if stack:
                stack[-1].args.append(node)
            stack.append(node)
        elif m.group(2):  # ")"
            if not stack:
                raise SExprError(f"Paréntesis de cierre sobrante en la posición {pos}")
            node = stack.pop()
            if not stack:
                root = node
                if text[pos:].strip():
                    raise SExprError(f"Texto sobrante después de la posición {pos}")
                break
        elif m.group(3) is not None:
            if not stack:
                raise SExprError("Texto fuera de una lista")
            stack[-1].args.append(_unescape(m.group(3)))
        elif m.group(4) is not None:
            if not stack:
                raise SExprError("Texto fuera de una lista")
            stack[-1].args.append(m.group(4))
        else:  # solo espacios al final
            break
    if stack or root is None:
        raise SExprError("Archivo incompleto: faltan paréntesis de cierre")
    return root
