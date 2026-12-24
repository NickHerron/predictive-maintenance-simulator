import numpy as np

from app.analysis.condition import assess_condition
from app.analysis.detectors import score_window
from app.analysis.features import baseline_from_series, fit_load_baseline
from app.analysis.health import health_score
from app.simulator.engine import SensorSimulator
from app.simulator.faults import FaultInjection, FaultMode


def _rows_as_namespace(readings):
    return readings


def _baseline_from_healthy(tag: str, seed: int = 42):
    healthy = SensorSimulator(seed=seed).history(tag, 180)
    load = [row.load_pct for row in healthy]
    baseline = {
        channel: fit_load_baseline([getattr(row, channel) for row in healthy], load)
        for channel in ("temperature_c", "vibration_mm_s", "pressure_bar")
    }
    baseline["load_pct"] = baseline_from_series(load)
    return baseline


def _window_from(readings):
    tail = readings[-30:]
    return {
        "temperature_c": [row.temperature_c for row in tail],
        "vibration_mm_s": [row.vibration_mm_s for row in tail],
        "pressure_bar": [row.pressure_bar for row in tail],
        "load_pct": [row.load_pct for row in tail],
    }


def test_healthy_window_stays_quiet():
    baseline = _baseline_from_healthy("P-101", seed=42)
    readings = SensorSimulator(seed=42).history("P-101", 240)
    score = score_window(_window_from(readings), baseline)
    inspect_or_stop = [
        hit for hit in score["hits"] if hit["severity"] in {"inspect", "stop"}
    ]
    assert inspect_or_stop == []


def test_thermal_drift_fires_temperature_rule():
    baseline = _baseline_from_healthy("C-310", seed=21)
    readings = SensorSimulator(seed=21).history(
        "C-310",
        240,
        FaultInjection(mode=FaultMode.THERMAL_DRIFT, onset_minute=80, severity=1.3),
    )
    score = score_window(_window_from(readings), baseline)
    signals = {hit["signal"] for hit in score["hits"]}
    rules = {hit["rule_id"] for hit in score["hits"]}
    assert "temperature_c" in signals or "multivariate_thermal_unexplained" in rules
    assert score["severity"] in {"watch", "inspect", "stop"}


def test_vibration_spike_fires():
    baseline = _baseline_from_healthy("F-422", seed=9)
    readings = SensorSimulator(seed=9).history(
        "F-422",
        220,
        FaultInjection(mode=FaultMode.VIBRATION_SPIKE, onset_minute=70, severity=1.4),
    )
    # Score a window that contains a spike cluster.
    spike_end = 70 + 17 * 6
    window_rows = readings[spike_end - 30 : spike_end]
    score = score_window(_window_from(window_rows + readings[spike_end:spike_end]), baseline)
    # The helper uses last 30 of the provided list; pass the spike window directly.
    score = score_window(
        {
            "temperature_c": [row.temperature_c for row in window_rows],
            "vibration_mm_s": [row.vibration_mm_s for row in window_rows],
            "pressure_bar": [row.pressure_bar for row in window_rows],
            "load_pct": [row.load_pct for row in window_rows],
        },
        baseline,
    )
    assert any(hit["signal"].startswith("vibration") for hit in score["hits"])


def test_variance_increase_fires():
    baseline = _baseline_from_healthy("P-204", seed=4)
    readings = SensorSimulator(seed=4).history(
        "P-204",
        240,
        FaultInjection(mode=FaultMode.VARIANCE_INCREASE, onset_minute=60, severity=1.2),
    )
    score = score_window(_window_from(readings), baseline)
    assert any(
        hit["rule_id"] == "rolling_variance_vibration" or "vibration" in hit["signal"]
        for hit in score["hits"]
    )


def test_bearing_wear_lowers_health_as_fault_worsens():
    baseline = _baseline_from_healthy("G-507", seed=15)
    early = SensorSimulator(seed=15).history(
        "G-507",
        130,
        FaultInjection(mode=FaultMode.BEARING_WEAR, onset_minute=80, severity=1.0),
    )
    late = SensorSimulator(seed=15).history(
        "G-507",
        220,
        FaultInjection(mode=FaultMode.BEARING_WEAR, onset_minute=80, severity=1.0),
    )
    early_score = assess_condition(early, baseline, 200.0, 2200.0)
    late_score = assess_condition(late, baseline, 202.0, 2200.0)
    assert 0 <= early_score["health"]["health"] <= 100
    assert 0 <= late_score["health"]["health"] <= 100
    assert late_score["health"]["health"] < early_score["health"]["health"]
    assert (
        late_score["failure_probability"]["probability"]
        > early_score["failure_probability"]["probability"]
    )
    assert late_score["failure_probability"]["not_a_real_world_prediction"] is True


def test_health_formula_components_sum_direction():
    features = {
        "temperature_c": {"robust_z": 0.2, "ewma_z": 0.1, "std_ratio": 1.0},
        "vibration_mm_s": {"robust_z": 0.1, "ewma_z": 0.0, "std_ratio": 1.0},
        "pressure_bar": {"robust_z": -0.2, "ewma_z": -0.1, "std_ratio": 1.0},
    }
    healthy = health_score(features, [], 100.0, 2000.0)
    degraded_features = {
        "temperature_c": {"robust_z": 4.5, "ewma_z": 3.8, "std_ratio": 1.1},
        "vibration_mm_s": {"robust_z": 5.2, "ewma_z": 4.1, "std_ratio": 2.6},
        "pressure_bar": {"robust_z": -0.4, "ewma_z": 0.2, "std_ratio": 1.0},
    }
    degraded = health_score(
        degraded_features,
        [
            {
                "rule_id": "multivariate_bearing_wear",
                "severity": "inspect",
                "signal": "vibration_mm_s+temperature_c",
            }
        ],
        100.0,
        2000.0,
    )
    assert healthy["health"] > 85
    assert degraded["health"] < healthy["health"]
    assert degraded["health"] <= 70
    assert "P_signal" in healthy["formula"]


def test_condition_api_returns_formula_and_limits(client):
    response = client.get("/api/assets/P-101/condition")
    assert response.status_code == 200
    body = response.json()
    assert body["simulated"] is True
    assert 0 <= body["health"]["health"] <= 100
    assert "formula" in body["health"]
    assert body["failure_probability"]["not_a_real_world_prediction"] is True
    assert body["failure_probability"]["assumptions"]
    missing = client.get("/api/assets/NO-ASSET/condition")
    assert missing.status_code == 404


def test_injected_fault_changes_condition_after_advance(client):
    before = client.get("/api/assets/M-118/condition").json()
    client.post(
        "/api/assets/M-118/faults",
        json={"mode": "thermal_drift", "severity": 1.6},
    )
    client.post("/api/sim/advance", json={"minutes": 90})
    after = client.get("/api/assets/M-118/condition").json()
    assert after["health"]["health"] < before["health"]["health"]
    assert after["hits"]
    assert any("temperature" in hit["signal"] or "thermal" in hit["rule_id"] for hit in after["hits"])
