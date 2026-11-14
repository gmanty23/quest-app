"""Write the FastAPI OpenAPI schema to a file (input of `npm run gen:api` in frontend/).

    python backend/scripts/export_openapi.py frontend/.openapi.json
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("LLM_MOCK", "1")
os.environ.setdefault("GEO_MOCK", "1")

from app.main import app  # noqa: E402

if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
    out.write_text(json.dumps(app.openapi(), indent=1), encoding="utf-8")
    print(f"wrote {out}")
