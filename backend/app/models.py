from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    asset_class: Mapped[str] = mapped_column(String(64))
    location: Mapped[str] = mapped_column(String(120))
    criticality: Mapped[str] = mapped_column(String(16))
    runtime_hours: Mapped[float] = mapped_column(Float)
    hours_since_service: Mapped[float] = mapped_column(Float)
    service_interval_hours: Mapped[float] = mapped_column(Float)
    last_service_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    commissioned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    readings: Mapped[list["SensorReading"]] = relationship(back_populates="asset")
    faults: Mapped[list["FaultRecord"]] = relationship(back_populates="asset")


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (UniqueConstraint("asset_id", "ts", name="uq_reading_asset_ts"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    minute_index: Mapped[int] = mapped_column(Integer, index=True)
    temperature_c: Mapped[float] = mapped_column(Float)
    vibration_mm_s: Mapped[float] = mapped_column(Float)
    pressure_bar: Mapped[float] = mapped_column(Float)
    load_pct: Mapped[float] = mapped_column(Float)
    fault_mode: Mapped[str] = mapped_column(String(32), default="none")
    fault_severity: Mapped[float] = mapped_column(Float, default=0.0)

    asset: Mapped[Asset] = relationship(back_populates="readings")


class FaultRecord(Base):
    __tablename__ = "fault_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    mode: Mapped[str] = mapped_column(String(32))
    onset_minute: Mapped[int] = mapped_column(Integer)
    severity: Mapped[float] = mapped_column(Float)
    stuck_channel: Mapped[str] = mapped_column(String(32), default="vibration_mm_s")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    asset: Mapped[Asset] = relationship(back_populates="faults")


class SimState(Base):
    __tablename__ = "sim_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seed: Mapped[int] = mapped_column(Integer)
    start_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    current_minute: Mapped[int] = mapped_column(Integer)


class ChannelBaseline(Base):
    __tablename__ = "channel_baselines"
    __table_args__ = (
        UniqueConstraint("asset_id", "channel", name="uq_baseline_asset_channel"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    channel: Mapped[str] = mapped_column(String(32))
    mean: Mapped[float] = mapped_column(Float)
    std: Mapped[float] = mapped_column(Float)
    median: Mapped[float] = mapped_column(Float)
    mad_scale: Mapped[float] = mapped_column(Float)
    sample_count: Mapped[int] = mapped_column(Integer)
    load_beta: Mapped[float] = mapped_column(Float, default=0.0)
    load_median: Mapped[float] = mapped_column(Float, default=0.0)
