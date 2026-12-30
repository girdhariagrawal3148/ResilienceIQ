from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
