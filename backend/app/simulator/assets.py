"""Asset register catalog for the simulated reliability desk.

These are fictional plant assets. Baselines are engineering-scale demo values,
not measurements from a real machine.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AssetSpec:
    tag: str
    name: str
    asset_class: str
    location: str
    criticality: str
    temperature_c: float
    vibration_mm_s: float
    pressure_bar: float
    load_pct: float
    temperature_noise: float
    vibration_noise: float
    pressure_noise: float
    load_noise: float
    runtime_hours: float
    service_interval_hours: float


ASSET_CATALOG: tuple[AssetSpec, ...] = (
    AssetSpec(
        tag="P-101",
        name="Boiler feed pump",
        asset_class="centrifugal_pump",
        location="Utilities / Bay A",
        criticality="high",
        temperature_c=62.0,
        vibration_mm_s=1.80,
        pressure_bar=12.4,
        load_pct=74.0,
        temperature_noise=0.35,
        vibration_noise=0.08,
        pressure_noise=0.06,
        load_noise=1.4,
        runtime_hours=18420.0,
        service_interval_hours=2000.0,
    ),
    AssetSpec(
        tag="P-204",
        name="Cooling water pump",
        asset_class="centrifugal_pump",
        location="Utilities / Bay A",
        criticality="medium",
        temperature_c=48.5,
        vibration_mm_s=1.45,
        pressure_bar=4.6,
        load_pct=68.0,
        temperature_noise=0.30,
        vibration_noise=0.07,
        pressure_noise=0.05,
        load_noise=1.6,
        runtime_hours=9620.0,
        service_interval_hours=2500.0,
    ),
    AssetSpec(
        tag="C-310",
        name="Plant air compressor",
        asset_class="reciprocating_compressor",
        location="Compressor house",
        criticality="high",
        temperature_c=81.0,
        vibration_mm_s=3.10,
        pressure_bar=7.8,
        load_pct=71.0,
        temperature_noise=0.45,
        vibration_noise=0.12,
        pressure_noise=0.08,
        load_noise=1.8,
        runtime_hours=22110.0,
        service_interval_hours=1500.0,
    ),
    AssetSpec(
        tag="M-118",
        name="Mill drive motor",
        asset_class="induction_motor",
        location="Mill / Line 2",
        criticality="high",
        temperature_c=58.0,
        vibration_mm_s=1.25,
        pressure_bar=2.4,
        load_pct=79.0,
        temperature_noise=0.40,
        vibration_noise=0.06,
        pressure_noise=0.04,
        load_noise=2.0,
        runtime_hours=14330.0,
        service_interval_hours=3000.0,
    ),
    AssetSpec(
        tag="F-422",
        name="Baghouse exhaust fan",
        asset_class="centrifugal_fan",
        location="Dust collection",
        criticality="medium",
        temperature_c=41.0,
        vibration_mm_s=2.20,
        pressure_bar=1.15,
        load_pct=63.0,
        temperature_noise=0.28,
        vibration_noise=0.10,
        pressure_noise=0.03,
        load_noise=1.5,
        runtime_hours=11880.0,
        service_interval_hours=1800.0,
    ),
    AssetSpec(
        tag="G-507",
        name="Conveyor gearbox",
        asset_class="helical_gearbox",
        location="Packaging / Line 4",
        criticality="medium",
        temperature_c=54.0,
        vibration_mm_s=2.05,
        pressure_bar=1.80,
        load_pct=66.0,
        temperature_noise=0.32,
        vibration_noise=0.09,
        pressure_noise=0.04,
        load_noise=1.7,
        runtime_hours=8750.0,
        service_interval_hours=2200.0,
    ),
)


def get_asset_spec(tag: str) -> AssetSpec:
    for spec in ASSET_CATALOG:
        if spec.tag == tag:
            return spec
    raise KeyError(f"Unknown asset tag: {tag}")
