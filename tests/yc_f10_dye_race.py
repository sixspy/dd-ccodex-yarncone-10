"""yarncone-10 · 争用失败测：一人回退（甲）一人扣留（乙）并发打同一缸。

口径：正确性择一——并发双请求不得两笔皆成、不得回退账与扣留簿叠记；
必须恰好一笔成功、另一笔 409/Conflict，错色缸账上只留选定的那一种结果。

本文件实现前应 pytest 见红。真实 HTTP 并发脚本见仓库根 race_yc_f10_wrong_dye.py。
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import f10_support as sup
from backend.vats import wrong_dye as wd


@pytest.fixture
def env(tmp_path, monkeypatch):
    return sup.env_namespace(tmp_path, monkeypatch, name="race")


def _assert_single_outcome(env: sup.SimpleNamespace) -> dict:
    case = wd.get_case_for_vat(env.vat, env.lot_id)
    assert case is not None
    rb = sup.table_count("wrong_dye_rollback_ledger")
    sh = sup.table_count("wrong_dye_shadow_book")
    dt = sup.table_count("wrong_dye_detention_book")
    # 择一守恒：两个渠道合计至多一条结果记录
    assert rb + sh == 1, {"rb": rb, "sh": sh, "dt": dt, "case": case}
    assert dt == 0  # 争用阶段无人班长确认
    if case["resolution"] == wd.MODE_JIA:
        assert case["status"] == wd.STATUS_ROLLED_BACK
        assert rb == 1 and sh == 0
        assert sup.get_vat(env.vat)["occupied_lot_id"] is None
        assert sup.get_lot(env.lot_id)["status"] == "queued"
    else:
        assert case["resolution"] == wd.MODE_YI
        assert case["status"] == wd.STATUS_SHADOW
        assert sh == 1 and rb == 0
        assert sup.get_vat(env.vat)["occupied_lot_id"] == env.lot_id
        assert sup.get_lot(env.lot_id)["status"] == "dyeing"
    state = wd.page_state_for_vat(env.vat)
    assert state["rollback_done"] == (case["resolution"] == wd.MODE_JIA)
    assert state["detention_lamp"] == (case["resolution"] == wd.MODE_YI)
    return case


def test_concurrent_service_calls_exactly_one_wins(env):
    """线程级并发：Barrier 对齐后同时调甲回退与乙影子扣留。"""
    wd.report_wrong_dye(env.vat, env.lot_id, env.wrong_color, actor="复现")

    barrier = threading.Barrier(2)
    outcomes: dict[str, tuple] = {}

    def do_rollback() -> None:
        barrier.wait()
        try:
            outcomes["rollback"] = (
                "ok",
                wd.rollback_whole_vat(env.vat, env.lot_id, actor="甲班-回退员"),
            )
        except Exception as exc:  # noqa: BLE001
            outcomes["rollback"] = ("err", type(exc).__name__, str(exc))

    def do_shadow() -> None:
        barrier.wait()
        try:
            outcomes["shadow"] = (
                "ok",
                wd.create_shadow_detention(env.vat, env.lot_id, actor="乙班-扣留员"),
            )
        except Exception as exc:  # noqa: BLE001
            outcomes["shadow"] = ("err", type(exc).__name__, str(exc))

    t1 = threading.Thread(target=do_rollback, name="race-jia")
    t2 = threading.Thread(target=do_shadow, name="race-yi")
    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)
    assert not t1.is_alive() and not t2.is_alive(), "并发线程超时"

    assert set(outcomes) == {"rollback", "shadow"}, outcomes
    winners = [name for name, out in outcomes.items() if out[0] == "ok"]
    losers = [name for name, out in outcomes.items() if out[0] == "err"]
    assert len(winners) == 1, f"必须恰好一笔成功，实际 {outcomes}"
    assert len(losers) == 1, f"败者必须被互斥闸拦下，实际 {outcomes}"
    loser_name = losers[0]
    assert outcomes[loser_name][1] == "WrongDyeConflict", outcomes

    _assert_single_outcome(env)


def test_concurrent_http_requests_rollback_and_shadow_single_winner(env):
    """真实 HTTP 并发双请求（后台 uvicorn + 线程池），与 race_yc_f10_wrong_dye.py 同构。"""
    sup.report_case(env.client, env)

    port = sup.free_port()
    with sup.ThreadedServer(port) as server:
        assert server.client is not None
        barrier = threading.Barrier(2)
        results: list[tuple[str, int | str, dict | str]] = []
        lock = threading.Lock()

        def fire(channel: str, path: str) -> None:
            barrier.wait()
            try:
                r = server.client.post(
                    path, json={"lot_id": env.lot_id}, timeout=20
                )
                try:
                    payload = r.json()
                except Exception:  # noqa: BLE001
                    payload = r.text
                with lock:
                    results.append((channel, r.status_code, payload))
            except Exception as exc:  # noqa: BLE001
                with lock:
                    results.append((channel, "EXC", repr(exc)))

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_jia = pool.submit(
                fire, "jia", f"/api/vats/{env.vat}/wrong-dye/rollback"
            )
            f_yi = pool.submit(
                fire, "yi", f"/api/vats/{env.vat}/wrong-dye/shadow"
            )
            f_jia.result(timeout=40)
            f_yi.result(timeout=40)

    assert len(results) == 2, results
    ok = [r for r in results if isinstance(r[1], int) and 200 <= r[1] < 300]
    conflict = [r for r in results if r[1] == 409]
    assert len(ok) == 1, f"并发下必须恰好一笔 2xx：{results}"
    assert len(conflict) == 1, f"败者必须收到 409：{results}"
    channels = {r[0] for r in ok}
    assert channels == {"jia"} or channels == {"yi"}
    _assert_single_outcome(env)


def test_http_cross_channel_after_resolution_is_conflict(env):
    """串行补刀：甲先成则乙 409；（另一库）乙先成则甲 409。"""
    sup.report_case(env.client, env)
    r1 = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/rollback", json={"lot_id": env.lot_id}
    )
    assert r1.status_code == 200, r1.text
    r2 = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/shadow", json={"lot_id": env.lot_id}
    )
    assert r2.status_code == 409
    _assert_single_outcome(env)


def test_http_shadow_first_then_rollback_conflict(tmp_path, monkeypatch):
    env2 = sup.env_namespace(tmp_path, monkeypatch, name="race-rev")
    sup.report_case(env2.client, env2)
    r1 = env2.client.post(
        f"/api/vats/{env2.vat}/wrong-dye/shadow", json={"lot_id": env2.lot_id}
    )
    assert r1.status_code == 200, r1.text
    r2 = env2.client.post(
        f"/api/vats/{env2.vat}/wrong-dye/rollback", json={"lot_id": env2.lot_id}
    )
    assert r2.status_code == 409
    case = wd.get_case_for_vat(env2.vat, env2.lot_id)
    assert case["resolution"] == wd.MODE_YI
    assert sup.table_count("wrong_dye_rollback_ledger") == 0
    assert sup.table_count("wrong_dye_shadow_book") == 1
