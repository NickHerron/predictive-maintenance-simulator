"""Maintenance scheduling and history.

Completion rules, documented for the operator:
- A work order must be scheduled or in progress.
- Completion writes one maintenance history row.
- hours_since_service resets to 0 and last_service_at becomes the simulated now.
- Open or acknowledged alerts on that asset are acknowledged if still open,
  then cleared if the caller asks to clear them (the default).
- The active injected fault is cleared by default so the demo can show the
  machine returning toward baseline after the work. The history row records
  which fault was cleared.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Alert, Asset, MaintenanceRecord, WorkOrder
from ..timeutil import ensure_utc
from . import store
from .alerts import ACTIVE_STATUSES, _sim_now

WORK_TYPES = ("inspection", "lubrication", "repair", "overhaul")
PRIORITIES = ("watch", "inspect", "stop")
OPEN_STATUSES = ("scheduled", "in_progress")


def list_work_orders(db: Session, status: str | None = None) -> list[WorkOrder]:
    stmt = select(WorkOrder).order_by(WorkOrder.scheduled_for.asc(), WorkOrder.id.asc())
    if status:
        stmt = stmt.where(WorkOrder.status == status)
    return list(db.scalars(stmt))


def list_history(db: Session, tag: str | None = None) -> list[MaintenanceRecord]:
    stmt = select(MaintenanceRecord).order_by(MaintenanceRecord.completed_at.desc())
    if tag:
        asset = store.get_asset(db, tag)
        if asset is None:
            return []
        stmt = stmt.where(MaintenanceRecord.asset_id == asset.id)
    return list(db.scalars(stmt))


def schedule_work(
    db: Session,
    asset: Asset,
    title: str,
    work_type: str,
    priority: str,
    scheduled_for: datetime | None,
    notes: str = "",
    alert_id: int | None = None,
) -> WorkOrder:
    if work_type not in WORK_TYPES:
        raise ValueError(f"work_type must be one of {WORK_TYPES}")
    if priority not in PRIORITIES:
        raise ValueError(f"priority must be one of {PRIORITIES}")
    now = _sim_now(db)
    order = WorkOrder(
        asset_id=asset.id,
        alert_id=alert_id,
        title=title.strip(),
        work_type=work_type,
        status="scheduled",
        priority=priority,
        scheduled_for=ensure_utc(scheduled_for) if scheduled_for else now + timedelta(hours=4),
        created_at=now,
        notes=notes.strip(),
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def start_work(db: Session, order: WorkOrder) -> WorkOrder:
    if order.status != "scheduled":
        raise ValueError("Only a scheduled work order can be started")
    order.status = "in_progress"
    order.started_at = _sim_now(db)
    db.commit()
    db.refresh(order)
    return order


def complete_work(
    db: Session,
    order: WorkOrder,
    findings: str,
    clear_alerts: bool = True,
    clear_fault: bool = True,
) -> MaintenanceRecord:
    if order.status not in OPEN_STATUSES:
        raise ValueError("Only a scheduled or in-progress work order can be completed")
    asset = db.get(Asset, order.asset_id)
    if asset is None:
        raise ValueError("Work order asset is missing")
    now = _sim_now(db)
    fault = store.active_fault(db, asset.id)
    cleared_fault = None
    if clear_fault and fault is not None:
        fault.active = False
        fault.cleared_at = now
        cleared_fault = fault.mode

    if clear_alerts:
        alerts = list(
            db.scalars(
                select(Alert).where(
                    Alert.asset_id == asset.id,
                    Alert.status.in_(ACTIVE_STATUSES),
                )
            )
        )
        for alert in alerts:
            if alert.status == "open":
                alert.status = "acknowledged"
                alert.acknowledged_at = now
            alert.status = "cleared"
            alert.cleared_at = now
            alert.updated_at = now

    order.status = "completed"
    order.completed_at = now
    if order.started_at is None:
        order.started_at = now

    record = MaintenanceRecord(
        asset_id=asset.id,
        work_order_id=order.id,
        completed_at=now,
        work_type=order.work_type,
        findings=findings.strip() or "Completed scheduled work.",
        hours_at_service=asset.runtime_hours,
        cleared_fault=cleared_fault,
    )
    asset.hours_since_service = 0.0
    asset.last_service_at = now
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def suggest_from_alert(db: Session, alert: Alert) -> WorkOrder | None:
    if alert.severity not in {"inspect", "stop"}:
        return None
    existing = db.scalar(
        select(WorkOrder).where(
            WorkOrder.alert_id == alert.id,
            WorkOrder.status.in_(OPEN_STATUSES),
        )
    )
    if existing is not None:
        return existing
    asset = db.get(Asset, alert.asset_id)
    if asset is None:
        return None
    work_type = "repair" if alert.severity == "stop" else "inspection"
    return schedule_work(
        db,
        asset,
        title=f"{alert.severity.title()} {asset.tag}: {alert.rule_id}",
        work_type=work_type,
        priority=alert.severity,
        scheduled_for=_sim_now(db) + timedelta(hours=2 if alert.severity == "stop" else 8),
        notes=alert.explanation,
        alert_id=alert.id,
    )
