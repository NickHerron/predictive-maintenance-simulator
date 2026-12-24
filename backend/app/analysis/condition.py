"""Assemble detector, health, and probability output for one asset window."""

from __future__ import annotations

from .detectors import WINDOW, persisted_hits, score_window
from .health import health_score
from .probability import failure_probability


def windows_from_rows(rows: list, size: int = WINDOW) -> list[dict[str, list[float]]]:
    if len(rows) < size:
        raise ValueError("not enough readings to score a window")
    windows = []
    for end in range(size, len(rows) + 1):
        chunk = rows[end - size : end]
        windows.append(
            {
                "temperature_c": [row.temperature_c for row in chunk],
                "vibration_mm_s": [row.vibration_mm_s for row in chunk],
                "pressure_bar": [row.pressure_bar for row in chunk],
                "load_pct": [row.load_pct for row in chunk],
            }
        )
    return windows


def assess_condition(
    rows: list,
    baseline: dict[str, dict[str, float]],
    hours_since_service: float,
    service_interval_hours: float,
    persistence: int = 3,
) -> dict:
    windows = windows_from_rows(rows)
    scores = [score_window(window, baseline) for window in windows[-max(persistence, 1) :]]
    latest = scores[-1]
    hits = persisted_hits(scores, required=persistence)
    severity = None
    order = {"watch": 1, "inspect": 2, "stop": 3}
    if hits:
        severity = max(hits, key=lambda hit: order[hit["severity"]])["severity"]
    health = health_score(
        latest["features"],
        hits,
        hours_since_service,
        service_interval_hours,
    )
    probability = failure_probability(health["health"], severity)
    return {
        "window_size": latest["window_size"],
        "features": latest["features"],
        "hits": hits,
        "raw_hits": latest["hits"],
        "severity": severity,
        "health": health,
        "failure_probability": probability,
    }
