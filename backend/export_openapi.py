"""Write the API's OpenAPI schema to frontend/openapi.json.

The frontend generates its TypeScript types from that file (npm run gen:types), so
run this whenever a route or schema changes. No database connection is needed.

Usage, from backend/ with the venv active:
    python export_openapi.py
"""

import json
from pathlib import Path

from app.main import app

OUT = Path(__file__).resolve().parents[1] / "frontend" / "openapi.json"

OUT.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
print(f"Wrote {OUT}")
