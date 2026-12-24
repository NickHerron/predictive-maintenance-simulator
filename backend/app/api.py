from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import FaultRecord
from .schemas import AdvanceIn, AssetOut, FaultInjectIn, ReadingOut, TrendOut
from .analysis.condition import assess_condition
from .services import store
from .simulator.faults import FaultMode
from .timeutil import ensure_utc, utcnow

router = APIRouter(prefix="/api")


def _asset_or_404(db: Session, tag: str):
    asset = store.get_asset(db, tag)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"Asset {tag} was not found")
    return asset


def _asset_out(db: Session, asset) -> AssetOut:
    fault = store.active_fault(db, asset.id)
    payload = AssetOut.model_validate(asset)
    payload.active_fault = fault.mode if fault else None
    return payload


@router.get("/meta")
def meta():
    settings = get_settings()
    return {
        "product": "Predictive Maintenance Simulator",
        "simulated": True,
        "plant_timezone": settings.plant_timezone,
        "sample_minutes": settings.sample_minutes,
        "units": store.CHANNEL_UNITS,
        "disclaimer": (
            "Sensor streams, health scores, and failure-probability figures are "
            "produced by a seeded simulator. They are not measurements or "
            "predictions from a real plant."
        ),
    }


@router.get("/assets", response_model=list[AssetOut])
def assets(db: Session = Depends(get_db)):
    return [_asset_out(db, asset) for asset in store.list_assets(db)]


@router.get("/assets/{tag}", response_model=AssetOut)
def asset_detail(tag: str, db: Session = Depends(get_db)):
    return _asset_out(db, _asset_or_404(db, tag))


@router.get("/assets/{tag}/readings", response_model=list[ReadingOut])
def asset_readings(
    tag: str,
    start: datetime | None = Query(default=None, alias="from"),
    end: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=720, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    if start and end and ensure_utc(end) < ensure_utc(start):
        raise HTTPException(status_code=400, detail="to must be on or after from")
    asset = _asset_or_404(db, tag)
    rows = store.query_readings(db, asset, start, end, limit)
    return rows


@router.get("/assets/{tag}/condition")
def asset_condition(tag: str, db: Session = Depends(get_db)):
    asset = _asset_or_404(db, tag)
    rows = store.query_readings(db, asset, None, None, 90)
    if len(rows) < 30:
        raise HTTPException(status_code=409, detail=f"Not enough readings to score {tag}")
    baseline = store.load_baseline(db, asset)
    assessment = assess_condition(
        rows,
        baseline,
        asset.hours_since_service,
        asset.service_interval_hours,
    )
    latest = rows[-1]
    return {
        "tag": tag,
        "simulated": True,
        "as_of": latest.ts,
        "operating_context": {
            "runtime_hours": asset.runtime_hours,
            "hours_since_service": asset.hours_since_service,
            "service_interval_hours": asset.service_interval_hours,
            "load_pct": latest.load_pct,
            "last_service_at": asset.last_service_at,
        },
        **assessment,
    }


@router.get("/assets/{tag}/trends", response_model=TrendOut)
def asset_trends(
    tag: str,
    window_minutes: int = Query(default=60, ge=5, le=24 * 60),
    db: Session = Depends(get_db),
):
    asset = _asset_or_404(db, tag)
    rows = store.query_readings(db, asset, None, None, window_minutes)
    if not rows:
        raise HTTPException(status_code=404, detail=f"No readings stored for {tag}")
    summary = store.trend_summary(rows, window_minutes)
    return TrendOut(tag=tag, **summary)


@router.post("/assets/{tag}/faults")
def inject_fault(tag: str, body: FaultInjectIn, db: Session = Depends(get_db)):
    asset = _asset_or_404(db, tag)
    current = store.active_fault(db, asset.id)
    now = utcnow()
    if current is not None:
        current.active = False
        current.cleared_at = now
    state = store.get_sim_state(db)
    record = FaultRecord(
        asset_id=asset.id,
        mode=body.mode,
        onset_minute=state.current_minute + 1,
        severity=body.severity,
        stuck_channel=body.stuck_channel,
        active=True,
        created_at=now,
    )
    db.add(record)
    db.commit()
    return {
        "tag": tag,
        "mode": body.mode,
        "severity": body.severity,
        "onset_minute": record.onset_minute,
        "note": "Fault applies to readings generated after this call. Advance the simulator to observe it.",
    }


@router.delete("/assets/{tag}/faults")
def clear_fault(tag: str, db: Session = Depends(get_db)):
    asset = _asset_or_404(db, tag)
    current = store.active_fault(db, asset.id)
    if current is None:
        raise HTTPException(status_code=404, detail=f"No active fault on {tag}")
    current.active = False
    current.cleared_at = utcnow()
    db.commit()
    return {"tag": tag, "cleared": current.mode}


@router.post("/sim/advance")
def advance(body: AdvanceIn, db: Session = Depends(get_db)):
    state = store.advance_simulation(db, body.minutes)
    return {
        "current_minute": state.current_minute,
        "advanced_minutes": body.minutes,
        "seed": state.seed,
    }


@router.post("/sim/reset")
def reset(db: Session = Depends(get_db)):
    settings = get_settings()
    state = store.reset_database(db, settings.sim_seed, settings.history_hours)
    return {
        "seed": state.seed,
        "current_minute": state.current_minute,
        "history_hours": settings.history_hours,
    }


@router.get("/sim/state")
def sim_state(db: Session = Depends(get_db)):
    state = store.get_sim_state(db)
    return {
        "seed": state.seed,
        "start_ts": ensure_utc(state.start_ts),
        "current_minute": state.current_minute,
        "fault_modes": [mode.value for mode in FaultMode if mode != FaultMode.NONE],
    }
