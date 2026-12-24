# Data schema

SQLite is the local store. Timestamps are UTC. The operator interface displays
them in the plant timezone from `PMS_PLANT_TIMEZONE` (default `America/Chicago`).

## assets

One row per catalog machine.

| Column | Meaning |
| --- | --- |
| tag | Stable asset identifier, for example `P-101` |
| name | Display name |
| asset_class | Pump, compressor, motor, fan, or gearbox |
| location | Plant area |
| criticality | `high` or `medium` in the demo catalog |
| runtime_hours | Accumulated simulated runtime |
| hours_since_service | Hours since the last completed maintenance record |
| service_interval_hours | Nominal interval used as operating context |
| last_service_at | UTC timestamp of last service |
| commissioned_at | UTC timestamp |

## sensor_readings

One row per asset per simulated minute.

| Column | Unit |
| --- | --- |
| temperature_c | °C |
| vibration_mm_s | mm/s RMS |
| pressure_bar | bar |
| load_pct | % of nominal load |
| fault_mode | Simulator ground-truth label, `none` when healthy |
| fault_severity | Injected severity, `0` when healthy |

`(asset_id, ts)` is unique.

## fault_records

Active and cleared injectable faults. A new injection deactivates the previous
active fault on that asset.

## sim_state

Single row holding the seed, history start, and current minute index.

## channel_baselines

Frozen healthy statistics per asset and channel: mean, std, median, MAD scale,
sample count, and the load-adjustment coefficients used by the detectors.

Later milestones add alerts, work orders, and maintenance history.
