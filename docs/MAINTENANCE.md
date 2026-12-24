# Alerts and maintenance

## Alert rules

- One open or acknowledged alert exists per asset and detector rule.
- A later hit on the same rule updates that alert. It does not insert another row.
- Watch and inspect rules must persist for three windows before they can open an alert.
- An acknowledged alert clears after 10 quiet evaluations.
- Completing maintenance can clear remaining alerts on that asset.

Severities are `watch`, `inspect`, and `stop`.

## Maintenance completion

1. The work order must be `scheduled` or `in_progress`.
2. Completion writes one `maintenance_records` row.
3. `hours_since_service` resets to 0.
4. By default, active alerts on the asset are cleared and the injected fault is cleared so the demo can show recovery.
5. The history row stores the findings and any cleared fault mode.
