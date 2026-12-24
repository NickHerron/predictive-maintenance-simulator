"""Documented equipment health score.

Health is a 0-100 index computed from detector features. It is a teaching
score for the simulator, not a certified remaining-life estimate.
"""

from __future__ import annotations

from .features import SENSOR_CHANNELS

FORMULA = (
    "H = clip(100 - P_signal - P_ewma - P_variance - P_rule - P_service - P_severity, 0, 100). "
    "P_signal = min(62, 4.2 * mean_i max(0, |robust_z_i| - 2)) over temperature, "
    "vibration, and pressure. "
    "P_ewma = 8 * (channels with |EWMA z| >= 3.2) / 3. "
    "P_variance = 8 * min(1, max(0, vibration_std_ratio - 1.8) / 2). "
    "P_rule = 12 if a watch-level multivariate rule fired, else 22 if an inspect "
    "or stop multivariate rule fired, else 0. "
    "P_service = min(8, 8 * hours_since_service / service_interval_hours). "
    "P_severity = 0, 4, 14, or 24 for none, watch, inspect, or stop."
)


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def health_score(
    features: dict[str, dict[str, float]],
    hits: list[dict],
    hours_since_service: float,
    service_interval_hours: float,
) -> dict:
    deviations = []
    ewma_count = 0
    peak_z = 0.0
    for channel in SENSOR_CHANNELS:
        feat = features[channel]
        # Do not clip the per-channel deviation at 1. A worsening fault must
        # keep moving the score after the first threshold crossing.
        deviations.append(max(0.0, abs(feat["robust_z"]) - 2.0))
        peak_z = max(peak_z, abs(feat["robust_z"]), abs(feat["ewma_z"]))
        if abs(feat["ewma_z"]) >= 4.4:
            ewma_count += 1

    p_signal = min(62.0, 4.2 * (sum(deviations) / len(deviations)))
    p_ewma = 8.0 * (ewma_count / 3.0)
    vib_ratio = features["vibration_mm_s"]["std_ratio"]
    p_variance = 8.0 * _clip((vib_ratio - 1.8) / 2.0, 0.0, 1.0)

    multivariate = [hit for hit in hits if hit["rule_id"].startswith("multivariate_")]
    if any(hit["severity"] in {"inspect", "stop"} for hit in multivariate):
        p_rule = 22.0
    elif multivariate:
        p_rule = 12.0
    else:
        p_rule = 0.0

    interval = max(float(service_interval_hours), 1.0)
    p_service = min(8.0, 8.0 * max(float(hours_since_service), 0.0) / interval)

    severity = None
    order = {"watch": 1, "inspect": 2, "stop": 3}
    if hits:
        severity = max(hits, key=lambda hit: order[hit["severity"]])["severity"]
    p_severity = {None: 0.0, "watch": 4.0, "inspect": 14.0, "stop": 24.0}[severity]

    raw = 100.0 - p_signal - p_ewma - p_variance - p_rule - p_service - p_severity
    health = _clip(raw, 0.0, 100.0)

    return {
        "health": round(health, 2),
        "formula": FORMULA,
        "components": {
            "p_signal": round(p_signal, 3),
            "p_ewma": round(p_ewma, 3),
            "p_variance": round(p_variance, 3),
            "p_rule": round(p_rule, 3),
            "p_service": round(p_service, 3),
            "p_severity": round(p_severity, 3),
            "peak_abs_z": round(peak_z, 3),
            "severity": severity,
        },
        "range": [0, 100],
        "unit": "health index",
    }
