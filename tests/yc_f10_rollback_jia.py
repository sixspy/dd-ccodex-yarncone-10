"""yarncone-10 · 甲写法：错染整缸回退。

口径：整缸回退把「染程占用」与「错色」一并撤回，且放进同一个数据库事务；
中途失败则正式回退账零增，不得留下写了一半的正式占用。

本文件在实现前应 pytest 见红（backend.vats.wrong_dye 尚不存在 / 路由 404）。
"""
from __future__ import annotations

import pytest

import f10_support as sup
from backend.vats import wrong_dye as wd


@pytest.fixture
def env(tmp_path, monkeypatch):
    return sup.env_namespace(tmp_path, monkeypatch, name="jia")


def test_reproduce_wrong_color_still_in_vat_and_books(env):
    """先复现：YC-2604-07 的实际错色为青瓷色，仍留在 VAT-A1 缸里，同时错色账已出。"""
    rep = sup.report_case(env.client, env)

    assert rep["case_code"].startswith("WD-")
    assert rep["actual_color"] == sup.WRONG_COLOR

    # 错色仍留在缸里：正式缸占用与染程状态一律未动
    vat_api = env.client.get(f"/api/vats/{env.vat}").json()
    assert vat_api["occupied_lot_id"] == env.lot_id
    vat = sup.get_vat(env.vat)
    assert vat["occupied_lot_id"] == env.lot_id
    lot = sup.get_lot(env.lot_id)
    assert lot["status"] == "dyeing"
    assert lot["color_name"] == sup.EXPECTED_COLOR  # 批上目标色仍是深海苔

    # 又能出账：错色案底落账，时间线留痕
    case = wd.get_case_for_vat(env.vat, env.lot_id)
    assert case["actual_color"] == sup.WRONG_COLOR
    assert case["status"] == wd.STATUS_REPORTED
    assert sup.table_count("wrong_dye_cases") == 1
    assert "wrong_dye_report" in sup.timeline_kinds(env.lot_id)


def test_jia_rollback_atomic_and_leaves_only_jia_result(env):
    """甲路径成功：占用+错色同事务撤回，回退账一笔，乙簿全零，页态单一。"""
    sup.report_case(env)

    r = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/rollback",
        json={"lot_id": env.lot_id},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == wd.MODE_JIA
    assert body["ledger_code"].startswith("RB-")

    # 染程占用一并撤回：缸已倒空、批退回待排缸
    vat = sup.get_vat(env.vat)
    assert vat["occupied_lot_id"] is None
    assert vat["occupied_since"] is None
    lot = sup.get_lot(env.lot_id)
    assert lot["status"] == "queued"

    # 正式回退账恰好一笔，且「撤占用 / 撤错色」两个标记同账为 1
    assert sup.table_count("wrong_dye_rollback_ledger") == 1
    ledger = sup.fetch_one("SELECT * FROM wrong_dye_rollback_ledger")
    assert ledger["entry_code"] == body["ledger_code"]
    assert ledger["withdrawn_occupancy"] == 1
    assert ledger["withdrawn_wrong_color"] == 1
    assert ledger["lot_id"] == env.lot_id

    # 不得与扣留簿叠记
    assert sup.table_count("wrong_dye_shadow_book") == 0
    assert sup.table_count("wrong_dye_detention_book") == 0

    case = wd.get_case_for_vat(env.vat, env.lot_id)
    assert case["resolution"] == wd.MODE_JIA
    assert case["status"] == wd.STATUS_ROLLED_BACK

    # 染缸页读取的状态：回退完成灯亮、扣留灯灭（同一缸只像一种结果）
    state = env.client.get(f"/api/vats/{env.vat}/wrong-dye").json()
    assert state["rollback_done"] is True
    assert state["detention_lamp"] is False
    assert state["status"] == wd.STATUS_ROLLED_BACK

    items = env.client.get("/api/vats").json()["items"]
    tile = next(v for v in items if v["vat_code"] == env.vat)
    assert tile["wrong_dye"]["rollback_done"] is True
    assert tile["wrong_dye"]["detention_lamp"] is False

    assert "wrong_dye_rollback" in sup.timeline_kinds(env.lot_id)


@pytest.mark.parametrize("fault_after", ["claim", "ledger", "occupancy", "lot"])
def test_jia_failure_midway_zero_ledger_and_formal_occupation_remains(env, fault_after):
    """失败测甲：回退写到一半注入故障 → 事务整体回滚，正式回退账零增，正式占用仍留下。"""
    sup.report_case(env)

    with pytest.raises(wd.WrongDyeFault):
        wd.rollback_whole_vat(
            env.vat,
            env.lot_id,
            actor="故障注入员",
            fault_after=fault_after,
        )

    # 正式回退账零增（甲写法的硬口径）
    assert sup.table_count("wrong_dye_rollback_ledger") == 0
    # 没有半成品：缸的正式占用仍在，批仍是染色中
    vat = sup.get_vat(env.vat)
    assert vat["occupied_lot_id"] == env.lot_id
    assert sup.get_lot(env.lot_id)["status"] == "dyeing"
    # 案底回到未裁决，乙簿也没有任何记录
    case = wd.get_case_for_vat(env.vat, env.lot_id)
    assert case["status"] == wd.STATUS_REPORTED
    assert case["resolution"] is None
    assert sup.table_count("wrong_dye_shadow_book") == 0
    assert sup.table_count("wrong_dye_detention_book") == 0

    # 事务干净，故障排除后甲路径可一次成功
    r = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/rollback",
        json={"lot_id": env.lot_id},
    )
    assert r.status_code == 200, r.text
    assert sup.table_count("wrong_dye_rollback_ledger") == 1
    assert sup.get_vat(env.vat)["occupied_lot_id"] is None


def test_jia_rejected_after_yi_shadow_no_double_entry(env):
    """择一不混用：乙已走影子扣留后，甲回退必须 409，回退账不得补记。"""
    sup.report_case(env)
    r_shadow = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/shadow",
        json={"lot_id": env.lot_id, "note": "现场先扣下"},
    )
    assert r_shadow.status_code == 200, r_shadow.text

    r_rb = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/rollback",
        json={"lot_id": env.lot_id},
    )
    assert r_rb.status_code == 409
    assert sup.table_count("wrong_dye_rollback_ledger") == 0
    assert sup.table_count("wrong_dye_shadow_book") == 1
    assert sup.get_vat(env.vat)["occupied_lot_id"] == env.lot_id


def test_jia_rolled_back_lot_cannot_get_outbound_slip(env):
    """甲回退后批退回待排缸且染程未结案，出库签服务依旧拒签、不产生签。"""
    sup.report_case(env)
    r = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/rollback",
        json={"lot_id": env.lot_id},
    )
    assert r.status_code == 200, r.text

    sign = env.client.post("/api/outbound/sign", json={"lot_id": env.lot_id})
    assert sign.status_code == 400
    assert sup.table_count("outbound_slips") == 0
