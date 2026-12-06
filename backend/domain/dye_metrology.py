"""染程与络筒计量公式库 — 供班次看板与健康快照调用。"""
from __future__ import annotations

import math
from typing import Iterable, Sequence


def moisture_correction_factor(moisture_pct: float, target_pct: float = 6.5) -> float:
    """含水偏离目标时的长度修正系数（仅展示，不写库）。"""
    if moisture_pct <= 0:
        return 1.0
    delta = moisture_pct - target_pct
    return max(0.85, min(1.12, 1.0 - delta * 0.018))


def twist_energy_index(twist_cpm: float, tex: float = 18.0) -> float:
    """捻度能量指数，用于热点批排序权重。"""
    base = twist_cpm / max(tex, 1.0)
    return round(base * math.log1p(twist_cpm / 100.0), 3)


def vat_utilization_pct(occupied_kg: float, capacity_kg: float) -> float:
    if capacity_kg <= 0:
        return 0.0
    return round(min(100.0, occupied_kg / capacity_kg * 100.0), 1)


def tension_band_ok(readings: Sequence[float], low: float = 3.2, high: float = 5.1) -> bool:
    if not readings:
        return False
    return all(low <= r <= high for r in readings)


def timeline_density(events: int, hours_span: float) -> float:
    if hours_span <= 0:
        return float(events)
    return round(events / hours_span, 2)


def color_delta_estimate(lab_a: float, lab_b: float, target_a: float, target_b: float) -> float:
    return round(math.sqrt((lab_a - target_a) ** 2 + (lab_b - target_b) ** 2), 2)


def creel_route_signature(creel_id: str, side: str) -> str:
    return f"{creel_id}:{side}".upper()


def batch_heat_loss_celsius(start_c: float, ambient_c: float, minutes: float) -> float:
    """简易散热曲线，用于染缸控制台预估。"""
    k = 0.012
    return round(start_c - (start_c - ambient_c) * (1 - math.exp(-k * minutes)), 1)


def upper_lower_skew_pct(upper: float | None, lower: float | None) -> float | None:
    if upper is None or lower is None or upper <= 0:
        return None
    return round(abs(upper - lower) / upper * 100.0, 2)


def outbound_readiness_score(
    *,
    dye_closed: bool,
    colorfast_pending: bool,
    moisture_pct: float,
    sale_grade: str,
) -> int:
    score = 100
    if not dye_closed:
        score -= 40
    if colorfast_pending:
        score -= 25
    if moisture_pct > 7.5:
        score -= 15
    if sale_grade == "sample":
        score -= 30
    return max(0, score)


def summarize_readings(readings: Iterable[float]) -> dict[str, float | None]:
    vals = list(readings)
    if not vals:
        return {"min": None, "max": None, "avg": None, "spread": None}
    mn = min(vals)
    mx = max(vals)
    avg = sum(vals) / len(vals)
    return {"min": mn, "max": mx, "avg": round(avg, 3), "spread": round(mx - mn, 3)}


def stage_progress_pct(stage_index: int, total_stages: int = 6) -> int:
    if total_stages <= 0:
        return 0
    return int(min(100, max(0, round(stage_index / total_stages * 100))))


def dye_liquor_ratio(lot_kg: float, liquor_l: float) -> float:
    if lot_kg <= 0:
        return 0.0
    return round(liquor_l / lot_kg, 2)


# --- expanded reference tables (lookup helpers for UI digest) ---

FIBER_ABSORBENCY: dict[str, float] = {
    "棉": 1.12,
    "粘胶": 1.08,
    "涤纶": 0.92,
    "莫代尔": 1.05,
    "亚麻": 0.98,
}


def fiber_absorbency_for_blend(blend: str) -> float:
    for key, val in FIBER_ABSORBENCY.items():
        if key in blend:
            return val
    return 1.0


def estimate_dry_mass_wet_kg(wet_kg: float, moisture_pct: float) -> float:
    return round(wet_kg * (1 - moisture_pct / 100.0), 3)


VAT_HEAT_PROFILE: list[tuple[int, float]] = [
    (0, 25.0),
    (15, 40.0),
    (30, 60.0),
    (45, 80.0),
    (60, 98.0),
    (75, 98.0),
    (90, 85.0),
]


def vat_temp_at_minute(minute: int) -> float:
    last = VAT_HEAT_PROFILE[0][1]
    for m, t in VAT_HEAT_PROFILE:
        if minute >= m:
            last = t
        else:
            break
    return last


TWIST_GRADE_BANDS: list[tuple[str, float, float]] = [
    ("偏低", 0.0, 650.0),
    ("标准", 650.0, 850.0),
    ("偏高", 850.0, 1200.0),
]


def twist_grade(cpm: float) -> str:
    for name, lo, hi in TWIST_GRADE_BANDS:
        if lo <= cpm < hi:
            return name
    return "偏高"


