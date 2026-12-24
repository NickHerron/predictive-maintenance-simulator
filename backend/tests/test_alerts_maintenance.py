def _open_alerts(client, tag=None):
    rows = client.get("/api/alerts", params={"status": "open"}).json()
    if tag:
        rows = [row for row in rows if row["tag"] == tag]
    return rows


def test_healthy_seed_does_not_flood_alerts(client):
    alerts = client.get("/api/alerts").json()
    inspect_or_stop = [
        row for row in alerts if row["severity"] in {"inspect", "stop"} and row["status"] != "cleared"
    ]
    assert inspect_or_stop == []
    assert len(alerts) <= 6


def test_fault_opens_explained_alert_without_duplicates(client):
    client.post(
        "/api/assets/C-310/faults",
        json={"mode": "bearing_wear", "severity": 1.5},
    )
    client.post("/api/sim/advance", json={"minutes": 80})
    first = _open_alerts(client, "C-310")
    assert first
    assert all(row["explanation"] for row in first)
    assert all(row["rule_id"] for row in first)
    client.post("/api/sim/advance", json={"minutes": 20})
    second = _open_alerts(client, "C-310")
    first_rules = sorted(row["rule_id"] for row in first)
    second_rules = sorted(row["rule_id"] for row in second)
    assert second_rules == first_rules or set(first_rules).issubset(set(second_rules))
    assert len(second) <= len(first) + 3


def test_acknowledge_inspect_alert_suggests_work(client):
    client.post(
        "/api/assets/P-204/faults",
        json={"mode": "pressure_drop", "severity": 1.6},
    )
    client.post("/api/sim/advance", json={"minutes": 90})
    alerts = [
        row
        for row in client.get("/api/alerts").json()
        if row["tag"] == "P-204" and row["severity"] in {"inspect", "stop"}
    ]
    assert alerts
    acknowledged = client.post(f"/api/alerts/{alerts[0]['id']}/acknowledge")
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"
    orders = client.get("/api/work-orders").json()
    assert any(order["tag"] == "P-204" for order in orders)


def test_complete_maintenance_writes_history_and_clears_alert(client):
    client.post(
        "/api/assets/F-422/faults",
        json={"mode": "vibration_spike", "severity": 1.5},
    )
    client.post("/api/sim/advance", json={"minutes": 50})
    created = client.post(
        "/api/work-orders",
        json={
            "tag": "F-422",
            "title": "Inspect fan bearings",
            "work_type": "inspection",
            "priority": "inspect",
            "notes": "Vibration rule fired",
        },
    )
    assert created.status_code == 200
    order_id = created.json()["id"]
    started = client.post(f"/api/work-orders/{order_id}/start")
    assert started.status_code == 200
    completed = client.post(
        f"/api/work-orders/{order_id}/complete",
        json={"findings": "Replaced fan bearing set", "clear_alerts": True, "clear_fault": True},
    )
    assert completed.status_code == 200
    history = client.get("/api/maintenance/history", params={"tag": "F-422"}).json()
    assert history
    assert history[0]["findings"] == "Replaced fan bearing set"
    asset = client.get("/api/assets/F-422").json()
    assert asset["hours_since_service"] == 0
    assert asset["active_fault"] is None
    remaining = [
        row
        for row in client.get("/api/alerts").json()
        if row["tag"] == "F-422" and row["status"] in {"open", "acknowledged"}
    ]
    assert remaining == []


def test_missing_work_order_and_alert_return_404(client):
    assert client.post("/api/alerts/9999/acknowledge").status_code == 404
    assert client.post("/api/work-orders/9999/start").status_code == 404
    missing_history = client.get("/api/maintenance/history", params={"tag": "Z-1"})
    assert missing_history.status_code == 404
