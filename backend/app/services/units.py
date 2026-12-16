"""Valores en notación de ingeniería: "10k", "4k7", "4R7", "100nF", "2,2u", "1M".

Todo se guarda en unidades SI (Ω, F, H, V, A, W, Hz, m, B, %) para poder filtrar
y ordenar. También decodifica códigos impresos en piezas SMD ("103", "4R7", "01C").
"""

import math
import re
from decimal import Decimal, InvalidOperation

# Prefijos SI. "M" = mega, "m" = mili. "u" y "µ"/"μ" = micro.
PREFIXES: dict[str, int] = {
    "p": -12,
    "n": -9,
    "u": -6,
    "µ": -6,
    "μ": -6,
    "m": -3,
    "k": 3,
    "K": 3,
    "M": 6,
    "G": 9,
}

# Para mostrar (sin K mayúscula ni μ griega duplicada).
DISPLAY_PREFIXES = [
    (9, "G"),
    (6, "M"),
    (3, "k"),
    (0, ""),
    (-3, "m"),
    (-6, "µ"),
    (-9, "n"),
    (-12, "p"),
]

# Sufijos de unidad que se aceptan al escribir (además del símbolo exacto).
UNIT_ALIASES: dict[str, list[str]] = {
    "Ω": ["Ω", "ohms", "ohm", "R"],
    "F": ["F"],
    "H": ["H"],
    "V": ["V"],
    "A": ["A"],
    "W": ["W"],
    "Hz": ["Hz", "hz", "HZ"],
    "m": ["m"],
    "B": ["B", "bytes", "byte"],
    "%": ["%"],
}

_NUMBER = r"\d+(?:[.,]\d+)?"
# 4k7, 4R7, 2u2, 1M5 — el prefijo funciona como punto decimal.
_INFIX = re.compile(r"^(\d+)([pnuµμmkKMGR])(\d+)$")
_PLAIN = re.compile(rf"^({_NUMBER}(?:[eE][-+]?\d+)?)\s*([pnuµμmkKMG])?$")


class ValueParseError(ValueError):
    pass


def _strip_unit(text: str, unit: str) -> str:
    """Quita el símbolo de unidad del final, si está ("100nF" → "100n")."""
    for alias in sorted(UNIT_ALIASES.get(unit, [unit]), key=len, reverse=True):
        # "R" solo cuenta como unidad si va al final después de un número ("10R").
        if alias and text.endswith(alias) and len(text) > len(alias):
            rest = text[: -len(alias)].rstrip()
            # Evita que "m" (metros) se coma el prefijo de "5mm": solo quita una vez.
            return rest
    return text


def parse_quantity(raw: str | float | int, unit: str = "") -> float:
    """Convierte un texto a número en unidades SI. Lanza ValueParseError si no se entiende."""
    if isinstance(raw, int | float):
        return float(raw)
    text = raw.strip().replace(" ", "")
    if not text:
        raise ValueParseError("Valor vacío")
    if unit:
        text = _strip_unit(text, unit)

    binary = unit == "B"

    m = _INFIX.match(text)
    if m:
        whole, prefix, frac = m.groups()
        exp = 0 if prefix == "R" else PREFIXES[prefix]
        number = Decimal(f"{whole}.{frac}")
        return _apply(number, exp, binary)

    m = _PLAIN.match(text)
    if m:
        number_txt, prefix = m.groups()
        try:
            number = Decimal(number_txt.replace(",", "."))
        except InvalidOperation as e:
            raise ValueParseError(f"No entiendo el valor «{raw}»") from e
        return _apply(number, PREFIXES[prefix] if prefix else 0, binary)

    raise ValueParseError(f"No entiendo el valor «{raw}»")


