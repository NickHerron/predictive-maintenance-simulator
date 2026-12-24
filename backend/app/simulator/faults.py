"""Injectable fault modes for the sensor simulator.

Each mode changes one or more channels in a documented, deterministic way
once a seeded generator and onset time are fixed. Fault labels exist so
detectors can be evaluated. They are simulation ground truth, not plant data.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FaultMode(str, Enum):
    NONE = "none"
    THERMAL_DRIFT = "thermal_drift"
    VIBRATION_SPIKE = "vibration_spike"
    PRESSURE_DROP = "pressure_drop"
    VARIANCE_INCREASE = "variance_increase"
    BEARING_WEAR = "bearing_wear"
    STUCK_SENSOR = "stuck_sensor"
    OVERLOAD = "overload"


FAULT_MODES: tuple[FaultMode, ...] = tuple(FaultMode)


@dataclass(frozen=True)
class FaultInjection:
    """A fault applied to one asset from `onset_minute` onward.

    severity is a unitless multiplier in (0, 3]. 1.0 is the nominal injected
    case used by the evaluation fixtures. Values outside that range are rejected
    at the API boundary.
    """

    mode: FaultMode
    onset_minute: int
    severity: float = 1.0
    stuck_channel: str = "vibration_mm_s"

    def __post_init__(self) -> None:
        if self.onset_minute < 0:
            raise ValueError("onset_minute must be >= 0")
        if not 0.0 < self.severity <= 3.0:
            raise ValueError("severity must be in (0, 3]")
        if self.stuck_channel not in {
            "temperature_c",
            "vibration_mm_s",
            "pressure_bar",
        }:
            raise ValueError("stuck_channel must be a sensor channel")
        if self.mode == FaultMode.NONE and self.severity != 1.0:
            raise ValueError("severity is unused when mode is none")