COLOR_NAME_HUE: dict[str, int] = {
    "青瓷色": 168,
    "深海苔": 155,
    "雾纱米": 42,
    "试样珊瑚": 12,
    "旧批藏青": 220,
}


def hue_for_color(name: str) -> int:
    return COLOR_NAME_HUE.get(name, 160)


def complementary_teal_accent(hue: int) -> str:
    """与主题青绿协调的前端占位色（#RRGGBB）。"""
    comp = (hue + 150) % 360
    # 简化 HSL→RGB
    h = comp / 360.0
    s, l = 0.45, 0.42
    def hue2rgb(p, q, t):
        if t < 0:
            t += 1
        if t > 1:
            t -= 1
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * (2 / 3 - t) * 6
        return p

    if s == 0:
        r = g = b = l
    else:
        q = l * (1 + s) if l < 0.5 else l + s - l * s
        p = 2 * l - q
        r = hue2rgb(p, q, h + 1 / 3)
        g = hue2rgb(p, q, h)
        b = hue2rgb(p, q, h - 1 / 3)
    return "#{:02x}{:02x}{:02x}".format(int(r * 255), int(g * 255), int(b * 255))


def lot_risk_weight(
    moisture_pct: float,
    colorfast_pending: bool,
    dye_case_closed: bool,
    tension_spread: float | None,
) -> float:
    w = moisture_pct * 2.0
    if colorfast_pending:
        w += 12.0
    if not dye_case_closed:
        w += 8.0
    if tension_spread is not None and tension_spread > 0.8:
        w += tension_spread * 5
    return round(w, 2)


SHIFT_KEYWORDS: tuple[str, ...] = (
    "早班",
    "中班",
    "晚班",
    "交接",
    "复检",
    "回潮",
    "并批",
    "换筒",
    "跟色",
    "放缸",
)


def shift_note_valid(text: str) -> bool:
    return any(k in text for k in SHIFT_KEYWORDS) and len(text) >= 4


def format_meters_pair(upper: float | None, lower: float | None) -> str:
    if upper is None and lower is None:
        return "未记账"
    u = f"{upper:.0f}" if upper is not None else "—"
    l = f"{lower:.0f}" if lower is not None else "—"
    return f"上 {u} m / 下 {l} m"


def build_hotspot_blurb(
    lot_code: str,
    color_name: str,
    blockers: list[str],
    risk: float,
) -> str:
    parts = [f"{lot_code}（{color_name}）"]
    if blockers:
        parts.append("阻塞：" + "、".join(blockers))
    parts.append(f"风险权重 {risk}")
    return " · ".join(parts)


# Numeric expansion: per-minute evaporation model (display-only series)

def evaporation_series(minutes: int = 120, start_liquor_l: float = 4200.0) -> list[float]:
    out: list[float] = []
    vol = start_liquor_l
    for m in range(minutes):
        rate = 0.00085 * (1 + 0.01 * vat_temp_at_minute(m) / 10.0)
        vol *= 1 - rate
        out.append(round(vol, 1))
    return out


def peak_temp_minute() -> int:
    best_m, best_t = 0, 0.0
    for m, t in VAT_HEAT_PROFILE:
        if t >= best_t:
            best_t = t
            best_m = m
    return best_m


def liquor_stability_index(series: Sequence[float]) -> float:
    if len(series) < 2:
        return 1.0
    deltas = [abs(series[i] - series[i - 1]) for i in range(1, len(series))]
    avg = sum(deltas) / len(deltas)
    return round(max(0.0, 1.0 - avg / 50.0), 3)


def cone_density_g_per_cm3(mass_g: float, volume_cm3: float) -> float:
    if volume_cm3 <= 0:
        return 0.0
    return round(mass_g / volume_cm3, 3)


PACKAGE_CODES: dict[str, str] = {
    "queued": "Q",
    "dyeing": "D",
    "dyed": "Y",
    "wound": "W",
    "finished": "F",
    "shipped": "S",
}


def package_code_for_status(status: str) -> str:
    return PACKAGE_CODES.get(status, "?")


def merge_blockers(*groups: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for g in groups:
        for item in g:
            if item not in seen:
                seen.add(item)
                out.append(item)
    return out


def health_color_token(score: int) -> str:
    if score >= 80:
        return "teal-ok"
    if score >= 50:
        return "teal-warn"
    return "teal-danger"


def extrapolate_shift_end_tension(readings: Sequence[float], minutes_left: float) -> float | None:
    if not readings or minutes_left <= 0:
        return None
    avg = sum(readings) / len(readings)
    drift = (readings[-1] - readings[0]) / max(len(readings) - 1, 1)
    return round(avg + drift * minutes_left / 15.0, 3)