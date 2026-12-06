from backend.cones.catalog import export_catalog_rows, validate_lot_code


def test_lot_code_pattern():
    assert validate_lot_code("YC-2604-01")
    assert not validate_lot_code("BAD")


def test_export_catalog_nonempty():
    rows = export_catalog_rows(limit=10)
    assert rows
    assert "twist_grade" in rows[0]