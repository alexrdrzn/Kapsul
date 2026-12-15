"""Etiquetas con código QR en PDF: hojas A4 adhesivas e impresoras Brother QL.

El QR lleva una URL corta (https://<host>/l/L-000123) para que cualquier cámara de
celular la abra. La letra de la categoría va grande y en recuadro: es la pista
principal (deuteranopia); el color de la familia es secundario.
"""

import io
from dataclasses import dataclass
from pathlib import Path

import segno
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

# --- Fuentes (Ω y µ necesitan una TTF; Helvetica no las tiene) ------------------------

_FONT_DIRS = [Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/dejavu")]
FONT, FONT_BOLD = "Helvetica", "Helvetica-Bold"
for d in _FONT_DIRS:
    if (d / "DejaVuSans.ttf").exists():
        pdfmetrics.registerFont(TTFont("DejaVu", str(d / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(d / "DejaVuSans-Bold.ttf")))
        FONT, FONT_BOLD = "DejaVu", "DejaVu-Bold"
        break


def _safe(text: str) -> str:
    if FONT == "Helvetica":
        return text.replace("Ω", "ohm")
    return text


# --- Plantillas ------------------------------------------------------------------------


@dataclass(frozen=True)
class Template:
    key: str
    name: str
    label_w: float  # mm
    label_h: float
    # Hoja: si page es None, cada etiqueta es una página de su tamaño (Brother QL).
    page: tuple[float, float] | None = None
    cols: int = 1
    rows: int = 1
    margin_left: float = 0
    margin_top: float = 0
    gap_x: float = 0
    gap_y: float = 0
    cut_marks: bool = False


TEMPLATES: dict[str, Template] = {
    t.key: t
    for t in [
        Template("ql-29x60", "Brother QL · cinta 29 mm · 29×60 mm", 60, 29),
        Template("ql-12x36", "Brother QL · cinta 12 mm · 12×36 mm (Gridfinity)", 36, 12),
        Template("ql-62x100", "Brother QL · cinta 62 mm · 62×100 mm", 100, 62),
        Template(
            "a4-3x8", "A4 adhesiva · 3×8 · 70×37 mm", 70, 37, A4, 3, 8, 0, 0.5,
        ),
        Template(
            "a4-l7160", "A4 adhesiva · Avery L7160 · 63.5×38.1 mm",
            63.5, 38.1, A4, 3, 7, 7.2, 15.1, 2.5, 0,
        ),
        Template(
            "a4-cut-29x60", "A4 para recortar · 29×60 mm (tamaño Brother)",
            60, 29, A4, 3, 10, 15, 3.5, 0, 0, True,
        ),
        Template(
            "a4-cut-12x36", "A4 para recortar · 12×36 mm (Gridfinity)",
            36, 12, A4, 5, 22, 7.5, 6.5, 0, 0, True,
        ),
    ]
}  # fmt: skip


@dataclass
class LabelItem:
    url: str  # contenido del QR
    code: str  # L-000123 / ORG-A3
    title: str  # valor o nombre ("10 kΩ")
    subtitle: str = ""  # MPN · encapsulado
    detail: str = ""  # fecha · cantidad / ruta
    letter: str = ""  # R, C, U…
    color: str = "#FFFFFF"


# --- Dibujo -----------------------------------------------------------------------------


def _draw_qr(c: Canvas, data: str, x: float, y: float, size: float) -> None:
    qr = segno.make(data, error="m", micro=False)
    matrix = list(qr.matrix)
    n = len(matrix)
    quiet = 1  # módulos de margen (el resto lo da el borde de la etiqueta)
    cell = size / (n + 2 * quiet)
    c.setFillColor(black)
    for r, row in enumerate(matrix):
        for col, v in enumerate(row):
            if v:
                c.rect(x + (col + quiet) * cell, y + size - (r + 1 + quiet) * cell, cell, cell,
                       stroke=0, fill=1)  # fmt: skip


def _fit(c: Canvas, text: str, font: str, max_size: float, max_w: float, min_size=4.0) -> float:
    size = max_size
    while size > min_size and pdfmetrics.stringWidth(text, font, size) > max_w:
        size -= 0.25
    return size


def _text(
    c: Canvas, text: str, x: float, y: float, font: str, size: float, max_w: float, shrink=0.7
) -> None:
    """Texto en una línea: reduce hasta `shrink` del tamaño y luego recorta con «…»."""
    text = _safe(text)
    size = _fit(c, text, font, size, max_w, min_size=size * shrink)
    while pdfmetrics.stringWidth(text, font, size) > max_w and len(text) > 2:
        text = text[:-2] + "…"
    c.setFont(font, size)
    c.drawString(x, y, text)


def _readable_on(hex_color: str):
    n = int(hex_color.lstrip("#"), 16)
    r, g, b = (n >> 16) & 255, (n >> 8) & 255, n & 255
    return black if (0.299 * r + 0.587 * g + 0.114 * b) > 140 else white


def draw_label(c: Canvas, item: LabelItem, x: float, y: float, w: float, h: float) -> None:
    """Dibuja una etiqueta en (x, y) con tamaño w×h (en puntos)."""
    pad = min(1.5 * mm, h * 0.08)
    qr = h - 2 * pad
    _draw_qr(c, item.url, x + pad, y + pad, qr)
    tx = x + pad + qr + pad
    avail = x + w - pad - tx
    small = h < 18 * mm

    # Recuadro con la letra (color de familia + letra con contraste + borde negro).
    tile = 0
    if item.letter:
        tile = min(h * (0.62 if small else 0.38), avail * 0.4)
        ty = y + h - pad - tile
        c.setFillColor(HexColor(item.color))
        c.setStrokeColor(black)
        c.setLineWidth(0.8)
        c.rect(tx, ty, tile, tile, stroke=1, fill=1)
        c.setFillColor(_readable_on(item.color))
        size = _fit(c, item.letter, FONT_BOLD, tile * 0.7, tile * 0.85)
        c.setFont(FONT_BOLD, size)
        c.drawCentredString(tx + tile / 2, ty + (tile - size * 0.72) / 2, item.letter)
        c.setFillColor(black)

    if small:
        # Una o dos líneas junto a la letra.
        lx = tx + tile + (pad if tile else 0)
        lw = x + w - pad - lx
        _text(c, item.title, lx, y + h * 0.52, FONT_BOLD, h * 0.36, lw)
        _text(c, item.code, lx, y + pad + 0.3 * mm, FONT, h * 0.2, lw)
        return

    # Título al lado de la letra si cabe razonablemente; si no, en su propia línea.
    title_size = h * 0.17
    line = h * 0.1
    lx = tx + tile + (pad * 1.5 if tile else 0)
    beside_w = x + w - pad - lx
    title = _safe(item.title)
    fits_beside = pdfmetrics.stringWidth(title, FONT_BOLD, title_size * 0.7) <= beside_w
    if fits_beside:
        ty = y + h - pad - tile * 0.5 - title_size * 0.35 if tile else y + h - pad - title_size
        _text(c, title, lx, ty, FONT_BOLD, title_size, beside_w)
        cur = y + h - pad - max(tile, title_size) - line * 1.4
    else:
        cur = y + h - pad - tile - title_size * 0.95
        _text(c, title, tx, cur, FONT_BOLD, title_size * 0.8, avail, shrink=0.6)
        cur -= line * 1.4
    for txt in (item.subtitle, item.detail):
        if txt and cur > y + pad + line * 1.3:
            _text(c, txt, tx, cur, FONT, line, avail)
            cur -= line * 1.35
    _text(c, item.code, tx, y + pad + 0.5 * mm, FONT_BOLD, line * 1.1, avail)


def _cut_marks(c: Canvas, x: float, y: float, w: float, h: float) -> None:
    c.setStrokeColor(HexColor("#999999"))
    c.setLineWidth(0.3)
    c.setDash(2, 2)
    c.rect(x, y, w, h, stroke=1, fill=0)
    c.setDash()


def render_pdf(items: list[LabelItem], template_key: str, skip: int = 0) -> bytes:
    t = TEMPLATES[template_key]
    buf = io.BytesIO()
    w, h = t.label_w * mm, t.label_h * mm
    if t.page is None:
        c = Canvas(buf, pagesize=(w, h))
        c.setTitle("Etiquetas Kapsul")
        for item in items:
            draw_label(c, item, 0, 0, w, h)
            c.showPage()
    else:
        c = Canvas(buf, pagesize=t.page)
        c.setTitle("Etiquetas Kapsul")
        per_page = t.cols * t.rows
        slots = [None] * skip + items
        for i, item in enumerate(slots):
            if i and i % per_page == 0:
                c.showPage()
            pos = i % per_page
            col, row = pos % t.cols, pos // t.cols
            x = (t.margin_left + col * (t.label_w + t.gap_x)) * mm
            y = t.page[1] - (t.margin_top + (row + 1) * t.label_h + row * t.gap_y) * mm
            if item is not None:
                if t.cut_marks:
                    _cut_marks(c, x, y, w, h)
                draw_label(c, item, x, y, w, h)
        c.showPage()
    c.save()
    return buf.getvalue()
