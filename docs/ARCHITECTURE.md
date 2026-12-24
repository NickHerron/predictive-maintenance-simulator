# Architecture

The simulator, detectors, and maintenance rules run in Python. The browser is
an operator view over the HTTP API.

## Runtime

1. On first start the API creates the SQLite schema and seeds 48 hours of
   healthy one-minute readings for six catalog assets.
2. Each asset freezes a healthy baseline from the first 180 minutes, including
   a linear load adjustment for temperature, vibration, and pressure.
3. Advancing the clock writes new readings. Active fault injections change
   those later readings only.
4. After each seed or advance, the alert service scores every asset and upserts
   one alert per asset and rule.
5. The desk reads `/api/desk`, `/api/assets/{tag}/condition`, alerts, work
   orders, and history.

## Boundaries

- `simulator` owns generation and fault overlays.
- `analysis` owns features, rules, health, and the demo probability index.
  Pandas holds aligned windows and trend frames. SciPy fits the load coupling
  and the robust MAD scale.
- `services` owns persistence and workflow rules.
- `api` validates inputs and returns errors without writing partial workflow
  state when a command is rejected.
- The frontend never recomputes health or detector hits.

## Configuration

See `.env.example`. `PMS_DATABASE_URL` defaults to a local SQLite file.
`PMS_PLANT_TIMEZONE` defaults to `America/Chicago`. No secrets are required.