def _apply(number: Decimal, exp: int, binary: bool) -> float:
    if binary and exp > 0:
        return float(number * (1024 ** (exp // 3)))
    return float(number * (Decimal(10) ** exp))


def format_quantity(value: float, unit: str = "") -> str:
    """10000, "Ω" → "10 kΩ"; 1e-7, "F" → "100 nF"; 0.01, "%" → "0.01 %"."""
    if value == 0:
        return f"0 {unit}".strip()
    if unit in ("%", ""):
        return f"{_trim(value)} {unit}".strip()
    if unit == "B":
        for exp, prefix in ((3, "Gi"), (2, "Mi"), (1, "Ki")):
            if abs(value) >= 1024**exp:
                return f"{_trim(value / 1024**exp)} {prefix}B"
        return f"{_trim(value)} B"
    exp = int(math.floor(math.log10(abs(value)) / 3) * 3)
    exp = max(-12, min(9, exp))
    prefix = dict(DISPLAY_PREFIXES)[exp]
    return f"{_trim(value / 10**exp)} {prefix}{unit}"


def _trim(x: float) -> str:
    """Hasta 3 cifras significativas útiles, sin ceros sobrantes."""
    txt = f"{x:.4g}"
    if "e" in txt:
        txt = f"{x:.6f}"
    if "." in txt:
        txt = txt.rstrip("0").rstrip(".")
    return txt


# --- Códigos SMD -------------------------------------------------------------------

# EIA-96: código de 2 dígitos → valor base (3 cifras significativas).
_EIA96_VALUES = [
    100, 102, 105, 107, 110, 113, 115, 118, 121, 124, 127, 130, 133, 137, 140, 143,
    147, 150, 154, 158, 162, 165, 169, 174, 178, 182, 187, 191, 196, 200, 205, 210,
    215, 221, 226, 232, 237, 243, 249, 255, 261, 267, 274, 280, 287, 294, 301, 309,
    316, 324, 332, 340, 348, 357, 365, 374, 383, 392, 402, 412, 422, 432, 442, 453,
    464, 475, 487, 499, 511, 523, 536, 549, 562, 576, 590, 604, 619, 634, 649, 665,
    681, 698, 715, 732, 750, 768, 787, 806, 825, 845, 866, 887, 909, 931, 953, 976,
]  # fmt: skip
_EIA96_MULT = {
    "Z": -3, "Y": -2, "R": -2, "X": -1, "S": -1, "A": 0, "B": 1, "H": 1,
    "C": 2, "D": 3, "E": 4, "F": 5,
}  # fmt: skip


def decode_smd_code(code: str, kind: str = "resistor") -> float | None:
    """Decodifica el código impreso. Resistencias en Ω; capacitores en F.

    Resistencias: "103" → 10 kΩ, "1002" → 10 kΩ, "4R7" → 4.7 Ω, "R10" → 0.1 Ω,
    "01C" (EIA-96) → 10 kΩ. Capacitores: "104" → 100 nF (base en pF).
    """
    c = code.strip().upper()
    if kind == "capacitor":
        if re.fullmatch(r"\d{3}", c):
            return int(c[:2]) * 10 ** int(c[2]) * 1e-12
        if re.fullmatch(r"\d*R\d+|\d+R\d*", c):
            return float(c.replace("R", ".")) * 1e-12
        return None

    if re.fullmatch(r"\d{3}", c):
        return float(int(c[:2]) * 10 ** int(c[2]))
    if re.fullmatch(r"\d{4}", c):
        return float(int(c[:3]) * 10 ** int(c[3]))
    if re.fullmatch(r"\d*R\d+|\d+R\d*", c):
        return float(c.replace("R", ".") if not c.startswith("R") else "0" + c.replace("R", "."))
    m = re.fullmatch(r"(\d{2})([A-Z])", c)
    if m and m.group(2) in _EIA96_MULT and 1 <= int(m.group(1)) <= 96:
        return _EIA96_VALUES[int(m.group(1)) - 1] * 10.0 ** _EIA96_MULT[m.group(2)]
    return None


# --- Parámetros de piezas ------------------------------------------------------------


def normalize_params(raw: dict, template: list[dict]) -> dict:
    """Convierte lo que escribe el usuario a la forma guardada.

    {"resistance": "10k"} → {"resistance": {"value": 10000.0, "unit": "Ω", "display": "10 kΩ"}}
    Los campos que no están en la plantilla se guardan como texto. Los vacíos se omiten.
    """
    spec = {p["key"]: p for p in template}
    out: dict = {}
    errors: dict[str, str] = {}
    for key, value in raw.items():
        if isinstance(value, dict):  # ya normalizado (p. ej. al editar)
            value = value.get("input", value.get("display", value.get("value")))
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        p = spec.get(key, {"type": "text"})
        try:
            match p["type"]:
                case "quantity":
                    unit = p.get("unit", "")
                    v = parse_quantity(value, unit)
                    out[key] = {"value": v, "unit": unit, "display": format_quantity(v, unit)}
                case "int":
                    v = int(str(value).strip())
                    out[key] = {"value": v, "display": str(v)}
                case _:
                    v = str(value).strip()
                    if p["type"] == "choice" and p.get("options") and v not in p["options"]:
                        # Se acepta igual: las opciones son sugerencias.
                        pass
                    out[key] = {"value": v, "display": v}
        except (ValueParseError, ValueError):
            errors[key] = f"«{value}» no es un valor válido para {p.get('label', key)}"
    if errors:
        raise ParamsError(errors)
    return out


class ParamsError(ValueError):
    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(errors.values()))
        self.errors = errors


def primary_value(params: dict, template: list[dict]) -> str:
    """El valor que identifica a la pieza en tarjetas y etiquetas ("10 kΩ", "100 nF")."""
    for p in template:
        if p["key"] in params:
            return params[p["key"]]["display"]
    return ""


# --- KiCad --------------------------------------------------------------------------

_KICAD_PREFIXES = {-12: "p", -9: "n", -6: "u", -3: "m", 0: "", 3: "k", 6: "M", 9: "G"}
# Unidad que se omite en el campo Value de KiCad según el prefijo de referencia
# (convención habitual: "10k", "100n", "4.7u").
_KICAD_IMPLICIT_UNIT = {"R": "Ω", "C": "F", "L": "H"}


def kicad_value(params: dict, template: list[dict], ref_prefix: str) -> str:
    """Valor para el campo Value de KiCad: ASCII y compacto ("10k", "100n", "16MHz")."""
    for spec in template:
        entry = params.get(spec["key"])
        if not entry:
            continue
        value, unit = entry.get("value"), entry.get("unit", "")
        if not isinstance(value, int | float) or unit in ("", "%", "B"):
            return str(entry.get("display", "")).replace("µ", "u").replace("Ω", "")
        if value == 0:
            exp = 0
        else:
            exp = int(math.floor(math.log10(abs(value)) / 3) * 3)
            exp = max(-12, min(9, exp))
        suffix = "" if _KICAD_IMPLICIT_UNIT.get(ref_prefix) == unit else unit
        return f"{_trim(value / 10**exp)}{_KICAD_PREFIXES[exp]}{suffix.replace('Ω', 'Ohm')}"
    return ""
