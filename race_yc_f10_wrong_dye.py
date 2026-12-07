#!/usr/bin/env python3
"""yarncone-10 争用复现脚本：并发双请求同时打「整缸回退（甲）」与「影子扣留（乙）」。

用法（在 /workspace 下）：
    .venv/bin/python race_yc_f10_wrong_dye.py
可选：
    --port 13611        指定端口（默认随机空闲端口）
    --db /tmp/race_f10.db  指定专用库（默认系统临时目录 race_yc_f10.db，每次重建）

判定口径（正确性择一）：
  * 两笔并发请求恰好一笔 2xx，另一笔 409；
  * wrong_dye_cases.resolution 只有一个值；
  * 正式回退账与影子扣留簿合计只有一条结果记录（不得叠记）。
满足则打印 RACE OK 并退出 0，否则打印 RACE VIOLATION 并退出 1。
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

TARGET_VAT = "VAT-A1"
TARGET_LOT_CODE = "YC-2604-07"
WRONG_COLOR = "青瓷色"


def free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def prepare_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    os.environ["YARNCONE_DB"] = str(db_path)
    from backend.db import init_db
    from backend.seed_loader import load_seed

    init_db()
    loaded = load_seed()
    print(f"[setup] 种子库 {db_path} 已重建：{loaded}")


def wait_ready(client, base_url: str) -> None:
    deadline = time.time() + 25
    last = ""
    while time.time() < deadline:
        try:
            r = client.post(
                f"{base_url}/api/auth/login",
                json={"username": "yarn01", "password": "yarn01"},
                timeout=10,
            )
            if r.status_code == 200:
                return
            last = f"login HTTP {r.status_code}: {r.text}"
        except Exception as exc:  # noqa: BLE001
            last = repr(exc)
        time.sleep(0.15)
    raise RuntimeError(f"服务器未就绪：{last}")


def db_counts(db_path: Path) -> dict[str, int]:
    import sqlite3

    conn = sqlite3.connect(db_path)
    try:
        out: dict[str, int] = {}
        for table in (
            "wrong_dye_cases",
            "wrong_dye_rollback_ledger",
            "wrong_dye_shadow_book",
            "wrong_dye_detention_book",
            "outbound_slips",
        ):
            out[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        row = conn.execute(
            "SELECT status, resolution FROM wrong_dye_cases WHERE vat_code=? ORDER BY id DESC LIMIT 1",
            (TARGET_VAT,),
        ).fetchone()
        out["_case_status"] = row[0] if row else None  # type: ignore[assignment]
        out["_resolution"] = row[1] if row else None  # type: ignore[assignment]
        occ = conn.execute(
            "SELECT occupied_lot_id FROM vat_registry WHERE vat_code=?", (TARGET_VAT,)
        ).fetchone()
        out["_vat_occupied_lot_id"] = occ[0] if occ else None  # type: ignore[assignment]
        return out
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="yarncone-10 错染回退/扣留并发争用复现")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument(
        "--db",
        default=str(Path(tempfile.gettempdir()) / "race_yc_f10.db"),
        help="专用库路径（默认系统临时目录，每次重建）",
    )
    args = parser.parse_args()

    port = args.port or free_port()
    db_path = Path(args.db)
    prepare_db(db_path)

    import httpx
    import uvicorn

    config = uvicorn.Config(
        "backend.main:app",
        host="127.0.0.1",
        port=port,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, name="race-uvicorn", daemon=True)
    server_thread.start()

    base_url = f"http://127.0.0.1:{port}"
    results: list[dict] = []
    try:
        with httpx.Client(base_url=base_url, timeout=25) as client:
            wait_ready(client, base_url)
            print(f"[setup] 服务已就绪 {base_url}（登录 yarn01）")

            lots = client.get("/api/cones", params={"search": TARGET_LOT_CODE}).json()["items"]
            lot = next((l for l in lots if l["lot_code"] == TARGET_LOT_CODE), None)
            if lot is None:
                raise RuntimeError(f"种子中找不到 {TARGET_LOT_CODE}")
            lot_id = lot["id"]
            print(f"[fixture] {TARGET_VAT} / {TARGET_LOT_CODE} lot_id={lot_id}，目标色={lot['color_name']}")

            rep = client.post(
                f"/api/vats/{TARGET_VAT}/wrong-dye/report",
                json={"lot_id": lot_id, "actual_color": WRONG_COLOR, "note": "缸沿滴色复现"},
            )
            print(f"[reproduce] 错色登记 HTTP {rep.status_code}: {rep.text}")
            rep.raise_for_status()

            barrier = threading.Barrier(2)

            def fire(channel: str, path: str) -> dict:
                barrier.wait()  # 两条请求尽量同一刻发出
                started = time.time()
                try:
                    r = client.post(path, json={"lot_id": lot_id})
                    try:
                        payload = r.json()
                    except Exception:  # noqa: BLE001
                        payload = r.text
                    return {
                        "channel": channel,
                        "path": path,
                        "status": r.status_code,
                        "ms": round((time.time() - started) * 1000),
                        "body": payload,
                    }
                except Exception as exc:  # noqa: BLE001
                    return {"channel": channel, "path": path, "status": "EXC", "error": repr(exc)}

            print("[race] 并发双请求：甲=整缸回退  vs  乙=影子扣留 …")
            with ThreadPoolExecutor(max_workers=2) as pool:
                f_jia = pool.submit(fire, "jia-rollback", f"/api/vats/{TARGET_VAT}/wrong-dye/rollback")
                f_yi = pool.submit(fire, "yi-shadow", f"/api/vats/{TARGET_VAT}/wrong-dye/shadow")
                results = [f_jia.result(), f_yi.result()]

            for r in results:
                body = r.get("body")
                body_s = json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body
                print(f"  -> {r['channel']:<12} HTTP {r['status']} ({r.get('ms', '?')}ms) {body_s[:220]}")

            state = client.get(f"/api/vats/{TARGET_VAT}/wrong-dye").json()
            print("[state] 页态单一结果：", json.dumps(state, ensure_ascii=False))

        counts = db_counts(db_path)
        print("[db] 账本计数：", json.dumps(counts, ensure_ascii=False))

        ok = [r for r in results if isinstance(r["status"], int) and 200 <= r["status"] < 300]
        conflict = [r for r in results if r["status"] == 409]
        single_resolution = counts.get("_resolution") in ("jia_rollback", "yi_detention")
        channel_records = counts.get("wrong_dye_rollback_ledger", 0) + counts.get(
            "wrong_dye_shadow_book", 0
        )

        problems = []
        if len(ok) != 1:
            problems.append(f"成功笔数应为 1，实际 {len(ok)}")
        if len(conflict) != 1:
            problems.append(f"409 冲突笔数应为 1，实际 {len(conflict)}")
        if not single_resolution:
            problems.append(f"案底 resolution 非单一选定值：{counts.get('_resolution')}")
        if channel_records != 1:
            problems.append(f"回退账+扣留簿结果记录合计应为 1，实际 {channel_records}（叠记）")

        if problems:
            print("\nRACE VIOLATION:")
            for p in problems:
                print("  -", p)
            return 1
        winner = ok[0]["channel"]
        print(f"\nRACE OK：{winner} 获胜，另一笔被互斥闸拒绝(409)；错色缸账上只留「{counts['_resolution']}」一种结果。")
        return 0
    finally:
        server.should_exit = True
        server_thread.join(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
