# Detector baseline

The product detector is statistical and interpretable. Each alert, once alerts
exist, must cite a rule from this page.

## Baseline

For each asset and channel the service stores a healthy baseline from the first
180 seeded minutes, which are generated with no injected fault:

- mean and sample standard deviation
- median and MAD scale (`1.4826 * MAD`)

Temperature, vibration, and pressure are load-coupled in the simulator. Each
of those baselines is fit on the residual after a linear load adjustment
estimated from the same healthy window. Load itself is scored without that
adjustment.

Scoring uses the latest 30 one-minute readings.

## Rules

| Rule | Method | Watch | Inspect | Stop |
| --- | --- | --- | --- | --- |
| `robust_z_<channel>` | Robust z-score of the latest sample versus the healthy median and MAD | \|z\| ≥ 3.4 | \|z\| ≥ 5.0 | \|z\| ≥ 7.0 |
| `ewma_<channel>` | EWMA with λ = 0.2 versus healthy mean, limit L = 4.4 EWMA-sigma, and only if \|robust z\| ≥ 2.2 | \|z\| ≥ 4.4 | \|z\| ≥ 6.0 | \|z\| ≥ 7.4 |
| `rolling_variance_vibration` | Window std / baseline std | ≥ 2.4 | ≥ 3.2 | — |
| `stuck_<channel>` | Window std ≤ 12% of baseline std while other channels still vary | — | yes | — |
| `multivariate_bearing_wear` | Vibration robust z ≥ 3.0 and temperature robust z ≥ 2.2 | — | yes | stronger pair |
| `multivariate_pressure_loss` | Pressure robust z ≤ -3.0 and vibration or temperature elevated | — | yes | pressure z ≤ -5 |
| `multivariate_thermal_unexplained` | Temperature robust z ≥ 3.2 and \|load z\| < 2.4 | — | yes | temperature z ≥ 5.5 |

Classic z-scores are reported beside robust z-scores so a reviewer can see both.
They are not a separate trip rule.

## Persistence

Watch and inspect rules must fire on three consecutive windows before they
count as persisted hits. Stop-level hits count immediately. Persistence is the
first defense against alert floods.

## Health score

```
H = clip(100 - P_signal - P_ewma - P_variance - P_rule - P_service - P_severity, 0, 100)
P_signal = min(62, 4.2 * mean_i max(0, |robust_z_i| - 2))
P_ewma = 8 * (channels with |EWMA z| >= 4.4) / 3
P_variance = 8 * min(1, max(0, vibration_std_ratio - 1.8) / 2)
P_rule = 12 or 22 when a multivariate rule is persisted
P_service = min(8, 8 * hours_since_service / service_interval_hours)
P_severity = 0 / 4 / 14 / 24 for none / watch / inspect / stop
```

The same formula is returned by `GET /api/assets/{tag}/condition`.

## Failure-probability index

See `backend/app/analysis/probability.py`. The interface must label the figure
as a demo index, not a real-world prediction.
