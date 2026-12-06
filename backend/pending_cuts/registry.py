from __future__ import annotations

CUTS: dict[str, str] = {
    "moisture_over_limit_blocks_winding": "含水超标禁上络筒",
    "colorfast_sample_blocks_outbound": "色牢度样未回禁盖出库签",
    "bobbin_misalign_blocks_meters": "筒管未对位禁记络筒米数",
    "archived_lot_blocks_twist_edit": "纱批归档后禁改捻度点",
    "tension_empty_blocks_shift_estimate": "张力仪空读禁用班末估算顶替",
    "valve_feedback_blocks_dye_timer": "染缸阀反馈断禁开染程计时",
    "dual_creel_route_contention": "同筒架双路抢挂筒",
    "sample_yarn_marked_mass_sale": "试样纱被库页标成量产可售",
    "finished_missing_dual_stamp": "入成品缺染色加络筒双戳",
    "wrong_dye_rollback_or_shadow": "错染须整缸回退或影子扣留择一",
    "outbound_twist_prefill_before_print": "出库签未印前捻度栏禁预填",
    "lot_cross_vat_wrong_hang": "纱批号跨缸错挂致错源",
    "dual_request_vat_occupancy": "双请求抢染缸占用",
    "up_down_meters_same_transaction": "上筒米数与下筒米数须同笔对齐",
    "dye_open_blocks_outbound_release": "染程未结案禁放行出库",
}


def list_pending() -> list[dict[str, str]]:
    return [{"id": k, "label": v} for k, v in CUTS.items()]
