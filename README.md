# Predictive Maintenance Simulator

A local reliability desk for simulated industrial equipment. It generates
temperature, vibration, and pressure streams, stores the history, scores each
asset with interpretable statistical detectors, and turns persisted rule hits
into watch, inspect, or stop alerts and maintenance work.

This is a student portfolio simulator. It is **not** a certified maintenance
product, and it is **not** connected to a real plant.

## Why this exists

A supervisor needs to know which machine is drifting, which signal crossed
which rule, and what work is scheduled. The project starts with rolling
statistics, robust z-scores, EWMA, and multivariate rules. A machine-learning
model is allowed only if it beats that baseline on the same held-out labeled
faults. On this repository the Isolation Forest comparison did **not** beat
the baseline, so the product detector remains the statistical rules.

## What you can do

- Inspect a six-asset register with health, latest sensors, and hours since service.
- Open one asset and read temperature, vibration, and pressure traces.
- See which signal crossed which rule, with the observed value and threshold.
- Inject a simulated fault, advance the clock, and watch health and alerts change.
- Acknowledge alerts, schedule work, complete work, and read maintenance history.
- Read the health formula and the limits on the demo failure-probability index.

## Stack

- Python, NumPy, Pandas, SciPy, FastAPI, SQLite
- TypeScript, React, Vite, Apache ECharts
- No paid services

## Install

Python 3.12 and Node.js 22 were used to build this repository.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cd frontend && npm install && cd ..
cp .env.example .env
```

SQLite needs no separate database server. The API creates `data/maintenance.db`
and seeds 48 hours of healthy history on first start.

## Run

Terminal 1:

```bash
source .venv/bin/activate
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). The Vite server proxies
`/api` to the FastAPI process.

Helper scripts: `scripts/run-api.sh` and `scripts/run-web.sh`.

## Use

1. Start on the asset register. Health near 100 and an empty alert queue is the healthy seeded plant.
2. Open an asset. Inject a fault such as `bearing_wear`, then advance 60 or 90 minutes.
3. Read the rule list. Each hit names the signal, rule, value, and threshold.
4. Open the alert queue and acknowledge an inspect or stop alert. That suggests a work order.
5. Complete the work. History records the findings, hours since service reset, and the cleared fault.

Times are stored in UTC and shown in `America/Chicago`.

## Tests

```bash
source .venv/bin/activate
cd backend
pytest -q
```

The suite covers the simulator, history API, detectors, health direction,
alert de-duplication, maintenance completion, and the held-out evaluation bound.

To rebuild the evaluation report:

```bash
cd backend
python -m evaluation.run_evaluation
```

To reproduce the optional Isolation Forest comparison:

```bash
pip install -r backend/requirements-eval.txt
cd backend
python -m evaluation.ml_comparison
```

## Architecture

```text
Sensor simulator -> SQLite reading store
                         |
                         v
               load-adjusted feature windows
                         |
                         v
               statistical detectors -> health score
                         |                    |
                         +---- alerts <-------+
                         |
               work orders and maintenance history
Reliability desk reads assets, traces, alerts, and work.
```

Domain modules live under `backend/app/`:

- `simulator/` seeded streams and injectable faults
- `analysis/` features, detectors, health, probability
- `services/` storage, alerts, maintenance
- `api.py` HTTP boundary

The React desk is a separate frontend. Detector math does not live in the UI.

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md),
[docs/SCHEMA.md](docs/SCHEMA.md),
[docs/DETECTORS.md](docs/DETECTORS.md),
[docs/MAINTENANCE.md](docs/MAINTENANCE.md),
[docs/EVALUATION.md](docs/EVALUATION.md),
[docs/ML_COMPARISON.md](docs/ML_COMPARISON.md).

## Health score

```text
H = clip(100 - P_signal - P_ewma - P_variance - P_rule - P_service - P_severity, 0, 100)
```

The full term definitions are in [docs/DETECTORS.md](docs/DETECTORS.md) and on
the Methods page. Health is a teaching index for this simulator.

## Failure-probability index

The desk shows a demo index for the next 24 simulated hours:

```text
p = min(0.90, 0.03 + 0.82 * ((100 - H) / 100) ** 1.25)
```

It rises as health falls. It is **not** a calibrated probability that a real
machine will fail. Assumptions and limits are returned by the condition API
and shown in the interface.

## Evaluation

Held-out seeds `101`, `202`, and `303` are separate from calibration seed `42`.
On those runs the statistical baseline detected 63 of 63 injected fault cases
within 90 minutes. The healthy inspect/stop window rate was 0.0018, inside the
documented 0.02 bound. Those labels are simulator faults. Held-out seeds change
the noise, not the fault mechanism, so the recall is not field accuracy.

The Isolation Forest was trained on healthy windows from seed 42 and scored on
the same held-out cases. Recall was 0.984 and the healthy flag rate was 0.0221,
so it did not beat the baseline and is not shipped as the detector.

## Screenshots

Screenshots below are from the running local application.

![Asset register](docs/screenshots/register.png)
![Asset condition and rule explanations](docs/screenshots/asset-condition.png)
![Alert queue](docs/screenshots/alerts.png)
![Maintenance schedule and history](docs/screenshots/maintenance.png)

## Limitations

- All sensors, faults, health scores, and failure-index values are simulated.
- The system is not certified for maintenance, safety, or regulatory use.
- Fault modes are a small catalog: thermal drift, vibration spikes, pressure drop, variance increase, bearing wear, stuck sensor, and overload.
- Detector thresholds were set for this generator. A different machine or sensor scale would need a new baseline.
- The demo failure index is a monotonic transform of health, not a remaining-useful-life model.
- There is no multi-user authentication. The local demo is a single-operator desk.
- Completing work clears the injected fault by default so recovery is visible. A real repair would not be inferred that way.
- Isolation Forest is an evaluation comparison only.

## License

MIT. See [LICENSE](LICENSE).
