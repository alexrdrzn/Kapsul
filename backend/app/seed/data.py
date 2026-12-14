"""Datos iniciales: familias, categorías, encapsulados y proveedores.

Todo es editable después desde la aplicación. Los colores de familia vienen de la
paleta Okabe-Ito y se separan en el eje azul-amarillo y por luminosidad para
deuteranopia; la letra (prefijo de referencia KiCad) es siempre la pista principal.
"""

# --- Plantillas de parámetros -------------------------------------------------
# type: "quantity" (número con unidad SI, admite 10k, 100n, 4R7…), "text", "int", "choice"


def q(key: str, label: str, unit: str) -> dict:
    return {"key": key, "label": label, "type": "quantity", "unit": unit}


def t(key: str, label: str) -> dict:
    return {"key": key, "label": label, "type": "text"}


def ch(key: str, label: str, options: list[str]) -> dict:
    return {"key": key, "label": label, "type": "choice", "options": options}


def i(key: str, label: str) -> dict:
    return {"key": key, "label": label, "type": "int"}


TOLERANCE = q("tolerance", "Tolerancia", "%")

# --- Familias ------------------------------------------------------------------
# (nombre, color, filamento sugerido)
FAMILIES = [
    ("Pasivos", "#F0E442", "PLA amarillo"),
    ("Semiconductores discretos", "#D55E00", "PLA naranja oscuro"),
    ("Circuitos integrados", "#0072B2", "PLA azul"),
    ("Electromecánicos", "#2B2B2B", "PLA negro"),
    ("Módulos y tarjetas", "#56B4E9", "PLA azul claro"),
    ("Visualización", "#E8E8E8", "PLA blanco"),
    ("Consumibles y varios", "#8C8C8C", "PLA gris"),
]

# --- Categorías ----------------------------------------------------------------
# (familia, nombre, prefijo, ícono lucide, símbolo KiCad, plantilla, hijos)
CATEGORIES = [
    (
        "Pasivos",
        "Resistencias",
        "R",
        "minus",
        "Device:R",
        [q("resistance", "Resistencia", "Ω"), TOLERANCE, q("power", "Potencia", "W")],
        [],
    ),
    (
        "Pasivos",
        "Capacitores",
        "C",
        "pause",
        "Device:C",
        [
            q("capacitance", "Capacitancia", "F"),
            q("voltage", "Voltaje", "V"),
            ch(
                "dielectric",
                "Dieléctrico",
                [
                    "C0G/NP0",
                    "X5R",
                    "X7R",
                    "Y5V",
                    "Electrolítico",
                    "Tantalio",
                    "Polímero",
                    "Película",
                ],
            ),
            TOLERANCE,
        ],
        [],
    ),
    (
        "Pasivos",
        "Inductores",
        "L",
        "waves",
        "Device:L",
        [
            q("inductance", "Inductancia", "H"),
            q("current", "Corriente", "A"),
            q("dcr", "Resistencia DC", "Ω"),
        ],
        [],
    ),
    (
        "Pasivos",
        "Cristales y osciladores",
        "Y",
        "activity",
        "Device:Crystal",
        [q("frequency", "Frecuencia", "Hz"), q("load_capacitance", "Capacitancia de carga", "F")],
        [],
    ),
    (
        "Pasivos",
        "Fusibles",
        "F",
        "shield",
        "Device:Fuse",
        [
            q("current", "Corriente", "A"),
            q("voltage", "Voltaje", "V"),
            ch("fuse_type", "Tipo", ["Rápido", "Lento", "PTC reseteable"]),
        ],
        [],
    ),
    (
        "Semiconductores discretos",
        "Diodos",
        "D",
        "triangle-right",
        "Device:D",
        [
            ch("diode_type", "Tipo", ["Rectificador", "Schottky", "Zener", "TVS", "Señal"]),
            q("vr", "Voltaje inverso", "V"),
            q("if", "Corriente directa", "A"),
        ],
        [
            (
                "LEDs",
                "D",
                "lightbulb",
                "Device:LED",
                [t("color", "Color"), q("vf", "Voltaje directo", "V"), q("if", "Corriente", "A")],
            ),
        ],
    ),
    (
        "Semiconductores discretos",
        "Transistores",
        "Q",
        "git-fork",
        "",
        [
            ch("transistor_type", "Tipo", ["NPN", "PNP", "MOSFET-N", "MOSFET-P", "IGBT", "JFET"]),
            q("vmax", "Voltaje máx. (Vce/Vds)", "V"),
            q("imax", "Corriente máx. (Ic/Id)", "A"),
            q("rds_on", "Rds(on)", "Ω"),
        ],
        [],
    ),
    (
        "Circuitos integrados",
        "Circuitos integrados",
        "U",
        "cpu",
        "",
        [t("function", "Función")],
        [
            (
                "Microcontroladores",
                "U",
                "cpu",
                "",
                [
                    t("core", "Núcleo"),
                    q("flash", "Flash", "B"),
                    q("ram", "RAM", "B"),
                    q("frequency", "Frecuencia", "Hz"),
                ],
            ),
            (
                "Microprocesadores",
                "U",
                "cpu",
                "",
                [t("core", "Núcleo"), q("frequency", "Frecuencia", "Hz")],
            ),
            (
                "Reguladores de voltaje",
                "U",
                "zap",
                "",
                [
                    ch(
                        "regulator_type",
                        "Tipo",
                        ["Lineal / LDO", "Buck", "Boost", "Buck-Boost", "Referencia"],
                    ),
                    q("vout", "Voltaje de salida", "V"),
                    q("iout", "Corriente de salida", "A"),
                ],
            ),
            (
                "Amplificadores operacionales",
                "U",
                "triangle",
                "",
                [i("channels", "Canales"), q("gbw", "Ancho de banda", "Hz")],
            ),
            ("Lógica", "U", "binary", "", [t("family", "Familia lógica")]),
        ],
    ),
    (
        "Electromecánicos",
        "Conectores",
        "J",
        "plug",
        "",
        [i("pins", "Pines"), q("pitch", "Paso", "m"), t("connector_type", "Tipo")],
        [],
    ),
    (
        "Electromecánicos",
        "Botones e interruptores",
        "SW",
        "toggle-left",
        "",
        [ch("switch_type", "Tipo", ["Pulsador", "Deslizable", "Palanca", "DIP", "Encoder"])],
        [],
    ),
    (
        "Electromecánicos",
        "Relés",
        "K",
        "toggle-right",
        "",
        [
            q("coil_voltage", "Voltaje de bobina", "V"),
            q("contact_current", "Corriente de contacto", "A"),
        ],
        [],
    ),
    (
        "Electromecánicos",
        "Buzzers y bocinas",
        "BZ",
        "volume-2",
        "Device:Buzzer",
        [],
        [],
    ),
    (
        "Módulos y tarjetas",
        "Tarjetas de desarrollo",
        "A",
        "circuit-board",
        "",
        [t("mcu", "Microcontrolador / SoC")],
        [],
    ),
    (
        "Módulos y tarjetas",
        "Módulos",
        "A",
        "box",
        "",
        [t("function", "Función"), t("interface", "Interfaz")],
        [],
    ),
    (
        "Visualización",
        "Pantallas y displays",
        "DS",
        "monitor",
        "",
        [t("size", "Tamaño"), t("resolution", "Resolución"), t("interface", "Interfaz")],
        [],
    ),
    (
        "Consumibles y varios",
        "Consumibles",
        "",
        "flask-conical",
        "",
        [],
        [],
    ),
    (
        "Consumibles y varios",
        "Cable",
        "",
        "cable",
        "",
        [q("gauge", "Calibre (AWG)", ""), t("color", "Color")],
        [],
    ),
    (
        "Consumibles y varios",
        "Tornillería",
        "",
        "wrench",
        "",
        [t("size", "Medida")],
        [],
    ),
]

