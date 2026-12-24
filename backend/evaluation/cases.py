"""Seeded evaluation cases.

Calibration seed 42 is not reused as an evaluation seed. Thresholds in the
detector module were set before these held-out runs.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.simulator.faults import FaultMode

CALIBRATION_SEED = 42
EVALUATION_SEEDS = (101, 202, 303)
ASSETS = ("P-101", "C-310", "G-507")
BASELINE_MINUTES = 180
HEALTHY_MINUTES = 360
FAULT_ONSET = 180
FAULT_MINUTES = 300
DETECTION_BUDGET_MINUTES = 90


@dataclass(frozen=True)
class FaultCase:
    mode: FaultMode
    expected_rules: tuple[str, ...]
    severity: float = 1.3


FAULT_CASES: tuple[FaultCase, ...] = (
    FaultCase(
        FaultMode.THERMAL_DRIFT,
        ("robust_z_temperature_c", "ewma_temperature_c", "multivariate_thermal_unexplained"),
    ),
    FaultCase(
        FaultMode.VIBRATION_SPIKE,
        ("robust_z_vibration_mm_s", "ewma_vibration_mm_s", "rolling_variance_vibration"),
    ),
    FaultCase(
        FaultMode.PRESSURE_DROP,
        ("robust_z_pressure_bar", "ewma_pressure_bar", "multivariate_pressure_loss"),
    ),
    FaultCase(
        FaultMode.VARIANCE_INCREASE,
        ("rolling_variance_vibration", "robust_z_vibration_mm_s", "ewma_vibration_mm_s"),
    ),
    FaultCase(
        FaultMode.BEARING_WEAR,
        ("multivariate_bearing_wear", "robust_z_vibration_mm_s", "ewma_vibration_mm_s"),
    ),
    FaultCase(
        FaultMode.STUCK_SENSOR,
        ("stuck_vibration_mm_s", "stuck_temperature_c", "stuck_pressure_bar"),
    ),
    FaultCase(
        FaultMode.OVERLOAD,
        (
            "robust_z_temperature_c",
            "ewma_temperature_c",
            "robust_z_vibration_mm_s",
            "robust_z_load_pct",
        ),
    ),
)
