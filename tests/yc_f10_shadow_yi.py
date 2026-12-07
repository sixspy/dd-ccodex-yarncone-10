"""yarncone-10 · 乙写法：错染影子扣留。

口径：错染扣留只走影子扣留簿；染程栏（缸占用 / 批状态）在升正前保持零改；
班长确认后在同一事务内原子升正为正式扣留态。

失败测乙盯住「染缸页扣留灯亮着，同时回退也显示完成」的双状态假绿：
页数据态必须只有一个权威结果。本文件实现前应 pytest 见红。
"""
from __future__ import annotations

import pytest

import f10_support as sup
from backend.db import session
from backend.vats import wrong_dye as wd


@pytest.fixture
def env(tmp_path, monkeypatch):
    return sup.env_namespace(tmp_path, monkeypatch, name="yi")


def test_yi_shadow_writes_shadow_book_and_zero_formal_change(env):
    """影子阶段：只落影子扣留簿，正式染程栏零改；页上扣留灯亮、回退未完成。"""
    sup.report_case(env)

    r = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/shadow",
        json={"lot_id": env.lot_id, "note": "现场争持，先影子扣留"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == wd.MODE_YI
    assert body["shadow_code"].startswith("SH-")

    # 影子扣留簿恰好一笔且仍为 shadow
    assert sup.table_count("wrong_dye_shadow_book") == 1
    shadow = sup.fetch_one("SELECT * FROM wrong_dye_shadow_book")
    assert shadow["shadow_code"] == body["shadow_code"]
    assert shadow["status"] == wd.SHADOW_PENDING
    assert shadow["actual_color"] == sup.WRONG_COLOR

    # 升正前染程栏保持零改：缸仍被 YC-2604-07 正式占用，批仍染色中
    vat = sup.get_vat(env.vat)
    assert vat["occupied_lot_id"] == env.lot_id
    assert vat["occupied_since"] is not None
    lot = sup.get_lot(env.lot_id)
    assert lot["status"] == "dyeing"
    assert lot["vat_code"] == env.vat
    assert lot["dye_case_closed"] == 0

    # 正式扣留簿与正式回退账都还没有记录
    assert sup.table_count("wrong_dye_detention_book") == 0
    assert sup.table_count("wrong_dye_rollback_ledger") == 0

    case = wd.get_case_for_vat(env.vat, env.lot_id)
    assert case["status"] == wd.STATUS_SHADOW
    assert case["resolution"] == wd.MODE_YI

    # 失败测乙核心断言：染缸页拿到的单一态 —— 扣留灯亮，回退绝不显示完成
    state = env.client.get(f"/api/vats/{env.vat}/wrong-dye").json()
    assert state["detention_lamp"] is True
    assert state["rollback_done"] is False
    assert state["status"] == wd.STATUS_SHADOW
    assert state["can_confirm"] is True
    assert state["can_rollback"] is False

    tile = next(
        v for v in env.client.get("/api/vats").json()["items"] if v["vat_code"] == env.vat
    )
    assert tile["wrong_dye"]["detention_lamp"] is True
    assert tile["wrong_dye"]["rollback_done"] is False

    # 前端染缸页确实按该单态渲染（防「后端对了、页面仍双灯」的假绿）
    vat_js = env.client.get("/assets/js/views/VatDeck.js").text
    assert "detention_lamp" in vat_js
    assert "rollback_done" in vat_js
    assert "wrong-dye/shadow" in vat_js or "shadowWrongDye" in vat_js


def test_yi_leader_confirm_atomically_promotes_to_formal_detention(env):
    """班长确认：影子簿原子升正为正式扣留态，错色缸原地扣住，仍不出回退结果。"""
    sup.report_case(env)
    shadow = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/shadow",
        json={"lot_id": env.lot_id},
    ).json()

    r = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/confirm",
        json={"shadow_code": shadow["shadow_code"]},
    )
    assert r.status_code == 200, r.text
    promoted = r.json()
    assert promoted["detention_code"].startswith("DT-")

    # 正式扣留簿一笔，影子记录转 promoted，案底升为 detained
    assert sup.table_count("wrong_dye_detention_book") == 1
    detention = sup.fetch_one("SELECT * FROM wrong_dye_detention_book")
    assert detention["detention_code"] == promoted["detention_code"]
    assert detention["vat_code"] == env.vat
    assert detention["lot_id"] == env.lot_id

    shadow_row = sup.fetch_one(
        "SELECT * FROM wrong_dye_shadow_book WHERE shadow_code=?",
        (shadow["shadow_code"],),
    )
    assert shadow_row["status"] == wd.SHADOW_PROMOTED
    assert shadow_row["promoted_by"] == "络筒一线"
    assert shadow_row["promoted_at"] is not None

    case = wd.get_case_for_vat(env.vat, env.lot_id)
    assert case["status"] == wd.STATUS_DETAINED
    assert case["resolution"] == wd.MODE_YI
    assert case["confirmed_by"] == "络筒一线"
    assert case["resolved_at"] is not None
    assert "wrong_dye_detain" in sup.timeline_kinds(env.lot_id)

    # 扣留是原地扣：错色仍在缸里、染程栏不做倒回
    assert sup.get_vat(env.vat)["occupied_lot_id"] == env.lot_id
    assert sup.get_lot(env.lot_id)["status"] == "dyeing"

    state = env.client.get(f"/api/vats/{env.vat}/wrong-dye").json()
    assert state["detention_lamp"] is True
    assert state["rollback_done"] is False
    assert state["status"] == wd.STATUS_DETAINED
    assert state["can_confirm"] is False

    # 升正幂等闸门：重复确认不得再开一笔正式扣留
    again = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/confirm",
        json={"shadow_code": shadow["shadow_code"]},
    )
    assert again.status_code == 409
    assert sup.table_count("wrong_dye_detention_book") == 1