# --- Encapsulados --------------------------------------------------------------
# (nombre, montaje, pines, {prefijo: footprint KiCad})


def _chip(size: str, metric: str) -> dict[str, str]:
    return {
        "R": f"Resistor_SMD:R_{size}_{metric}Metric",
        "C": f"Capacitor_SMD:C_{size}_{metric}Metric",
        "L": f"Inductor_SMD:L_{size}_{metric}Metric",
        "D": f"LED_SMD:LED_{size}_{metric}Metric",
        "F": f"Fuse:Fuse_{size}_{metric}Metric",
    }


PACKAGES = [
    ("0402", "smd", 2, _chip("0402", "1005")),
    ("0603", "smd", 2, _chip("0603", "1608")),
    ("0805", "smd", 2, _chip("0805", "2012")),
    ("1206", "smd", 2, _chip("1206", "3216")),
    ("SOD-123", "smd", 2, {"*": "Diode_SMD:D_SOD-123"}),
    ("SMA", "smd", 2, {"*": "Diode_SMD:D_SMA"}),
    ("SOT-23", "smd", 3, {"*": "Package_TO_SOT_SMD:SOT-23"}),
    ("SOT-23-5", "smd", 5, {"*": "Package_TO_SOT_SMD:SOT-23-5"}),
    ("SOT-223", "smd", 4, {"*": "Package_TO_SOT_SMD:SOT-223-3_TabPin2"}),
    ("SOIC-8", "smd", 8, {"*": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"}),
    ("SOIC-14", "smd", 14, {"*": "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"}),
    ("SOIC-16", "smd", 16, {"*": "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"}),
    ("TSSOP-20", "smd", 20, {"*": "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm"}),
    ("LQFP-48", "smd", 48, {"*": "Package_QFP:LQFP-48_7x7mm_P0.5mm"}),
    ("QFN-32", "smd", 32, {"*": "Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.45x3.45mm"}),
    (
        "Axial",
        "tht",
        2,
        {
            "R": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
            "D": "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal",
        },
    ),
    ("Radial 5 mm", "tht", 2, {"C": "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm"}),
    ("LED 5 mm", "tht", 2, {"*": "LED_THT:LED_D5.0mm"}),
    ("LED 3 mm", "tht", 2, {"*": "LED_THT:LED_D3.0mm"}),
    ("TO-92", "tht", 3, {"*": "Package_TO_SOT_THT:TO-92_Inline"}),
    ("TO-220", "tht", 3, {"*": "Package_TO_SOT_THT:TO-220-3_Vertical"}),
    ("DIP-8", "tht", 8, {"*": "Package_DIP:DIP-8_W7.62mm"}),
    ("DIP-14", "tht", 14, {"*": "Package_DIP:DIP-14_W7.62mm"}),
    ("DIP-16", "tht", 16, {"*": "Package_DIP:DIP-16_W7.62mm"}),
    ("Módulo", "other", None, {}),
]

# --- Proveedores (en orden de uso) ------------------------------------------------
SUPPLIERS = [
    ("AliExpress", "https://www.aliexpress.com"),
    ("Mouser", "https://www.mouser.mx"),
    ("DigiKey", "https://www.digikey.com.mx"),
    ("LCSC", "https://www.lcsc.com"),
    ("Tayda", "https://www.taydaelectronics.com"),
]
