from __future__ import annotations

import os
from pathlib import Path

_DEFAULT = Path(__file__).resolve().parent.parent / "data" / "yarncone.db"


def db_path() -> Path:
    raw = os.environ.get("YARNCONE_DB", str(_DEFAULT))
    p = Path(raw)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


LOGIN_USER = "yarn01"
LOGIN_PASS = "yarn01"
SESSION_COOKIE = "yarncone_session"
