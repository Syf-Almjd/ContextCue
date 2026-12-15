"""Write the server's OpenAPI schema to packages/contextcue/openapi.json."""

from __future__ import annotations

import json
from pathlib import Path

from contextcue import MemoryStore
from contextcue.server import create_app

OUT = Path(__file__).resolve().parents[1] / "openapi.json"

if __name__ == "__main__":
    schema = create_app(MemoryStore.from_seed(), api_token="").openapi()
    OUT.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")
