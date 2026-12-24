"""Persistence helpers for assets, readings, and simulation state."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import Select, delete, select
from sqlalchemy.orm import Session

from ..models import Asset, ChannelBaseline, FaultRecord, SensorReading, SimState
from ..simulator.assets import ASSET_CATALOG
from ..simulator.engine import SensorSimulator, SimulatedReading
from ..simulator.faults import FaultInjection, FaultMode
from ..timeutil import ensure_utc
from ..analysis.features import SENSOR_CHANNELS, baseline_from_series, fit_load_baseline


CHANNEL_UNITS = {
    "temperature_c": "°C",
    "vibration_mm_s": "mm/s RMS",
    "pressure_bar": "bar",
    "load_pct": "%",
}


def get_asset(db: Session, tag: str) -> Asset | None:
    return db.scalar(select(Asset).where(Asset.tag == tag))


def list_assets(db: Session) -> list[Asset]:
    return list(db.scalars(select(Asset).order_by(Asset.tag)))


def active_fault(db: Session, asset_id: int) -> FaultRecord | None:
    return db.scalar(
        select(FaultRecord)
        .where(FaultRecord.asset_id == asset_id, FaultRecord.active.is_(True))
        .order_by(FaultRecord.id.desc())
    )


def fault_injection_for(record: FaultRecord | None) -> FaultInjection | None:
    if record is None:
        return None
    return FaultInjection(
        mode=FaultMode(record.mode),
        onset_minute=record.onset_minute,
        severity=record.severity,
        stuck_channel=record.stuck_channel,
    )


def get_sim_state(db: Session) -> SimState:
    state = db.get(SimState, 1)
    if state is None:
        raise RuntimeError("Simulation state is missing; seed the database first")
    return state


def simulator_from_state(state: SimState) -> SensorSimulator:
    return SensorSimulator(seed=state.seed, start=ensure_utc(state.start_ts))


def insert_reading(db: Session, asset: Asset, reading: SimulatedReading) -> SensorReading:
    row = SensorReading(
        asset_id=asset.id,
        ts=reading.ts,
        minute_index=reading.minute_index,
        temperature_c=reading.temperature_c,
        vibration_mm_s=reading.vibration_mm_s,
        pressure_bar=reading.pressure_bar,
        load_pct=reading.load_pct,
        fault_mode=reading.fault_mode,
        fault_severity=reading.fault_severity,
    )
    db.add(row)
    return row


def query_readings(
    db: Session,
    asset: Asset,
    start: datetime | None,
    end: datetime | None,
    limit: int,
) -> list[SensorReading]:
    stmt: Select[tuple[SensorReading]] = select(SensorReading).where(
        SensorReading.asset_id == asset.id
    )
    if start is not None:
        stmt = stmt.where(SensorReading.ts >= ensure_utc(start))
    if end is not None:
        stmt = stmt.where(SensorReading.ts <= ensure_utc(end))
    stmt = stmt.order_by(SensorReading.ts.desc()).limit(limit)
    rows = list(db.scalars(stmt))
    rows.reverse()
    return rows


def latest_reading(db: Session, asset: Asset) -> SensorReading | None:
    return db.scalar(
        select(SensorReading)
        .where(SensorReading.asset_id == asset.id)
        .order_by(SensorReading.ts.desc())
        .limit(1)
    )


def trend_summary(rows: list[SensorReading], window_minutes: int) -> dict:
    if not rows:
        raise ValueError("no readings in range")
    window = rows[-window_minutes:] if window_minutes < len(rows) else rows
    frame = pd.DataFrame(
        [{name: getattr(row, name) for name in CHANNEL_UNITS} for row in window]
    )
    channels = {}
    for name, unit in CHANNEL_UNITS.items():
        series = frame[name]
        channels[name] = {
            "unit": unit,
            "latest": float(series.iloc[-1]),
            "rolling_mean": float(series.mean()),
            "rolling_std": float(series.std(ddof=1)) if len(series) > 1 else 0.0,
            "minimum": float(series.min()),
            "maximum": float(series.max()),
        }
    return {
        "window_minutes": window_minutes,
        "sample_count": len(window),
        "from_ts": window[0].ts,
        "to_ts": window[-1].ts,
        "channels": channels,
        "points": window,
    }


BASELINE_MINUTES = 180


def store_baselines(db: Session, asset: Asset, rows: list[SensorReading]) -> None:
    sample = rows[:BASELINE_MINUTES]
    if len(sample) < 30:
        raise ValueError("need at least 30 healthy samples to freeze a baseline")
    load_values = [row.load_pct for row in sample]
    for channel in (*SENSOR_CHANNELS, "load_pct"):
        series = [getattr(row, channel) for row in sample]
        stats = (
            baseline_from_series(series)
            if channel == "load_pct"
            else fit_load_baseline(series, load_values)
        )
        db.add(
            ChannelBaseline(
                asset_id=asset.id,
                channel=channel,
                mean=stats["mean"],
                std=stats["std"],
                median=stats["median"],
                mad_scale=stats["mad_scale"],
                sample_count=stats["count"],
                load_beta=stats.get("load_beta", 0.0),
                load_median=stats.get("load_median", 0.0),
            )
        )


def load_baseline(db: Session, asset: Asset) -> dict[str, dict[str, float]]:
    rows = list(
        db.scalars(select(ChannelBaseline).where(ChannelBaseline.asset_id == asset.id))
    )
    if not rows:
        raise RuntimeError(f"No baseline stored for {asset.tag}")
    return {
        row.channel: {
            "mean": row.mean,
            "std": row.std,
            "median": row.median,
            "mad_scale": row.mad_scale,
            "load_beta": row.load_beta,
            "load_median": row.load_median,
        }
        for row in rows
    }


def reset_database(db: Session, seed: int, history_hours: int) -> SimState:
    from ..models import Alert, MaintenanceRecord, WorkOrder

    for table in (
        MaintenanceRecord,
        WorkOrder,
        Alert,
        ChannelBaseline,
        SensorReading,
        FaultRecord,
        Asset,
        SimState,
    ):
        db.execute(delete(table))
    db.flush()

    start = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)
    minutes = history_hours * 60
    sim = SensorSimulator(seed=seed, start=start)
    commissioned = start - timedelta(days=800)

    assets: dict[str, Asset] = {}
    for spec in ASSET_CATALOG:
        hours_since = spec.runtime_hours % spec.service_interval_hours
        asset = Asset(
            tag=spec.tag,
            name=spec.name,
            asset_class=spec.asset_class,
            location=spec.location,
            criticality=spec.criticality,
            runtime_hours=spec.runtime_hours,
            hours_since_service=hours_since,
            service_interval_hours=spec.service_interval_hours,
            last_service_at=start - timedelta(hours=hours_since),
            commissioned_at=commissioned,
        )
        db.add(asset)
        assets[spec.tag] = asset
    db.flush()

    # Demo history is healthy. Operators inject faults from the reliability desk.
    for spec in ASSET_CATALOG:
        asset = assets[spec.tag]
        for reading in sim.history(spec.tag, minutes):
            insert_reading(db, asset, reading)
        asset.runtime_hours = spec.runtime_hours + history_hours
        asset.hours_since_service = (
            spec.runtime_hours % spec.service_interval_hours
        ) + history_hours
        db.flush()
        stored = query_readings(db, asset, None, None, minutes)
        store_baselines(db, asset, stored)

    state = SimState(
        id=1,
        seed=seed,
        start_ts=start,
        current_minute=minutes - 1,
    )
    db.add(state)
    db.commit()
    db.refresh(state)
    from .alerts import evaluate_plant

    evaluate_plant(db)
    return state


def advance_simulation(db: Session, minutes: int) -> SimState:
    state = get_sim_state(db)
    sim = simulator_from_state(state)
    assets = {asset.tag: asset for asset in list_assets(db)}
    start_minute = state.current_minute + 1
    for offset in range(minutes):
        minute_index = start_minute + offset
        for tag, asset in assets.items():
            fault = fault_injection_for(active_fault(db, asset.id))
            reading = sim.reading(tag, minute_index, fault)
            insert_reading(db, asset, reading)
            asset.runtime_hours += 1.0 / 60.0
            asset.hours_since_service += 1.0 / 60.0
    state.current_minute = start_minute + minutes - 1
    db.commit()
    db.refresh(state)
    from .alerts import evaluate_plant

    evaluate_plant(db)
    return state
