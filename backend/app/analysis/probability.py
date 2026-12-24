"""Demo failure-probability index.

This is a monotonic transform of the health deficit. It is not a calibrated
probability that a real machine will fail, and it is not fitted to field data.
"""

from __future__ import annotations

ASSUMPTIONS = [
    "The horizon is the next 24 simulated hours, not a calendar maintenance interval.",
    "The only labeled events are injected simulator faults, not field failures.",
    "The index rises as the documented health score falls. It is not fitted by maximum likelihood.",
    "A healthy asset keeps a small residual index so the display never claims zero risk.",
    "The index is capped at 0.90 because the simulator cannot justify certainty.",
]

LIMITS = [
    "Do not use this figure to schedule real maintenance or to claim a remaining useful life.",
    "The mapping ignores spare parts, duty cycle outside the simulated load, and sensor placement.",
    "Changing detector thresholds changes the health score and therefore this index.",
]


def failure_probability(health: float, persisted_severity: str | None) -> dict:
    deficit = _clip((100.0 - float(health)) / 100.0, 0.0, 1.0)
    probability = min(0.90, 0.03 + 0.82 * (deficit ** 1.25))
    if persisted_severity == "inspect":
        probability = min(0.90, probability + 0.04)
    elif persisted_severity == "stop":
        probability = min(0.90, probability + 0.08)
    return {
        "probability": round(probability, 4),
        "horizon": "next 24 simulated hours",
        "label": "demo failure-probability index",
        "not_a_real_world_prediction": True,
        "formula": (
            "p = min(0.90, 0.03 + 0.82 * ((100 - H) / 100) ** 1.25); "
            "add 0.04 if persisted severity is inspect, 0.08 if stop; cap at 0.90."
        ),
        "assumptions": ASSUMPTIONS,
        "limits": LIMITS,
    }


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
