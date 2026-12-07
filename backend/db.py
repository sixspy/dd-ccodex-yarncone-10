from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.config import db_path

_SCHEMA = '''
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    display_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS yarn_lots (
    id INTEGER PRIMARY KEY,
    lot_code TEXT UNIQUE NOT NULL,
    color_name TEXT NOT NULL,
    fiber_blend TEXT NOT NULL,
    target_twist_cpm REAL NOT NULL,
    moisture_pct REAL NOT NULL,
    colorfast_pending INTEGER NOT NULL DEFAULT 1,
    archived INTEGER NOT NULL DEFAULT 0,
    sale_grade TEXT NOT NULL DEFAULT 'mass',
    upper_meters REAL,
    lower_meters REAL,
    meters_txn_id TEXT,
    vat_code TEXT,
    dye_case_closed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dye_timeline (
    id INTEGER PRIMARY KEY,
    lot_id INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    event_kind TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    actor TEXT NOT NULL,
    FOREIGN KEY (lot_id) REFERENCES yarn_lots(id)
);

CREATE TABLE IF NOT EXISTS vat_registry (
    vat_code TEXT PRIMARY KEY,
    capacity_kg REAL NOT NULL,
    valve_feedback_ok INTEGER NOT NULL DEFAULT 1,
    occupied_lot_id INTEGER,
  occupied_since TEXT
);

CREATE TABLE IF NOT EXISTS tension_readings (
    id INTEGER PRIMARY KEY,
    lot_id INTEGER NOT NULL,
    creel_side TEXT NOT NULL,
    reading_cn REAL,
    captured_at TEXT NOT NULL,
    shift_estimate_used INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS outbound_slips (
    id INTEGER PRIMARY KEY,
    lot_id INTEGER NOT NULL,
    slip_code TEXT UNIQUE NOT NULL,
    twist_printed INTEGER NOT NULL DEFAULT 0,
    twist_value REAL,
    dye_stamp_ok INTEGER NOT NULL DEFAULT 0,
    cone_stamp_ok INTEGER NOT NULL DEFAULT 0,
    signed_at TEXT,
    released INTEGER NOT NULL DEFAULT 0
);

-- yarncone-10 错染裁决：同一缸/批只允许选定一种权威结果（甲回退 / 乙扣留）
CREATE TABLE IF NOT EXISTS wrong_dye_cases (
    id INTEGER PRIMARY KEY,
    case_code TEXT UNIQUE NOT NULL,
    vat_code TEXT NOT NULL,
    lot_id INTEGER NOT NULL,
    expected_color TEXT NOT NULL,
    actual_color TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'reported',
    resolution TEXT,
    note TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT,
    confirmed_by TEXT,
    FOREIGN KEY (lot_id) REFERENCES yarn_lots(id)
);

-- 甲写法 · 正式回退账：与占用撤回、错色撤回同事务写入
CREATE TABLE IF NOT EXISTS wrong_dye_rollback_ledger (
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL,
    entry_code TEXT UNIQUE NOT NULL,
    vat_code TEXT NOT NULL,
    lot_id INTEGER NOT NULL,
    withdrawn_occupancy INTEGER NOT NULL DEFAULT 1,
    withdrawn_wrong_color INTEGER NOT NULL DEFAULT 1,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES wrong_dye_cases(id)
);

-- 乙写法 · 影子扣留簿：升正前唯一记录，正式染程栏零改
CREATE TABLE IF NOT EXISTS wrong_dye_shadow_book (
    id INTEGER PRIMARY KEY,
    shadow_code TEXT UNIQUE NOT NULL,
    case_id INTEGER NOT NULL,
    vat_code TEXT NOT NULL,
    lot_id INTEGER NOT NULL,
    actual_color TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'shadow',
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    promoted_at TEXT,
    promoted_by TEXT,
    FOREIGN KEY (case_id) REFERENCES wrong_dye_cases(id)
);

-- 乙写法 · 班长确认后原子升正的正式扣留簿
CREATE TABLE IF NOT EXISTS wrong_dye_detention_book (
    id INTEGER PRIMARY KEY,
    detention_code TEXT UNIQUE NOT NULL,
    case_id INTEGER NOT NULL,
    shadow_id INTEGER,
    vat_code TEXT NOT NULL,
    lot_id INTEGER NOT NULL,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES wrong_dye_cases(id)
);

CREATE INDEX IF NOT EXISTS idx_wd_cases_vat_lot ON wrong_dye_cases(vat_code, lot_id);
CREATE INDEX IF NOT EXISTS idx_wd_cases_status ON wrong_dye_cases(status);
CREATE INDEX IF NOT EXISTS idx_wd_rollback_case ON wrong_dye_rollback_ledger(case_id);
CREATE INDEX IF NOT EXISTS idx_wd_shadow_case ON wrong_dye_shadow_book(case_id);
CREATE INDEX IF NOT EXISTS idx_wd_detention_case ON wrong_dye_detention_book(case_id);
'''


def _connect(path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or db_path(), check_same_thread=False, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    # 并发回退/扣留争用写同一案底时，等待写锁而不是立刻 database is locked
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


@contextmanager
def session(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = _connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(path: Path | None = None) -> None:
    with session(path) as conn:
        conn.executescript(_SCHEMA)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}
