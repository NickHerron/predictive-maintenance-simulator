"""Seeded multi-channel sensor simulator.

Healthy operation is a load-coupled baseline plus bounded Gaussian noise and a
slow diurnal drift. Fault modes overlay documented offsets. The same seed,
asset tag, minute index, and fault injection always produce the same reading.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

import numpy as np

from .assets import ASSET_CATALOG, AssetSpec, get_asset_spec
from .faults import FaultInjection, FaultMode


CHANNELS = ("temperature_c", "vibration_mm_s", "pressure_bar", "load_pct")


@dataclass(frozen=True)
class SimulatedReading:
    tag: str
    ts: datetime
    minute_index: int
    temperature_c: float
    vibration_mm_s: float
    pressure_bar: float
    load_pct: float
    fault_mode: str
    fault_severity: float

    def as_dict(self) -> dict:
        payload = asdict(self)
        payload["ts"] = self.ts.isoformat()
        return payload


def _asset_rng(seed: int, tag: str, minute_index: int) -> np.random.Generator:
    tag_mix = sum((i + 1) * ord(ch) for i, ch in enumerate(tag))
    mixed = (seed * 1_000_003 + tag_mix * 9_176 + minute_index * 48_271) % (2**32)
    return np.random.default_rng(mixed)


def _clip_physical(values: dict[str, float]) -> dict[str, float]:
    values["temperature_c"] = float(np.clip(values["temperature_c"], -20.0, 180.0))
    values["vibration_mm_s"] = float(np.clip(values["vibration_mm_s"], 0.01, 40.0))
    values["pressure_bar"] = float(np.clip(values["pressure_bar"], 0.05, 40.0))
    values["load_pct"] = float(np.clip(values["load_pct"], 5.0, 110.0))
    return values


class SensorSimulator:
    """Generate one reading or a contiguous history for catalog assets."""

    def __init__(self, seed: int = 42, start: datetime | None = None) -> None:
        if start is None:
            start = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)
        if start.tzinfo is None:
            raise ValueError("start must be timezone-aware UTC")
        self.seed = int(seed)
        self.start = start.astimezone(timezone.utc)
        self._stuck_hold: dict[tuple[str, str], float] = {}

    def timestamp_for(self, minute_index: int) -> datetime:
        return self.start + timedelta(minutes=int(minute_index))

    def reading(
        self,
        tag: str,
        minute_index: int,
        fault: FaultInjection | None = None,
    ) -> SimulatedReading:
        spec = get_asset_spec(tag)
        fault = fault or FaultInjection(mode=FaultMode.NONE, onset_minute=0)
        rng = _asset_rng(self.seed, tag, minute_index)
        values = self._healthy_values(spec, minute_index, rng)
        active = fault.mode != FaultMode.NONE and minute_index >= fault.onset_minute
        if active:
            values = self._apply_fault(spec, tag, minute_index, fault, values, rng)
        values = _clip_physical(values)
        return SimulatedReading(
            tag=tag,
            ts=self.timestamp_for(minute_index),
            minute_index=minute_index,
            temperature_c=round(values["temperature_c"], 4),
            vibration_mm_s=round(values["vibration_mm_s"], 4),
            pressure_bar=round(values["pressure_bar"], 4),
            load_pct=round(values["load_pct"], 3),
            fault_mode=fault.mode.value if active else FaultMode.NONE.value,
            fault_severity=fault.severity if active else 0.0,
        )

    def history(
        self,
        tag: str,
        minutes: int,
        fault: FaultInjection | None = None,
        start_minute: int = 0,
    ) -> list[SimulatedReading]:
        if minutes <= 0:
            raise ValueError("minutes must be > 0")
        return [
            self.reading(tag, start_minute + offset, fault)
            for offset in range(minutes)
        ]

    def plant_history(
        self,
        minutes: int,
        faults: dict[str, FaultInjection] | None = None,
    ) -> list[SimulatedReading]:
        faults = faults or {}
        rows: list[SimulatedReading] = []
        for spec in ASSET_CATALOG:
            rows.extend(self.history(spec.tag, minutes, faults.get(spec.tag)))
        return rows

    def _healthy_values(
        self,
        spec: AssetSpec,
        minute_index: int,
        rng: np.random.Generator,
    ) -> dict[str, float]:
        hour = (minute_index / 60.0) % 24.0
        diurnal = np.sin((hour - 6.0) / 24.0 * 2.0 * np.pi)
        load = spec.load_pct + 4.5 * diurnal + float(rng.normal(0.0, spec.load_noise))
        load_delta = (load - spec.load_pct) / 100.0
        temperature = (
            spec.temperature_c
            + 6.0 * load_delta
            + 0.15 * diurnal
            + float(rng.normal(0.0, spec.temperature_noise))
        )
        vibration = (
            spec.vibration_mm_s
            + 0.35 * load_delta
            + float(rng.normal(0.0, spec.vibration_noise))
        )
        pressure = (
            spec.pressure_bar
            + 0.15 * load_delta * spec.pressure_bar
            + float(rng.normal(0.0, spec.pressure_noise))
        )
        return {
            "temperature_c": temperature,
            "vibration_mm_s": vibration,
            "pressure_bar": pressure,
            "load_pct": load,
        }

    def _apply_fault(
        self,
        spec: AssetSpec,
        tag: str,
        minute_index: int,
        fault: FaultInjection,
        values: dict[str, float],
        rng: np.random.Generator,
    ) -> dict[str, float]:
        elapsed = minute_index - fault.onset_minute
        sev = fault.severity
        mode = fault.mode

        if mode == FaultMode.THERMAL_DRIFT:
            values["temperature_c"] += sev * (0.028 * elapsed + 0.8)
        elif mode == FaultMode.VIBRATION_SPIKE:
            # Repeating short spikes so a windowed detector can see them.
            if elapsed % 17 in {0, 1, 2}:
                values["vibration_mm_s"] += sev * (2.4 + 0.3 * float(rng.random()))
        elif mode == FaultMode.PRESSURE_DROP:
            values["pressure_bar"] -= sev * (0.008 * elapsed + 0.28)
        elif mode == FaultMode.VARIANCE_INCREASE:
            values["vibration_mm_s"] += float(
                rng.normal(0.0, spec.vibration_noise * (2.8 * sev))
            )
            values["temperature_c"] += float(
                rng.normal(0.0, spec.temperature_noise * (1.4 * sev))
            )
        elif mode == FaultMode.BEARING_WEAR:
            values["vibration_mm_s"] += sev * (0.010 * elapsed + 0.28)
            values["temperature_c"] += sev * (0.009 * elapsed + 0.35)
        elif mode == FaultMode.STUCK_SENSOR:
            key = (tag, fault.stuck_channel)
            if key not in self._stuck_hold:
                self._stuck_hold[key] = values[fault.stuck_channel]
            values[fault.stuck_channel] = self._stuck_hold[key]
        elif mode == FaultMode.OVERLOAD:
            values["load_pct"] += sev * 18.0
            values["temperature_c"] += sev * 4.8
            values["vibration_mm_s"] += sev * 0.45
            values["pressure_bar"] += sev * 0.08 * spec.pressure_bar
        return values
