from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import FaultRecord, WorkOrder
from .schemas import (
    AdvanceIn,
    AssetOut,
    CompleteWorkIn,
    FaultInjectIn,
    ReadingOut,
    TrendOut,
    WorkOrderIn,
)
from .analysis.condition import assess_condition
from .services import store
from .services import alerts as alert_service
from .services import maintenance as maintenance_service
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


def _alert_out(db: Session, alert) -> dict:
    asset = db.get(store.Asset, alert.asset_id)
    return {
        "id": alert.id,
        "tag": asset.tag if asset else None,
        "asset_name": asset.name if asset else None,
        "rule_id": alert.rule_id,
        "signal": alert.signal,
        "severity": alert.severity,
        "status": alert.status,
        "explanation": alert.explanation,
        "value": alert.value,
        "threshold": alert.threshold,
        "opened_at": alert.opened_at,
        "updated_at": alert.updated_at,
        "acknowledged_at": alert.acknowledged_at,
        "cleared_at": alert.cleared_at,
        "quiet_windows": alert.quiet_windows,
    }


def _order_out(db: Session, order: WorkOrder) -> dict:
    asset = db.get(store.Asset, order.asset_id)
    return {
        "id": order.id,
        "tag": asset.tag if asset else None,
        "asset_name": asset.name if asset else None,
        "alert_id": order.alert_id,
        "title": order.title,
        "work_type": order.work_type,
        "status": order.status,
        "priority": order.priority,
        "scheduled_for": order.scheduled_for,
        "created_at": order.created_at,
        "started_at": order.started_at,
        "completed_at": order.completed_at,
        "notes": order.notes,
    }


@router.get("/desk")
def desk(db: Session = Depends(get_db)):
    assets = []
    for asset in store.list_assets(db):
        condition = asset_condition(asset.tag, db)
        open_alerts = [
            alert
            for alert in alert_service.list_alerts(db)
            if alert.asset_id == asset.id and alert.status in {"open", "acknowledged"}
        ]
        assets.append(
            {
                **_asset_out(db, asset).model_dump(),
                "health": condition["health"]["health"],
                "severity": condition["severity"],
                "failure_probability": condition["failure_probability"]["probability"],
                "open_alerts": len(open_alerts),
                "latest": {
                    "temperature_c": condition["features"]["temperature_c"]["latest"],
                    "vibration_mm_s": condition["features"]["vibration_mm_s"]["latest"],
                    "pressure_bar": condition["features"]["pressure_bar"]["latest"],
                    "load_pct": condition["features"]["load_pct"]["latest"],
                },
            }
        )
    return {
        "simulated": True,
        "assets": assets,
        "open_alerts": len(
            [alert for alert in alert_service.list_alerts(db) if alert.status == "open"]
        ),
        "scheduled_work": len(maintenance_service.list_work_orders(db, "scheduled")),
    }


@router.get("/alerts")
def alerts(status: str | None = Query(default=None), db: Session = Depends(get_db)):
    if status and status not in {"open", "acknowledged", "cleared"}:
        raise HTTPException(status_code=400, detail="Unknown alert status")
    return [_alert_out(db, alert) for alert in alert_service.list_alerts(db, status)]


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: int, db: Session = Depends(get_db)):
    alert = alert_service.get_alert(db, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert was not found")
    try:
        alert = alert_service.acknowledge_alert(db, alert)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if alert.severity in {"inspect", "stop"}:
        maintenance_service.suggest_from_alert(db, alert)
    return _alert_out(db, alert)


@router.get("/work-orders")
def work_orders(status: str | None = Query(default=None), db: Session = Depends(get_db)):
    return [_order_out(db, order) for order in maintenance_service.list_work_orders(db, status)]


@router.post("/work-orders")
def create_work_order(body: WorkOrderIn, db: Session = Depends(get_db)):
    asset = _asset_or_404(db, body.tag)
    try:
        order = maintenance_service.schedule_work(
            db,
            asset,
            body.title,
            body.work_type,
            body.priority,
            body.scheduled_for,
            body.notes,
            body.alert_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _order_out(db, order)


@router.post("/work-orders/{order_id}/start")
def start_order(order_id: int, db: Session = Depends(get_db)):
    order = db.get(WorkOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Work order was not found")
    try:
        order = maintenance_service.start_work(db, order)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _order_out(db, order)


@router.post("/work-orders/{order_id}/complete")
def complete_order(order_id: int, body: CompleteWorkIn, db: Session = Depends(get_db)):
    order = db.get(WorkOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Work order was not found")
    try:
        record = maintenance_service.complete_work(
            db,
            order,
            body.findings,
            body.clear_alerts,
            body.clear_fault,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    asset = db.get(store.Asset, record.asset_id)
    return {
        "id": record.id,
        "tag": asset.tag if asset else None,
        "work_order_id": record.work_order_id,
        "completed_at": record.completed_at,
        "work_type": record.work_type,
        "findings": record.findings,
        "hours_at_service": record.hours_at_service,
        "cleared_fault": record.cleared_fault,
    }


@router.get("/maintenance/history")
def maintenance_history(tag: str | None = Query(default=None), db: Session = Depends(get_db)):
    if tag and store.get_asset(db, tag) is None:
        raise HTTPException(status_code=404, detail=f"Asset {tag} was not found")
    rows = []
    for record in maintenance_service.list_history(db, tag):
        asset = db.get(store.Asset, record.asset_id)
        rows.append(
            {
                "id": record.id,
                "tag": asset.tag if asset else None,
                "work_order_id": record.work_order_id,
                "completed_at": record.completed_at,
                "work_type": record.work_type,
                "findings": record.findings,
                "hours_at_service": record.hours_at_service,
                "cleared_fault": record.cleared_fault,
            }
        )
    return rows

