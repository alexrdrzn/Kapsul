"""Dibujo de símbolos y footprints de KiCad en SVG (sin kicad-cli).

Paleta pensada para el tema oscuro de Kapsul y para deuteranopia: las capas no se
distinguen solo por color, también por grosor y tipo de trazo (serigrafía continua,
fabricación fina, patio punteado) y los pads llevan su número escrito encima.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from html import escape

from app.kicad.sexpr import Node, num

# --- Colores ----------------------------------------------------------------
SYM_LINE = "#E6EDF3"
SYM_FILL = "#23303A"
SYM_PIN = "#B8C4CE"
SYM_TEXT = "#B8C4CE"
SYM_NAME = "#E6EDF3"

FP_COPPER = "#D4873A"  # pads y cobre
FP_COPPER_BACK = "#7A5634"  # cobre de la capa trasera (THT/SMD abajo)
FP_HOLE = "#0F1417"
FP_SILK = "#F2F2F2"
FP_FAB = "#8C8C8C"
FP_CRTYD = "#56B4E9"
FP_PAD_TEXT = "#111111"
# Cotas: amarillo de Okabe-Ito, con flechas y texto (no dependen del color).
FP_DIM = "#F0E442"

FONT = "Inter, 'DejaVu Sans', Arial, sans-serif"


class Bounds:
    def __init__(self) -> None:
        self.x0 = self.y0 = math.inf
        self.x1 = self.y1 = -math.inf

    def add(self, x: float, y: float, pad: float = 0.0) -> None:
        self.x0 = min(self.x0, x - pad)
        self.y0 = min(self.y0, y - pad)
        self.x1 = max(self.x1, x + pad)
        self.y1 = max(self.y1, y + pad)

    @property
    def empty(self) -> bool:
        return self.x0 == math.inf

    def view_box(self, margin: float) -> tuple[float, float, float, float]:
        if self.empty:
            return (-5, -5, 10, 10)
        w, h = self.x1 - self.x0, self.y1 - self.y0
        m = max(margin, 0.06 * max(w, h))
        return (self.x0 - m, self.y0 - m, w + 2 * m, h + 2 * m)


def _f(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".") or "0"


def _arc_path(p1: tuple[float, float], pm: tuple[float, float], p2: tuple[float, float]) -> str:
    """Arco por tres puntos (inicio, medio, fin) como comando SVG."""
    (x1, y1), (xm, ym), (x2, y2) = p1, pm, p2
    d = 2 * (x1 * (ym - y2) + xm * (y2 - y1) + x2 * (y1 - ym))
    if abs(d) < 1e-9:
        return f"M{_f(x1)} {_f(y1)}L{_f(x2)} {_f(y2)}"
    s1, sm, s2 = x1**2 + y1**2, xm**2 + ym**2, x2**2 + y2**2
    ux = (s1 * (ym - y2) + sm * (y2 - y1) + s2 * (y1 - ym)) / d
    uy = (s1 * (x2 - xm) + sm * (x1 - x2) + s2 * (xm - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    # Sentido: signo del producto cruz (inicio→medio, medio→fin).
    cross = (xm - x1) * (y2 - ym) - (ym - y1) * (x2 - xm)
    sweep = 1 if cross > 0 else 0
    a1 = math.atan2(y1 - uy, x1 - ux)
    a2 = math.atan2(y2 - uy, x2 - ux)
    span = (a2 - a1) % (2 * math.pi) if sweep else (a1 - a2) % (2 * math.pi)
    large = 1 if span > math.pi else 0
    return f"M{_f(x1)} {_f(y1)}A{_f(r)} {_f(r)} 0 {large} {sweep} {_f(x2)} {_f(y2)}"


def _rect(x: float, y: float, w: float, h: float, attrs: str, rx: float = 0) -> str:
    r = f' rx="{_f(rx)}"' if rx else ""
    return f'<rect x="{_f(x)}" y="{_f(y)}" width="{_f(w)}" height="{_f(h)}"{r} {attrs}/>'


def _centered_rect(w: float, h: float, attrs: str, rx: float = 0) -> str:
    return _rect(-w / 2, -h / 2, w, h, attrs, rx)


def _polygon(pts: list[tuple[float, float]], attrs: str, tag: str = "polygon") -> str:
    return f'<{tag} points="{" ".join(f"{_f(x)},{_f(y)}" for x, y in pts)}" {attrs}/>'


def _bezier(pts: list[tuple[float, float]], attrs: str) -> str:
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = pts
    d = f"M{_f(ax)} {_f(ay)}C{_f(bx)} {_f(by)} {_f(cx)} {_f(cy)} {_f(dx)} {_f(dy)}"
    return f'<path d="{d}" {attrs}/>'


def _pts(node: Node | None, flip_y: bool) -> list[tuple[float, float]]:
    if node is None:
        return []
    s = -1 if flip_y else 1
    return [(num(p.value(0)), s * num(p.value(1))) for p in node.children("xy")]


def _font_size(node: Node, default: float = 1.27) -> float:
    eff = node.first("effects")
    font = eff.first("font") if eff else None
    size = font.first("size") if font else None
    return num(size.value(0), default) if size else default


def _hidden(node: Node) -> bool:
    if node.flag("hide"):
        return True
    eff = node.first("effects")
    return bool(eff and eff.flag("hide"))


@dataclass
class _Svg:
    parts: list[str] = field(default_factory=list)
    bounds: Bounds = field(default_factory=Bounds)

    def add(self, s: str) -> None:
        self.parts.append(s)

    def text(
        self,
        x: float,
        y: float,
        text: str,
        size: float,
        color: str,
        anchor: str = "middle",
        baseline: str = "central",
        rotate: float = 0.0,
        weight: str = "normal",
    ) -> None:
        if not text:
            return
        rot = f' transform="rotate({_f(rotate)} {_f(x)} {_f(y)})"' if rotate else ""
        self.add(
            f'<text x="{_f(x)}" y="{_f(y)}" font-size="{_f(size)}" fill="{color}" '
            f'text-anchor="{anchor}" dominant-baseline="{baseline}" font-weight="{weight}"{rot}>'
            f"{escape(text)}</text>"
        )
        # Estimación del tamaño del texto para el encuadre.
        w = 0.6 * size * len(text)
        if rotate % 180:
            self.bounds.add(x, y, max(w, size))
        else:
            dx = {"start": (0, w), "end": (-w, 0)}.get(anchor, (-w / 2, w / 2))
            self.bounds.add(x + dx[0], y, size / 2)
            self.bounds.add(x + dx[1], y, size / 2)

    def finish(self, title: str, margin: float, stroke_scale: float = 1.0) -> str:
        vx, vy, vw, vh = self.bounds.view_box(margin)
        box = f"{_f(vx)} {_f(vy)} {_f(vw)} {_f(vh)}"
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" '
            f'font-family="{FONT}" stroke-linecap="round" stroke-linejoin="round">'
            f"<title>{escape(title)}</title>" + "".join(self.parts) + "</svg>"
        )


# =============================================================================
# Símbolos
# =============================================================================


def symbol_units(symbol: Node) -> int:
    """Número de unidades (A, B, C…) de un símbolo."""
    units = {0}
    for sub in symbol.children("symbol"):
        parts = sub.value(0).rsplit("_", 2)
        if len(parts) == 3 and parts[1].isdigit():
            units.add(int(parts[1]))
    return max(1, max(units))


def render_symbol(symbol: Node, parent: Node | None = None, unit: int = 1, title: str = "") -> str:
    """SVG de un símbolo. `parent` es el símbolo base cuando éste usa `extends`."""
    base = parent or symbol
    svg = _Svg()
    pin_numbers_node = base.first("pin_numbers")
    pin_numbers_hidden = pin_numbers_node is not None and pin_numbers_node.flag("hide")
    pin_names_node = base.first("pin_names")
    pin_names_hidden = pin_names_node is not None and pin_names_node.flag("hide")
    name_offset = num(pin_names_node.get("offset", "0.508")) if pin_names_node else 0.508

    for sub in base.children("symbol"):
        parts = sub.value(0).rsplit("_", 2)
        if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
            u, style = int(parts[1]), int(parts[2])
            if u not in (0, unit) or style not in (0, 1):
                continue
        for item in sub.args:
            if isinstance(item, Node):
                _symbol_item(svg, item, pin_numbers_hidden, pin_names_hidden, name_offset)
    return svg.finish(title or symbol.value(0), margin=1.27)


def _stroke_width(node: Node, default: float) -> float:
    stroke = node.first("stroke")
    w = num(stroke.get("width"), 0) if stroke else 0
    return w if w > 0 else default


def _fill(node: Node) -> str:
    fill = node.first("fill")
    kind = fill.get("type", "none") if fill else "none"
    return {"outline": SYM_LINE, "background": SYM_FILL}.get(kind, "none")


def _symbol_item(
    svg: _Svg, item: Node, num_hidden: bool, names_hidden: bool, name_offset: float
) -> None:
    sw = _stroke_width(item, 0.254)
    style = f'stroke="{SYM_LINE}" stroke-width="{_f(sw)}" fill="{_fill(item)}"'
    if item.tag == "rectangle":
        x1, y1, _ = item.xy("start")
        x2, y2, _ = item.xy("end")
        y1, y2 = -y1, -y2
        x, y = min(x1, x2), min(y1, y2)
        svg.add(_rect(x, y, abs(x2 - x1), abs(y2 - y1), style))
        svg.bounds.add(x1, y1, sw)
        svg.bounds.add(x2, y2, sw)
    elif item.tag == "polyline":
        pts = _pts(item.first("pts"), flip_y=True)
        if pts:
            svg.add(_polygon(pts, style, tag="polyline"))
            for x, y in pts:
                svg.bounds.add(x, y, sw)
    elif item.tag == "circle":
        cx, cy, _ = item.xy("center")
        r = num(item.get("radius"))
        svg.add(f'<circle cx="{_f(cx)}" cy="{_f(-cy)}" r="{_f(r)}" {style}/>')
        svg.bounds.add(cx, -cy, r + sw)
    elif item.tag == "arc":
        p1, pm, p2 = (item.xy(t) for t in ("start", "mid", "end"))
        a, m, b = (p1[0], -p1[1]), (pm[0], -pm[1]), (p2[0], -p2[1])
        svg.add(f'<path d="{_arc_path(a, m, b)}" {style}/>')
        for x, y in (a, m, b):
            svg.bounds.add(x, y, sw)
    elif item.tag == "bezier":
        pts = _pts(item.first("pts"), flip_y=True)
        if len(pts) == 4:
            svg.add(_bezier(pts, style))
            for x, y in pts:
                svg.bounds.add(x, y, sw)
    elif item.tag == "text" and not _hidden(item):
        x, y, angle = item.xy()
        if abs(angle) > 360:  # formato antiguo: décimas de grado
            angle /= 10
        svg.text(x, -y, item.value(0), _font_size(item), SYM_TEXT, rotate=-angle)
    elif item.tag == "pin":
        _pin(svg, item, num_hidden, names_hidden, name_offset)


def _pin(svg: _Svg, pin: Node, num_hidden: bool, names_hidden: bool, name_offset: float) -> None:
    if pin.flag("hide"):
        return
    x, y, angle = pin.xy()
    length = num(pin.get("length"), 2.54)
    rad = math.radians(angle)
    dx, dy = round(math.cos(rad), 6), round(math.sin(rad), 6)
    # Coordenadas SVG (y hacia abajo).
    x0, y0 = x, -y
    x1, y1 = x + dx * length, -(y + dy * length)
    shape = pin.value(1)  # line, inverted, clock…
    end_x, end_y = x1, y1
    if shape in ("inverted", "inverted_clock") and length > 0:
        r = 0.4
        end_x, end_y = x1 - dx * 2 * r, y1 + dy * 2 * r
        svg.add(
            f'<circle cx="{_f(x1 - dx * r)}" cy="{_f(y1 + dy * r)}" r="{_f(r)}" '
            f'stroke="{SYM_PIN}" stroke-width="0.15" fill="none"/>'
        )
    if length > 0:
        svg.add(
            f'<line x1="{_f(x0)}" y1="{_f(y0)}" x2="{_f(end_x)}" y2="{_f(end_y)}" '
            f'stroke="{SYM_PIN}" stroke-width="0.15"/>'
        )
    # Punto de conexión: círculo pequeño hueco (no depende del color).
    dot = f'stroke="{SYM_PIN}" stroke-width="0.1" fill="none"'
    svg.add(f'<circle cx="{_f(x0)}" cy="{_f(y0)}" r="0.25" {dot}/>')
    svg.bounds.add(x0, y0, 0.3)
    svg.bounds.add(x1, y1, 0.3)

    name_node = pin.first("name")
    number_node = pin.first("number")
    name = name_node.value(0) if name_node else ""
    number = number_node.value(0) if number_node else ""
    vertical = abs(dy) > 0.5
    rot = -90 if vertical else 0
    # Dirección hacia el cuerpo en coordenadas SVG.
    sx, sy = dx, -dy

    if name and name != "~" and not names_hidden:
        size = _font_size(name_node)
        if name_offset > 0:
            nx, ny = x1 + sx * name_offset, y1 + sy * name_offset
            # El nombre se alinea hacia dentro del cuerpo.
            inward = sy > 0 if vertical else sx < 0
            anchor = "end" if inward else "start"
            svg.text(nx, ny, name, size, SYM_NAME, anchor=anchor, rotate=rot)
        else:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            if vertical:
                svg.text(mx - 0.4, my, name, size, SYM_NAME, baseline="auto", rotate=rot)
            else:
                svg.text(mx, my - 0.4, name, size, SYM_NAME, baseline="auto")
    if number and not num_hidden:
        size = _font_size(number_node)
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        if name_offset > 0 or names_hidden or not name or name == "~":
            if vertical:
                svg.text(mx - 0.4, my, number, size, SYM_TEXT, baseline="auto", rotate=rot)
            else:
                svg.text(mx, my - 0.4, number, size, SYM_TEXT, baseline="auto")
        elif vertical:
            svg.text(mx + 0.4, my, number, size, SYM_TEXT, baseline="hanging", rotate=rot)
        else:
            svg.text(mx, my + 0.4, number, size, SYM_TEXT, baseline="hanging")


# =============================================================================
# Footprints
# =============================================================================

_FP_LAYERS = {
    # capa: (color, ancho mínimo, guiones, orden)
    "F.CrtYd": (FP_CRTYD, 0.05, "0.25 0.2", 0),
    "B.CrtYd": (FP_CRTYD, 0.05, "0.25 0.2", 0),
    "F.Fab": (FP_FAB, 0.08, "", 1),
    "B.Fab": (FP_FAB, 0.08, "0.5 0.3", 1),
    "F.SilkS": (FP_SILK, 0.12, "", 3),
    "B.SilkS": (FP_SILK, 0.12, "0.6 0.3", 3),
    "F.Cu": (FP_COPPER, 0.1, "", 2),
    "B.Cu": (FP_COPPER_BACK, 0.1, "", 2),
}


def _layer_bounds(fp: Node, layer: str) -> Bounds:
    """Caja que encierra los trazos de una capa (p. ej. el cuerpo en F.Fab)."""
    b = Bounds()
    for item in fp.args:
        if not isinstance(item, Node) or item.get("layer") != layer:
            continue
        if item.tag == "fp_circle":
            cx, cy, _ = item.xy("center")
            ex, ey, _ = item.xy("end")
            b.add(cx, cy, math.hypot(ex - cx, ey - cy))
            continue
        if item.tag not in ("fp_line", "fp_rect", "fp_arc", "fp_poly", "fp_curve"):
            continue
        for tag in ("start", "end", "mid"):
            if item.first(tag):
                x, y, _ = item.xy(tag)
                b.add(x, y)
        for x, y in _pts(item.first("pts"), flip_y=False):
            b.add(x, y)
    return b


def _body_bounds(fp: Node) -> Bounds:
    """Cuerpo del componente: la figura cerrada más grande de F.Fab.

    En F.Fab también se dibujan las patitas (p. ej. resistencias axiales), así que
    se prefiere el rectángulo/polígono/círculo mayor; si no hay, toda la capa.
    """
    best: Bounds | None = None
    for item in fp.args:
        if not isinstance(item, Node) or item.get("layer") != "F.Fab":
            continue
        b = Bounds()
        if item.tag == "fp_rect":
            for tag in ("start", "end"):
                x, y, _ = item.xy(tag)
                b.add(x, y)
        elif item.tag == "fp_poly":
            for x, y in _pts(item.first("pts"), flip_y=False):
                b.add(x, y)
        elif item.tag == "fp_circle":
            cx, cy, _ = item.xy("center")
            ex, ey, _ = item.xy("end")
            b.add(cx, cy, math.hypot(ex - cx, ey - cy))
        else:
            continue
        area = (b.x1 - b.x0) * (b.y1 - b.y0)
        if not b.empty and (best is None or area > (best.x1 - best.x0) * (best.y1 - best.y0)):
            best = b
    return best if best is not None else _layer_bounds(fp, "F.Fab")


def _pad_centers(fp: Node) -> list[tuple[str, float, float]]:
    out = []
    for pad in fp.children("pad"):
        if pad.value(1) == "np_thru_hole":
            continue
        x, y, _ = pad.xy()
        out.append((pad.value(0), x, y))
    return out


def _pitch(fp: Node) -> tuple[float, float, float, float] | None:
    """Pad 1 y el pad más cercano con otro número: (x1, y1, x2, y2)."""
    pads = _pad_centers(fp)
    first = next((p for p in pads if p[0] == "1"), None)
    if first is None:
        return None
    others = [p for p in pads if p[0] and p[0] != "1" and (p[1], p[2]) != (first[1], first[2])]
    if not others:
        return None
    near = min(others, key=lambda p: math.hypot(p[1] - first[1], p[2] - first[2]))
    return (first[1], first[2], near[1], near[2])


def _row_span(fp: Node) -> tuple[float, float, bool] | None:
    """Distancia entre filas de pads (p. ej. 7.62 mm en un DIP), perpendicular al paso.

    Devuelve (desde, hasta, horizontal) entre centros de pads, o None si no aplica.
    """
    pads = _pad_centers(fp)
    pitch = _pitch(fp)
    if len(pads) <= 2 or not pitch:
        return None
    x1, y1, x2, y2 = pitch
    vertical_pitch = abs(y2 - y1) > abs(x2 - x1)
    values = [p[1] if vertical_pitch else p[2] for p in pads]
    lo, hi = min(values), max(values)
    if hi - lo <= 0:
        return None
    return (lo, hi, vertical_pitch)


def footprint_dimensions(fp: Node) -> dict:
    """Medidas en mm: cuerpo (capa F.Fab), patio (F.CrtYd) y paso entre pads."""
    body = _body_bounds(fp)
    crt = _layer_bounds(fp, "F.CrtYd")
    pitch = _pitch(fp)
    p = None
    if pitch:
        dx, dy = abs(pitch[2] - pitch[0]), abs(pitch[3] - pitch[1])
        p = round(dx if dx >= dy else dy, 3)
    size = lambda b: None if b.empty else (round(b.x1 - b.x0, 2), round(b.y1 - b.y0, 2))  # noqa: E731
    rows = _row_span(fp)
    return {
        "body": size(body),
        "courtyard": size(crt),
        "pitch": p,
        "rows": round(rows[1] - rows[0], 3) if rows else None,
    }


def footprint_info(fp: Node) -> dict:
    """Datos útiles del footprint: montaje, pads, tamaño del patio y modelo 3D."""
    attr = fp.first("attr")
    attrs = attr.atoms() if attr else []
    mounting = "smd" if "smd" in attrs else "tht" if "through_hole" in attrs else ""
    pads = list(fp.children("pad"))
    numbers = {p.value(0) for p in pads if p.value(0)}
    crt = _layer_bounds(fp, "F.CrtYd")
    model = fp.first("model")
    return {
        "mounting": mounting,
        "pad_count": len(numbers),
        "size": None if crt.empty else (round(crt.x1 - crt.x0, 2), round(crt.y1 - crt.y0, 2)),
        "model": model.value(0) if model else "",
    }


def _arrow(x: float, y: float, dx: float, dy: float, a: float) -> str:
    """Punta de flecha en (x, y) apuntando en la dirección (dx, dy)."""
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n, dy / n
    bx, by = x - ux * a, y - uy * a
    px, py = -uy * a * 0.35, ux * a * 0.35
    return _polygon([(x, y), (bx + px, by + py), (bx - px, by - py)], f'fill="{FP_DIM}"')


def _dim_label(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".") + " mm"


def _dimensions(svg: _Svg, fp: Node) -> None:
    """Cotas al estilo de un plano: ancho abajo, alto a la derecha y paso arriba."""
    body = _body_bounds(fp)
    if body.empty:
        body = _layer_bounds(fp, "F.CrtYd")
    if body.empty or svg.bounds.empty:
        return
    span = max(svg.bounds.x1 - svg.bounds.x0, svg.bounds.y1 - svg.bounds.y0)
    fs = min(max(span * 0.05, 0.35), 1.6)
    gap = fs * 1.6
    sw = _f(fs * 0.08)
    line = f'stroke="{FP_DIM}" stroke-width="{sw}"'
    ext = f'stroke="{FP_DIM}" stroke-width="{sw}" stroke-dasharray="{_f(fs * 0.3)} {_f(fs * 0.2)}"'
    a = fs * 0.55
    top, bottom, left, right = svg.bounds.y0, svg.bounds.y1, svg.bounds.x0, svg.bounds.x1

    def hdim(x1: float, x2: float, y: float, ref_y: float, label: str, above: bool) -> None:
        svg.add(f'<line x1="{_f(x1)}" y1="{_f(ref_y)}" x2="{_f(x1)}" y2="{_f(y)}" {ext}/>')
        svg.add(f'<line x1="{_f(x2)}" y1="{_f(ref_y)}" x2="{_f(x2)}" y2="{_f(y)}" {ext}/>')
        svg.add(f'<line x1="{_f(x1)}" y1="{_f(y)}" x2="{_f(x2)}" y2="{_f(y)}" {line}/>')
        svg.add(_arrow(x1, y, x1 - x2, 0, a) + _arrow(x2, y, x2 - x1, 0, a))
        ty = y - fs * 0.8 if above else y + fs * 0.8
        svg.text((x1 + x2) / 2, ty, label, fs, FP_DIM, weight="bold")
        svg.bounds.add(x1, y)
        svg.bounds.add(x2, y)

    def vdim(y1: float, y2: float, x: float, ref_x: float, label: str, side: int) -> None:
        svg.add(f'<line x1="{_f(ref_x)}" y1="{_f(y1)}" x2="{_f(x)}" y2="{_f(y1)}" {ext}/>')
        svg.add(f'<line x1="{_f(ref_x)}" y1="{_f(y2)}" x2="{_f(x)}" y2="{_f(y2)}" {ext}/>')
        svg.add(f'<line x1="{_f(x)}" y1="{_f(y1)}" x2="{_f(x)}" y2="{_f(y2)}" {line}/>')
        svg.add(_arrow(x, y1, 0, y1 - y2, a) + _arrow(x, y2, 0, y2 - y1, a))
        svg.text(x + side * fs * 0.8, (y1 + y2) / 2, label, fs, FP_DIM, rotate=-90, weight="bold")
        svg.bounds.add(x, y1)
        svg.bounds.add(x, y2)

    w, h = body.x1 - body.x0, body.y1 - body.y0
    if w > 0:
        hdim(body.x0, body.x1, bottom + gap, body.y1, _dim_label(w), above=False)
    if h > 0:
        vdim(body.y0, body.y1, right + gap, body.x1, _dim_label(h), side=1)
    pitch = _pitch(fp)
    rows = _row_span(fp)
    if rows:
        lo, hi, horizontal = rows
        if horizontal:
            hdim(lo, hi, top - gap, top, "filas " + _dim_label(hi - lo), above=True)
        else:
            vdim(lo, hi, left - gap, left, "filas " + _dim_label(hi - lo), side=-1)
        top, left = svg.bounds.y0, svg.bounds.x0
    if pitch:
        x1, y1, x2, y2 = pitch
        if abs(x2 - x1) >= abs(y2 - y1) and abs(x2 - x1) > 0:
            hdim(
                min(x1, x2),
                max(x1, x2),
                top - gap,
                min(y1, y2),
                "paso " + _dim_label(abs(x2 - x1)),
                above=True,
            )
        elif abs(y2 - y1) > 0:
            lo, hi = min(y1, y2), max(y1, y2)
            vdim(lo, hi, left - gap, min(x1, x2), "paso " + _dim_label(hi - lo), side=-1)


def render_footprint(fp: Node, title: str = "", dims: bool = False) -> str:
    svg = _Svg()
    layered: list[tuple[int, str]] = []

    def draw(layer: str, element: str) -> None:
        layered.append((_FP_LAYERS[layer][3], element))

    for item in fp.args:
        if not isinstance(item, Node):
            continue
        if item.tag in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly", "fp_curve"):
            layer = item.get("layer")
            if layer in _FP_LAYERS:
                el = _fp_shape(svg, item, layer)
                if el:
                    draw(layer, el)
        elif item.tag == "pad":
            for order, el in _pad(svg, item):
                layered.append((order, el))

    layered.sort(key=lambda t: t[0])
    for _, el in layered:
        svg.add(el)
    if dims:
        _dimensions(svg, fp)
    return svg.finish(title or fp.value(0), margin=0.5)


def _fp_shape(svg: _Svg, item: Node, layer: str) -> str:
    color, min_w, dash, _ = _FP_LAYERS[layer]
    w = max(_stroke_width(item, min_w), min_w)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    fill_node = item.first("fill")
    filled = fill_node is not None and fill_node.value(0, "no") in ("yes", "solid")
    fill = color if filled else "none"
    style = f'stroke="{color}" stroke-width="{_f(w)}" fill="{fill}"{dash_attr}'
    if item.tag == "fp_line":
        x1, y1, _ = item.xy("start")
        x2, y2, _ = item.xy("end")
        svg.bounds.add(x1, y1, w)
        svg.bounds.add(x2, y2, w)
        return f'<line x1="{_f(x1)}" y1="{_f(y1)}" x2="{_f(x2)}" y2="{_f(y2)}" {style}/>'
    if item.tag == "fp_rect":
        x1, y1, _ = item.xy("start")
        x2, y2, _ = item.xy("end")
        svg.bounds.add(x1, y1, w)
        svg.bounds.add(x2, y2, w)
        return _rect(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1), style)
    if item.tag == "fp_circle":
        cx, cy, _ = item.xy("center")
        ex, ey, _ = item.xy("end")
        r = math.hypot(ex - cx, ey - cy)
        svg.bounds.add(cx, cy, r + w)
        return f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(r)}" {style}/>'
    if item.tag == "fp_arc":
        p1, pm, p2 = (item.xy(t)[:2] for t in ("start", "mid", "end"))
        for x, y in (p1, pm, p2):
            svg.bounds.add(x, y, w)
        return f'<path d="{_arc_path(p1, pm, p2)}" {style}/>'
    if item.tag in ("fp_poly", "fp_curve"):
        pts = _pts(item.first("pts"), flip_y=False)
        if not pts:
            return ""
        for x, y in pts:
            svg.bounds.add(x, y, w)
        if item.tag == "fp_curve" and len(pts) == 4:
            return _bezier(pts, style)
        return _polygon(pts, style)
    return ""


def _pad(svg: _Svg, pad: Node) -> list[tuple[int, str]]:
    number = pad.value(0)
    kind = pad.value(1)  # smd, thru_hole, np_thru_hole, connect
    shape = pad.value(2)
    x, y, angle = pad.xy()
    size = pad.first("size")
    w = num(size.value(0)) if size else 1.0
    h = num(size.value(1), w) if size else 1.0
    layers_node = pad.first("layers")
    layers = layers_node.atoms() if layers_node else []
    front = any(lay in ("F.Cu", "*.Cu") for lay in layers)
    color = FP_COPPER if front or kind != "smd" else FP_COPPER_BACK
    if kind == "np_thru_hole":
        color = "none"

    transform = f' transform="translate({_f(x)} {_f(y)}) rotate({_f(-angle)})"'
    out: list[tuple[int, str]] = []
    if kind == "np_thru_hole":
        paint = f'fill="none" stroke="{FP_COPPER}" stroke-width="0.05"'
    else:
        paint = f'fill="{color}" stroke="none"'
    if shape == "circle":
        body = f'<circle cx="0" cy="0" r="{_f(w / 2)}" {paint}/>'
    elif shape == "oval":
        body = _centered_rect(w, h, paint, rx=min(w, h) / 2)
    elif shape == "roundrect":
        body = _centered_rect(w, h, paint, rx=num(pad.get("roundrect_rratio"), 0.25) * min(w, h))
    elif shape == "custom":
        prims = pad.first("primitives")
        pieces = [_centered_rect(w, h, paint)]
        if prims:
            for p in prims.children("gr_poly"):
                pts = _pts(p.first("pts"), flip_y=False)
                if pts:
                    pieces.append(_polygon(pts, paint))
                    for px, py in pts:
                        svg.bounds.add(x + px, y + py)
        body = "".join(pieces)
    else:  # rect, trapezoid y desconocidos
        body = _centered_rect(w, h, paint)
    out.append((4, f"<g{transform}>{body}</g>"))
    half = math.hypot(w, h) / 2
    svg.bounds.add(x, y, half)

    drill = pad.first("drill")
    if drill is not None and kind in ("thru_hole", "np_thru_hole"):
        atoms = [a for a in drill.atoms() if a != "oval"]
        dw = num(atoms[0]) if atoms else 0
        dh = num(atoms[1], dw) if len(atoms) > 1 else dw
        if dw > 0:
            rx = min(dw, dh) / 2
            out.append(
                (
                    5,
                    f'<g{transform}><rect x="{_f(-dw / 2)}" y="{_f(-dh / 2)}" width="{_f(dw)}" '
                    f'height="{_f(dh)}" rx="{_f(rx)}" fill="{FP_HOLE}"/></g>',
                )
            )
    if number and kind != "np_thru_hole":
        fs = max(0.25, min(min(w, h) * 0.55, 1.2))
        # Sobre un barreno (THT) el texto va claro con contorno oscuro; en SMD, oscuro.
        tht = kind == "thru_hole"
        fill, halo = (FP_SILK, FP_HOLE) if tht else (FP_PAD_TEXT, FP_COPPER)
        out.append(
            (
                6,
                f'<text x="{_f(x)}" y="{_f(y)}" font-size="{_f(fs)}" fill="{fill}" '
                f'stroke="{halo}" stroke-width="{_f(fs * (0.18 if tht else 0.12))}" '
                'paint-order="stroke" text-anchor="middle" dominant-baseline="central" '
                f'font-weight="bold">{escape(number)}</text>',
            )
        )
    return out
