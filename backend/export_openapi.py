"""Write the OpenAPI schema to frontend/openapi.json. Run: python export_openapi.py"""

import json
from pathlib import Path

from app.main import app

OUT = Path(__file__).resolve().parents[1] / "frontend" / "openapi.json"

OUT.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
print(f"Wrote {OUT}")
