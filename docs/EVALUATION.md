# Evaluation on seeded fault cases

This report scores the statistical baseline on held-out simulator runs.
It is not a claim of field accuracy.

- Calibration seed: `42`
- Evaluation seeds: `101, 202, 303`
- Assets: `P-101, C-310, G-507`
- Detection budget: 90 simulated minutes after onset

## Confusion counts

| Outcome | Count |
| --- | --- |
| Fault cases detected | 63 |
| Fault cases missed | 0 |
| Healthy series with any inspect/stop window | 3 |
| Healthy series with no inspect/stop window | 6 |

## Healthy false-alarm rate

- Scored healthy windows: 1629
- Inspect or stop windows: 3
- Watch windows: 4
- Inspect/stop window rate: 0.0018
- Documented bound: inspect/stop window rate ≤ 0.02
- Bound held: yes

## Recall by injected mode

| Mode | Cases | Detected | Recall | Median delay (min) | Health dropped |
| --- | --- | --- | --- | --- | --- |
| thermal_drift | 9 | 9 | 1.00 | 1.0 | 9 |
| vibration_spike | 9 | 9 | 1.00 | 0.0 | 9 |
| pressure_drop | 9 | 9 | 1.00 | 0.0 | 9 |
| variance_increase | 9 | 9 | 1.00 | 6.0 | 9 |
| bearing_wear | 9 | 9 | 1.00 | 2.0 | 9 |
| stuck_sensor | 9 | 9 | 1.00 | 28.0 | 9 |
| overload | 9 | 9 | 1.00 | 0.0 | 9 |

## Limits

- Labels are injected simulator faults, not field failures.
- Evaluation seeds are disjoint from calibration seed 42.
- A fault case counts as detected only if an expected inspect or stop rule fires within the delay budget.
- These figures describe the simulator, not a real plant.
- Held-out seeds change the noise draw. They do not change the injected fault mechanism, so recall here is not evidence of field accuracy.
