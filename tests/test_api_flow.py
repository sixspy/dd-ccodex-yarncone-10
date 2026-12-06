from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def _login() -> None:
    r = client.post("/api/auth/login", json={"username": "yarn01", "password": "yarn01"})
    assert r.status_code == 200


def test_login_and_list_cones():
    _login()
    r = client.get("/api/cones")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) >= 3


def test_cone_detail_and_timeline():
    _login()
    r = client.get("/api/cones")
    lot_id = r.json()["items"][0]["id"]
    d = client.get(f"/api/cones/{lot_id}")
    assert d.status_code == 200
    assert "lot" in d.json()
    t = client.get(f"/api/cones/{lot_id}/timeline")
    assert t.status_code == 200
    assert len(t.json()["events"]) >= 1


def test_vat_start_requires_valve():
    _login()
    lots = client.get("/api/cones").json()["items"]
    queued = next((l for l in lots if l["status"] == "queued"), lots[0])
    bad = client.post("/api/vats/VAT-C3/start", json={"lot_id": queued["id"]})
    assert bad.status_code == 400


def test_outbound_blocks_open_dye():
    _login()
    lots = client.get("/api/cones").json()["items"]
    dyeing = next(l for l in lots if l["lot_code"] == "YC-2604-07")
    r = client.post("/api/outbound/sign", json={"lot_id": dyeing["id"]})
    assert r.status_code == 400


def test_pending_cuts_count():
    _login()
    r = client.get("/api/pending-cuts")
    assert r.status_code == 200
    assert len(r.json()["items"]) == 15


def test_moisture_blocks_winding():
    _login()
    lots = client.get("/api/cones").json()["items"]
    moist = next(l for l in lots if l["lot_code"] == "YC-2604-12")
    r = client.post(
        f"/api/cones/{moist['id']}/meters",
        json={"upper_meters": 1000, "lower_meters": 1000, "bobbin_aligned": True},
    )
    assert r.status_code == 400