"""yarncone-10 错染裁决测试共享夹具辅助。

每个 f10 测试都拿到一份独立的临时库（种子同 fixtures/seed.json），
避免三个测试文件互相污染 VAT-A1 / YC-2604-07 的裁决状态。
"""
from __future__ import annotations

import socket
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx

TARGET_VAT = "VAT-A1"
TARGET_LOT_CODE = "YC-2604-07"
TARGET_LOT_ID_HINT = 2
EXPECTED_COLOR = "深海苔"
WRONG_COLOR = "青瓷色"
LOGIN = ("yarn01", "yarn01")


class ThreadedServer:
    """在后台线程里跑真实 uvicorn，供并发双请求测试使用。"""

    def __init__(self, port: int) -> None:
        import uvicorn

        self.port = port
        self.config = uvicorn.Config(
            "backend.main:app",
            host="127.0.0.1",
            port=port,
            log_level="error",
            lifespan="off",
        )
        self.server = uvicorn.Server(self.config)
        self.thread = threading.Thread(target=self.server.run, name="f10-uvicorn", daemon=True)
        self.client: httpx.Client | None = None

    def __enter__(self) -> "ThreadedServer":
        self.thread.start()
        self.client = httpx.Client(base_url=f"http://127.0.0.1:{self.port}", timeout=20)
        deadline = time.time() + 20
        last_exc: Exception | None = None
        while time.time() < deadline:
            try:
                r = self.client.post(
                    "/api/auth/login",
                    json={"username": LOGIN[0], "password": LOGIN[1]},
                )
                if r.status_code == 200:
                    return self
                last_exc = RuntimeError(f"login status {r.status_code}: {r.text}")
            except Exception as exc:  # noqa: BLE001 - 等服务器起来
                last_exc = exc
            time.sleep(0.1)
        raise RuntimeError(f"uvicorn on {self.port} did not become ready: {last_exc}")

    def __exit__(self, *exc: Any) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)
        if self.client is not None:
            self.client.close()


def free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def fresh_env(base_dir: Path, monkeypatch: Any, name: str = "f10") -> Path:
    """把 YARNCONE_DB 指到 base_dir/name.db 并灌入种子，返回库路径。"""
    db_path = Path(base_dir) / f"{name}.db"
    if db_path.exists():
        db_path.unlink()
    monkeypatch.setenv("YARNCONE_DB", str(db_path))
    from backend.db import init_db
    from backend.seed_loader import load_seed

    init_db()
    load_seed()
    return db_path


def make_client() -> Any:
    from fastapi.testclient import TestClient

    from backend.main import app

    client = TestClient(app)
    r = client.post("/api/auth/login", json={"username": LOGIN[0], "password": LOGIN[1]})
    assert r.status_code == 200, r.text
    return client


def env_namespace(tmp_path: Path, monkeypatch: Any, name: str = "f10") -> SimpleNamespace:
    db = fresh_env(tmp_path, monkeypatch, name=name)
    client = make_client()
    lot_id = target_lot_id()
    return SimpleNamespace(
        db=db,
        client=client,
        vat=TARGET_VAT,
        lot_code=TARGET_LOT_CODE,
        lot_id=lot_id,
        wrong_color=WRONG_COLOR,
        expected_color=EXPECTED_COLOR,
    )


def target_lot_id() -> int:
    from backend.cones.service import get_lot_by_code

    lot = get_lot_by_code(TARGET_LOT_CODE)
    assert lot is not None, "种子缺少 YC-2604-07"
    return int(lot["id"])


def get_lot(lot_id: int) -> dict[str, Any]:
    from backend.cones.service import get_lot

    lot = get_lot(lot_id)
    assert lot is not None
    return lot


def get_vat(vat_code: str) -> dict[str, Any]:
    from backend.vats.service import get_vat

    vat = get_vat(vat_code)
    assert vat is not None
    return vat


def table_count(table: str, where: str = "", params: tuple[Any, ...] = ()) -> int:
    from backend.db import session

    sql = f"SELECT COUNT(*) AS c FROM {table}"
    if where:
        sql += f" WHERE {where}"
    with session() as conn:
        row = conn.execute(sql, params).fetchone()
    return int(row["c"])


def fetch_one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any]:
    from backend.db import row_to_dict, session

    with session() as conn:
        row = conn.execute(sql, params).fetchone()
    assert row is not None, f"row not found: {sql} {params}"
    return dict(row_to_dict(row))


def timeline_kinds(lot_id: int) -> list[str]:
    from backend.cones.service import timeline_for_lot

    return [ev["event_kind"] for ev in timeline_for_lot(lot_id)]


def report_case(
    env_or_client: SimpleNamespace | Any,
    env: SimpleNamespace | None = None,
    actual_color: str = WRONG_COLOR,
) -> dict[str, Any]:
    """登记错色复现。支持 report_case(env) 与 report_case(client, env) 两种调用。"""
    if env is None:
        env = env_or_client
        client = env.client
    else:
        client = env_or_client
    r = client.post(
        f"/api/vats/{env.vat}/wrong-dye/report",
        json={"lot_id": env.lot_id, "actual_color": actual_color, "note": "缸沿滴色，复现错染"},
    )
    assert r.status_code == 200, r.text
    return r.json()
