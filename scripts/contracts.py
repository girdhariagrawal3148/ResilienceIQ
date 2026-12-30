"""Generate the public API and signed business outcome schemas without opening a database."""
import json
from pathlib import Path

from backend.api import create_app
from backend.resilience import Receipt


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    app = create_app({}, schema_only=True)
    try:
        (root / "docs/openapi.json").write_text(json.dumps(app.openapi(), indent=2))
        (root / "uipath/contracts/receipt.json").write_text(json.dumps(Receipt.model_json_schema(), indent=2))
    finally:
        app.state.store.close()
