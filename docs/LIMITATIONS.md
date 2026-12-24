# Limitations

- Simulated data only. No plant historian, PLC, or field sensor is connected.
- Not a certified predictive-maintenance or safety system.
- Health and the failure-probability index are documented demo formulas.
- Evaluation recall is measured on injected faults from the same generator
  family, with held-out noise seeds.
- Six assets and seven fault modes are enough to inspect the workflow. They
  are not a plant model.
- Single local operator. No authentication or authorization.
- SQLite is the local store. Concurrent multi-user writes are out of scope.
