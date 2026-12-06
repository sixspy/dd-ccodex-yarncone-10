from backend.domain.dye_metrology import (
    evaporation_series,
    liquor_stability_index,
    outbound_readiness_score,
    twist_grade,
    vat_temp_at_minute,
)


def test_twist_grade_bands():
    assert twist_grade(600) == "偏低"
    assert twist_grade(720) == "标准"
    assert twist_grade(900) == "偏高"


def test_outbound_score_penalties():
    low = outbound_readiness_score(
        dye_closed=False,
        colorfast_pending=True,
        moisture_pct=8.2,
        sale_grade="sample",
    )
    assert low < 50


def test_vat_temp_curve():
    assert vat_temp_at_minute(0) == 25.0
    assert vat_temp_at_minute(60) >= 90.0


def test_evaporation_series_stable():
    series = evaporation_series(30)
    assert len(series) == 30
    assert liquor_stability_index(series) > 0.5