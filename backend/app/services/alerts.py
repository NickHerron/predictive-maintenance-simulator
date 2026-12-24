"""Alert generation with persistence, upsert, and quiet-window clearing.

One open or acknowledged alert exists per asset and rule. Repeated detector
hits update that row. They do not insert a new row on every sample.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analysis.condition import assess_condition
from ..models import Alert, Asset
from ..timeutil import ensure_utc
from . import store

QUIET_WINDOWS_TO_CLEAR = 10
ACTIVE_STATUSES = ("open", "acknowledged")


def _sim_now(db: Session):
    state = store.get_sim_state(db)
    sim = store.simulator_from_state(state)
    return sim.timestamp_for(state.current_minute)


def evaluate_asset(db: Session, asset: Asset) -> dict:
    rows = store.query_readings(db, asset, None, None, 90)
    baseline = store.load_baseline(db, asset)
    assessment = assess_condition(
        rows,
        baseline,
        asset.hours_since_service,
        asset.service_interval_hours,
    )
    now = ensure_utc(rows[-1].ts)
    active_rules = {hit["rule_id"]: hit for hit in assessment["hits"]}

    existing = list(
        db.scalars(
            select(Alert).where(
                Alert.asset_id == asset.id,
                Alert.status.in_(ACTIVE_STATUSES),
            )
        )
    )
    by_rule = {alert.rule_id: alert for alert in existing}

    for rule_id, hit in active_rules.items():
        alert = by_rule.get(rule_id)
        if alert is None:
            db.add(
                Alert(
                    asset_id=asset.id,
                    rule_id=rule_id,
                    signal=hit["signal"],
                    severity=hit["severity"],
                    status="open",
                    explanation=hit["explanation"],
                    value=hit["value"],
                    threshold=hit["threshold"],
                    opened_at=now,
                    updated_at=now,
                    quiet_windows=0,
                )
            )
        else:
            alert.severity = hit["severity"]
            alert.explanation = hit["explanation"]
            alert.value = hit["value"]
            alert.threshold = hit["threshold"]
            alert.updated_at = now
            alert.quiet_windows = 0

    for alert in existing:
        if alert.rule_id in active_rules:
            continue
        alert.quiet_windows += 1
        alert.updated_at = now
        if alert.status == "acknowledged" and alert.quiet_windows >= QUIET_WINDOWS_TO_CLEAR:
            alert.status = "cleared"
            alert.cleared_at = now

    db.flush()
    return assessment


def evaluate_plant(db: Session) -> None:
    for asset in store.list_assets(db):
        evaluate_asset(db, asset)
    db.commit()


def list_alerts(db: Session, status: str | None = None) -> list[Alert]:
    stmt = select(Alert).order_by(Alert.updated_at.desc(), Alert.id.desc())
    if status:
        stmt = stmt.where(Alert.status == status)
    return list(db.scalars(stmt))


def get_alert(db: Session, alert_id: int) -> Alert | None:
    return db.get(Alert, alert_id)


def acknowledge_alert(db: Session, alert: Alert) -> Alert:
    if alert.status == "cleared":
        raise ValueError("A cleared alert cannot be acknowledged")
    alert.status = "acknowledged"
    alert.acknowledged_at = _sim_now(db)
    alert.updated_at = alert.acknowledged_at
    db.commit()
    db.refresh(alert)
    return alert
