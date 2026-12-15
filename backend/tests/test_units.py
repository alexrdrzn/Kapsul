import pytest

from app.services.units import (
    ParamsError,
    ValueParseError,
    decode_smd_code,
    format_quantity,
    normalize_params,
    parse_quantity,
    primary_value,
)


@pytest.mark.parametrize(
    ("text", "unit", "expected"),
    [
        ("10k", "Ω", 10_000),
        ("10 kΩ", "Ω", 10_000),
        ("4k7", "Ω", 4_700),
        ("4R7", "Ω", 4.7),
        ("10R", "Ω", 10),
        ("1M", "Ω", 1_000_000),
        ("100n", "F", 100e-9),
        ("100nF", "F", 100e-9),
        ("2,2u", "F", 2.2e-6),
        ("2u2", "F", 2.2e-6),
        ("4.7µF", "F", 4.7e-6),
        ("16MHz", "Hz", 16e6),
        ("5mm", "m", 0.005),
        ("2.54mm", "m", 0.00254),
        ("32k", "B", 32 * 1024),
        ("1%", "%", 1),
        ("0.25", "W", 0.25),
        ("1e-6", "F", 1e-6),
    ],
)
def test_parse_quantity(text, unit, expected):
    assert parse_quantity(text, unit) == pytest.approx(expected)


@pytest.mark.parametrize("bad", ["", "abc", "10kk", "1.2.3"])
def test_parse_quantity_errors(bad):
    with pytest.raises(ValueParseError):
        parse_quantity(bad, "Ω")


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (10_000, "Ω", "10 kΩ"),
        (4_700, "Ω", "4.7 kΩ"),
        (4.7, "Ω", "4.7 Ω"),
        (100e-9, "F", "100 nF"),
        (2.2e-6, "F", "2.2 µF"),
        (16e6, "Hz", "16 MHz"),
        (0.00254, "m", "2.54 mm"),
        (32 * 1024, "B", "32 KiB"),
        (1, "%", "1 %"),
    ],
)
def test_format_quantity(value, unit, expected):
    assert format_quantity(value, unit) == expected


@pytest.mark.parametrize(
    ("code", "kind", "expected"),
    [
        ("103", "resistor", 10_000),
        ("1002", "resistor", 10_000),
        ("4R7", "resistor", 4.7),
        ("R10", "resistor", 0.1),
        ("01C", "resistor", 10_000),
        ("68X", "resistor", 49.9),
        ("104", "capacitor", 100e-9),
        ("4R7", "capacitor", 4.7e-12),
        ("XYZ", "resistor", None),
    ],
)
def test_decode_smd_code(code, kind, expected):
    result = decode_smd_code(code, kind)
    assert result == (pytest.approx(expected) if expected is not None else None)


TEMPLATE = [
    {"key": "resistance", "label": "Resistencia", "type": "quantity", "unit": "Ω"},
    {"key": "tolerance", "label": "Tolerancia", "type": "quantity", "unit": "%"},
    {"key": "pins", "label": "Pines", "type": "int"},
]


def test_normalize_params():
    out = normalize_params(
        {"resistance": "4k7", "tolerance": "1%", "pins": "2", "color": "azul", "vacio": ""},
        TEMPLATE,
    )
    assert out["resistance"] == {"value": 4700.0, "unit": "Ω", "display": "4.7 kΩ"}
    assert out["pins"] == {"value": 2, "display": "2"}
    assert out["color"] == {"value": "azul", "display": "azul"}
    assert "vacio" not in out
    assert primary_value(out, TEMPLATE) == "4.7 kΩ"
    # Re-normalizar lo ya guardado no cambia nada
    assert normalize_params(out, TEMPLATE) == out


def test_normalize_params_errors():
    with pytest.raises(ParamsError) as e:
        normalize_params({"resistance": "mucho"}, TEMPLATE)
    assert "resistance" in e.value.errors
