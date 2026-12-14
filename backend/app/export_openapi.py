"""Escribe openapi.json para generar los tipos del frontend: python -m app.export_openapi"""

import json
from pathlib import Path

from app.main import app

out = Path(__file__).resolve().parent.parent / "openapi.json"
out.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n")
print(f"OpenAPI escrito en {out}")
