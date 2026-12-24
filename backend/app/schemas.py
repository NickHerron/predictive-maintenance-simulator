from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


FaultModeName = Literal[
    "thermal_drift",
    "vibration_spike",
    "pressure_drop",
    "variance_increase",
    "bearing_wear",
    "stuck_sensor",
    "overload",
]


class AssetOut(BaseModel):
    tag: str
    name: str
    asset_class: str
    location: str
    criticality: str
    runtime_hours: float
    hours_since_service: float
    service_interval_hours: float
    last_service_at: datetime | None
    commissioned_at: datetime
    active_fault: str | None = None

    model_config = {"from_attributes": True}


class ReadingOut(BaseModel):
    ts: datetime
    minute_index: int
    temperature_c: float
    vibration_mm_s: float
    pressure_bar: float
    load_pct: float
    fault_mode: str
    fault_severity: float

    model_config = {"from_attributes": True}


class ChannelTrend(BaseModel):
    unit: str
    latest: float
    rolling_mean: float
    rolling_std: float
    minimum: float
    maximum: float


class TrendOut(BaseModel):
    tag: str
    window_minutes: int
    sample_count: int
    from_ts: datetime
    to_ts: datetime
    channels: dict[str, ChannelTrend]
    points: list[ReadingOut]


class FaultInjectIn(BaseModel):
    mode: FaultModeName
    severity: float = Field(default=1.0, gt=0.0, le=3.0)
    stuck_channel: Literal["temperature_c", "vibration_mm_s", "pressure_bar"] = (
        "vibration_mm_s"
    )


class AdvanceIn(BaseModel):
    minutes: int = Field(default=15, ge=1, le=24 * 60)


class WorkOrderIn(BaseModel):
    tag: str
    title: str = Field(min_length=3, max_length=160)
    work_type: Literal["inspection", "lubrication", "repair", "overhaul"]
    priority: Literal["watch", "inspect", "stop"] = "inspect"
    scheduled_for: datetime | None = None
    notes: str = Field(default="", max_length=500)
    alert_id: int | None = None


class CompleteWorkIn(BaseModel):
    findings: str = Field(default="Completed scheduled work.", max_length=500)
    clear_alerts: bool = True
    clear_fault: bool = True


class TimeRangeQuery(BaseModel):
    start: datetime | None = None
    end: datetime | None = None
    limit: int = Field(default=720, ge=1, le=5000)

    @field_validator("end")
    @classmethod
    def end_after_start(cls, end: datetime | None, info):
        start = info.data.get("start")
        if start and end and end < start:
            raise ValueError("end must be on or after start")
        return end
