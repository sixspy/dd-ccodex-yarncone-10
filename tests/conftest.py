from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ["YARNCONE_DB"] = str(Path(__file__).resolve().parent / "_test.db")

from backend.db import init_db  # noqa: E402
from backend.seed_loader import load_seed  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _seed_db():
    db = Path(os.environ["YARNCONE_DB"])
    if db.exists():
        db.unlink()
    init_db()
    load_seed()
    yield
    if db.exists():
        db.unlink()