from datetime import datetime, timezone

import numpy as np
import pytest

from app.simulator.assets import ASSET_CATALOG, get_asset_spec
from app.simulator.engine import SensorSimulator
from app.simulator.faults import FaultInjection, FaultMode


def test_catalog_has_distinct_asset_classes():
    tags = [spec.tag for spec in ASSET_CATALOG]
    assert len(tags) == len(set(tags))
    assert {spec.asset_class for spec in ASSET_CATALOG} >= {
        "centrifugal_pump",
        "reciprocating_compressor",
        "induction_motor",
        "helical_gearbox",
    }


def test_unknown_asset_raises():
    with pytest.raises(KeyError):
        get_asset_spec("NOPE")


def test_same_seed_is_deterministic():
    start = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)
    a = SensorSimulator(seed=7, start=start).history("P-101", 30)
    b = SensorSimulator(seed=7, start=start).history("P-101", 30)
    assert [row.as_dict() for row in a] == [row.as_dict() for row in b]


def test_different_seed_changes_noise():
    start = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)
    a = SensorSimulator(seed=7, start=start).history("P-101", 40)
    b = SensorSimulator(seed=8, start=start).history("P-101", 40)
    diffs = [abs(x.temperature_c - y.temperature_c) for x, y in zip(a, b)]
    assert max(diffs) > 0.01


def test_healthy_stream_stays_near_baseline():
    sim = SensorSimulator(seed=42)
    rows = sim.history("P-101", 180)
    spec = get_asset_spec("P-101")
    temps = np.array([row.temperature_c for row in rows])
    vibs = np.array([row.vibration_mm_s for row in rows])
    press = np.array([row.pressure_bar for row in rows])
    assert abs(float(temps.mean()) - spec.temperature_c) < 2.5
    assert abs(float(vibs.mean()) - spec.vibration_mm_s) < 0.4
    assert abs(float(press.mean()) - spec.pressure_bar) < 0.4
    assert all(row.fault_mode == "none" for row in rows)


@pytest.mark.parametrize(
    "mode,channel,direction",
    [
        (FaultMode.THERMAL_DRIFT, "temperature_c", "up"),
        (FaultMode.VIBRATION_SPIKE, "vibration_mm_s", "up"),
        (FaultMode.PRESSURE_DROP, "pressure_bar", "down"),
        (FaultMode.BEARING_WEAR, "vibration_mm_s", "up"),
        (FaultMode.OVERLOAD, "load_pct", "up"),
    ],
)
def test_fault_modes_move_expected_channel(mode, channel, direction):
    sim = SensorSimulator(seed=11)
    healthy = sim.history("C-310", 240)
    faulted = SensorSimulator(seed=11).history(
        "C-310",
        240,
        FaultInjection(mode=mode, onset_minute=60, severity=1.2),
    )
    healthy_tail = np.mean([getattr(row, channel) for row in healthy[180:]])
    fault_tail = np.mean([getattr(row, channel) for row in faulted[180:]])
    if direction == "up":
        assert fault_tail > healthy_tail + 0.15
    else:
        assert fault_tail < healthy_tail - 0.15
    assert faulted[59].fault_mode == "none"
    assert faulted[60].fault_mode == mode.value


def test_variance_increase_raises_vibration_spread():
    healthy = SensorSimulator(seed=3).history("F-422", 200)
    faulted = SensorSimulator(seed=3).history(
        "F-422",
        200,
        FaultInjection(mode=FaultMode.VARIANCE_INCREASE, onset_minute=40, severity=1.0),
    )
    healthy_std = np.std([row.vibration_mm_s for row in healthy[80:]])
    fault_std = np.std([row.vibration_mm_s for row in faulted[80:]])
    assert fault_std > healthy_std * 1.6


def test_stuck_sensor_freezes_channel():
    rows = SensorSimulator(seed=5).history(
        "M-118",
        80,
        FaultInjection(
            mode=FaultMode.STUCK_SENSOR,
            onset_minute=20,
            stuck_channel="pressure_bar",
        ),
    )
    frozen = {row.pressure_bar for row in rows[20:]}
    moving = {row.temperature_c for row in rows[20:]}
    assert len(frozen) == 1
    assert len(moving) > 5


def test_invalid_fault_rejected():
    with pytest.raises(ValueError):
        FaultInjection(mode=FaultMode.THERMAL_DRIFT, onset_minute=-1)
    with pytest.raises(ValueError):
        FaultInjection(mode=FaultMode.THERMAL_DRIFT, onset_minute=0, severity=9)