@pytest.mark.parametrize("fault_after", ["promote_claim", "detention_insert", "shadow_update", "timeline"])
def test_yi_confirm_failure_leaves_shadow_unpromoted(env, fault_after):
    """升正中途故障：原子回滚，影子仍是 shadow，正式扣留簿零增。"""
    sup.report_case(env)
    shadow = wd.create_shadow_detention(env.vat, env.lot_id, actor="乙班-扣留")

    with pytest.raises(wd.WrongDyeFault):
        wd.confirm_shadow_detention(
            shadow_code=shadow["shadow_code"],
            actor="班长",
            fault_after=fault_after,
        )

    assert sup.table_count("wrong_dye_detention_book") == 0
    row = sup.fetch_one(
        "SELECT * FROM wrong_dye_shadow_book WHERE shadow_code=?",
        (shadow["shadow_code"],),
    )
    assert row["status"] == wd.SHADOW_PENDING
    case = wd.get_case_for_vat(env.vat, env.lot_id)
    assert case["status"] == wd.STATUS_SHADOW

    # 重试升正成功
    ok = wd.confirm_shadow_detention(shadow_code=shadow["shadow_code"], actor="班长")
    assert ok["detention_code"].startswith("DT-")
    assert sup.table_count("wrong_dye_detention_book") == 1


def test_yi_rollback_after_shadow_is_conflict_even_after_promotion(env):
    """升正后更不能混用甲路径：回退请求 409，账上永远只有乙这一种结果。"""
    sup.report_case(env)
    shadow = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/shadow", json={"lot_id": env.lot_id}
    ).json()
    env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/confirm", json={"shadow_code": shadow["shadow_code"]}
    )

    r = env.client.post(
        f"/api/vats/{env.vat}/wrong-dye/rollback", json={"lot_id": env.lot_id}
    )
    assert r.status_code == 409
    assert sup.table_count("wrong_dye_rollback_ledger") == 0
    assert sup.table_count("wrong_dye_detention_book") == 1


@pytest.mark.parametrize("phase", ["shadow", "detained"])
def test_outbound_sign_service_still_blocks_wrong_dye(env, phase):
    """出库签服务硬闸：影子/正式扣留态下，即便染程已结案，也开不出出库签。"""
    sup.report_case(env)
    if phase == "shadow":
        r = env.client.post(
            f"/api/vats/{env.vat}/wrong-dye/shadow", json={"lot_id": env.lot_id}
        )
        assert r.status_code == 200, r.text
    else:
        sh = env.client.post(
            f"/api/vats/{env.vat}/wrong-dye/shadow", json={"lot_id": env.lot_id}
        ).json()
        cr = env.client.post(
            f"/api/vats/{env.vat}/wrong-dye/confirm", json={"shadow_code": sh["shadow_code"]}
        )
        assert cr.status_code == 200, cr.text

    # 人为把其余出库闸门全部放行（染程结案、状态推进），错染闸仍须拦住
    with session() as conn:
        conn.execute(
            "UPDATE yarn_lots SET dye_case_closed=1, status='dyed' WHERE id=?",
            (env.lot_id,),
        )

    sign = env.client.post("/api/outbound/sign", json={"lot_id": env.lot_id})
    assert sign.status_code == 400
    assert "错染" in sign.json()["detail"]
    assert sup.table_count("outbound_slips") == 0

    # 出库页数据源能看到这笔单一扣留案件，且出库页脚本含拦截展示
    cases = env.client.get("/api/vats/wrong-dye/cases").json()["items"]
    assert len(cases) == 1
    assert cases[0]["resolution"] == wd.MODE_YI
    out_js = env.client.get("/assets/js/views/OutboundDesk.js").text
    assert "listWrongDyeCases" in out_js
    assert "错染" in out_js
