from datetime import datetime, timedelta, timezone


def test_meta_labels_simulated_data(client):
    response = client.get("/api/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["simulated"] is True
    assert "not measurements" in body["disclaimer"]


def test_asset_register_lists_catalog(client):
    response = client.get("/api/assets")
    assert response.status_code == 200
    tags = [row["tag"] for row in response.json()]
    assert tags == ["C-310", "F-422", "G-507", "M-118", "P-101", "P-204"]


def test_missing_asset_returns_404(client):
    response = client.get("/api/assets/Z-999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_history_and_trends_for_asset(client):
    readings = client.get("/api/assets/P-101/readings", params={"limit": 30})
    assert readings.status_code == 200
    rows = readings.json()
    assert len(rows) == 30
    assert rows[0]["ts"] < rows[-1]["ts"]
    assert {"temperature_c", "vibration_mm_s", "pressure_bar"} <= set(rows[0])

    trends = client.get("/api/assets/P-101/trends", params={"window_minutes": 60})
    assert trends.status_code == 200
    body = trends.json()
    assert body["sample_count"] == 60
    assert body["channels"]["temperature_c"]["unit"] == "°C"
    assert body["channels"]["vibration_mm_s"]["rolling_std"] >= 0


def test_invalid_time_range_rejected(client):
    start = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    end = start - timedelta(hours=2)
    response = client.get(
        "/api/assets/P-101/readings",
        params={"from": start.isoformat(), "to": end.isoformat()},
    )
    assert response.status_code == 400


def test_empty_range_returns_empty_list(client):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    end = datetime(2025, 1, 2, tzinfo=timezone.utc)
    response = client.get(
        "/api/assets/P-101/readings",
        params={"from": start.isoformat(), "to": end.isoformat()},
    )
    assert response.status_code == 200
    assert response.json() == []


def test_fault_injection_appears_after_advance(client):
    injected = client.post(
        "/api/assets/G-507/faults",
        json={"mode": "bearing_wear", "severity": 1.4},
    )
    assert injected.status_code == 200
    before = client.get("/api/assets/G-507/readings", params={"limit": 1}).json()[-1]
    assert before["fault_mode"] == "none"

    advanced = client.post("/api/sim/advance", json={"minutes": 20})
    assert advanced.status_code == 200
    after = client.get("/api/assets/G-507/readings", params={"limit": 1}).json()[-1]
    assert after["fault_mode"] == "bearing_wear"
    assert after["vibration_mm_s"] > before["vibration_mm_s"]


def test_invalid_fault_payload_rejected(client):
    response = client.post(
        "/api/assets/P-101/faults",
        json={"mode": "thermal_drift", "severity": 12},
    )
    assert response.status_code == 422
