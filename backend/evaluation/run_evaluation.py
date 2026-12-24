"""Evaluate the statistical baseline on held-out seeded fault cases."""

from __future__ import annotations

import json
from pathlib import Path

from app.analysis.condition import assess_condition
from app.analysis.detectors import WINDOW, score_window
from app.analysis.features import baseline_from_series, fit_load_baseline
from app.simulator.engine import SensorSimulator
from app.simulator.faults import FaultInjection, FaultMode

from evaluation.cases import (
    ASSETS,
    BASELINE_MINUTES,
    CALIBRATION_SEED,
    DETECTION_BUDGET_MINUTES,
    EVALUATION_SEEDS,
    FAULT_CASES,
    FAULT_MINUTES,
    FAULT_ONSET,
    HEALTHY_MINUTES,
)

ROOT = Path(__file__).resolve().parents[2]
RESULTS_PATH = ROOT / "evaluation" / "results.json"
REPORT_PATH = ROOT / "docs" / "EVALUATION.md"


def freeze_baseline(tag: str, seed: int) -> dict:
    rows = SensorSimulator(seed=seed).history(tag, BASELINE_MINUTES)
    load = [row.load_pct for row in rows]
    baseline = {
        channel: fit_load_baseline([getattr(row, channel) for row in rows], load)
        for channel in ("temperature_c", "vibration_mm_s", "pressure_bar")
    }
    baseline["load_pct"] = baseline_from_series(load)
    return baseline


def window_at(rows, end: int) -> dict[str, list[float]]:
    chunk = rows[end - WINDOW : end]
    return {
        "temperature_c": [row.temperature_c for row in chunk],
        "vibration_mm_s": [row.vibration_mm_s for row in chunk],
        "pressure_bar": [row.pressure_bar for row in chunk],
        "load_pct": [row.load_pct for row in chunk],
    }


def first_detection(rows, baseline, onset: int, expected: tuple[str, ...]) -> dict:
    family_minute = None
    any_minute = None
    matched_rules: list[str] = []
    for end in range(max(WINDOW, onset + 1), len(rows) + 1):
        score = score_window(window_at(rows, end), baseline)
        inspect_hits = [
            hit for hit in score["hits"] if hit["severity"] in {"inspect", "stop"}
        ]
        if inspect_hits and any_minute is None:
            any_minute = end - 1
        family = [hit for hit in inspect_hits if hit["rule_id"] in expected]
        if family and family_minute is None:
            family_minute = end - 1
            matched_rules = [hit["rule_id"] for hit in family]
            break
    delay = None if family_minute is None else family_minute - onset
    return {
        "detected": family_minute is not None and delay is not None and delay <= DETECTION_BUDGET_MINUTES,
        "family_minute": family_minute,
        "any_inspect_minute": any_minute,
        "delay_minutes": delay,
        "matched_rules": matched_rules,
    }


def healthy_false_alarms(tag: str, seed: int) -> dict:
    rows = SensorSimulator(seed=seed).history(tag, HEALTHY_MINUTES)
    baseline = freeze_baseline(tag, seed)
    inspect_windows = 0
    watch_windows = 0
    scored = 0
    for end in range(BASELINE_MINUTES, HEALTHY_MINUTES + 1):
        score = score_window(window_at(rows, end), baseline)
        scored += 1
        if score["severity"] in {"inspect", "stop"}:
            inspect_windows += 1
        elif score["severity"] == "watch":
            watch_windows += 1
    assessment = assess_condition(rows, baseline, 400.0, 2000.0)
    return {
        "tag": tag,
        "seed": seed,
        "scored_windows": scored,
        "inspect_or_stop_windows": inspect_windows,
        "watch_windows": watch_windows,
        "final_health": assessment["health"]["health"],
        "final_severity": assessment["severity"],
    }


def run() -> dict:
    healthy = [
        healthy_false_alarms(tag, seed)
        for seed in EVALUATION_SEEDS
        for tag in ASSETS
    ]
    fault_rows = []
    for seed in EVALUATION_SEEDS:
        for tag in ASSETS:
            baseline = freeze_baseline(tag, seed)
            healthy_rows = SensorSimulator(seed=seed).history(tag, FAULT_MINUTES)
            healthy_health = assess_condition(healthy_rows, baseline, 400.0, 2000.0)["health"]["health"]
            for case in FAULT_CASES:
                rows = SensorSimulator(seed=seed).history(
                    tag,
                    FAULT_MINUTES,
                    FaultInjection(
                        mode=case.mode,
                        onset_minute=FAULT_ONSET,
                        severity=case.severity,
                    ),
                )
                detection = first_detection(rows, baseline, FAULT_ONSET, case.expected_rules)
                fault_health = assess_condition(rows, baseline, 402.0, 2000.0)["health"]["health"]
                fault_rows.append(
                    {
                        "seed": seed,
                        "tag": tag,
                        "mode": case.mode.value,
                        **detection,
                        "healthy_health": healthy_health,
                        "fault_health": fault_health,
                        "health_dropped": fault_health < healthy_health,
                    }
                )

    by_mode: dict[str, dict[str, float]] = {}
    for case in FAULT_CASES:
        rows = [row for row in fault_rows if row["mode"] == case.mode.value]
        detected = sum(1 for row in rows if row["detected"])
        delays = [row["delay_minutes"] for row in rows if row["delay_minutes"] is not None]
        by_mode[case.mode.value] = {
            "cases": len(rows),
            "detected": detected,
            "recall": detected / len(rows),
            "median_delay_minutes": sorted(delays)[len(delays) // 2] if delays else None,
            "health_drop_cases": sum(1 for row in rows if row["health_dropped"]),
        }

    inspect_windows = sum(row["inspect_or_stop_windows"] for row in healthy)
    scored_windows = sum(row["scored_windows"] for row in healthy)
    watch_windows = sum(row["watch_windows"] for row in healthy)
    tp = sum(1 for row in fault_rows if row["detected"])
    fn = len(fault_rows) - tp
    fp = sum(1 for row in healthy if row["inspect_or_stop_windows"] > 0)
    tn = len(healthy) - fp

    summary = {
        "calibration_seed": CALIBRATION_SEED,
        "evaluation_seeds": list(EVALUATION_SEEDS),
        "assets": list(ASSETS),
        "detection_budget_minutes": DETECTION_BUDGET_MINUTES,
        "healthy_series": len(healthy),
        "fault_cases": len(fault_rows),
        "confusion": {
            "true_positive_fault_cases": tp,
            "false_negative_fault_cases": fn,
            "false_positive_healthy_series": fp,
            "true_negative_healthy_series": tn,
        },
        "healthy_window_rates": {
            "scored_windows": scored_windows,
            "inspect_or_stop_windows": inspect_windows,
            "watch_windows": watch_windows,
            "inspect_or_stop_rate": inspect_windows / scored_windows,
            "watch_rate": watch_windows / scored_windows,
        },
        "by_mode": by_mode,
        "false_alarm_bound": {
            "inspect_or_stop_window_rate_max": 0.02,
            "passed": (inspect_windows / scored_windows) <= 0.02,
        },
        "notes": [
            "Labels are injected simulator faults, not field failures.",
            "Evaluation seeds are disjoint from calibration seed 42.",
            "A fault case counts as detected only if an expected inspect or stop rule fires within the delay budget.",
            "These figures describe the simulator, not a real plant.",
            "Held-out seeds change the noise draw. They do not change the injected fault mechanism, so recall here is not evidence of field accuracy.",
        ],
    }
    return {"summary": summary, "healthy": healthy, "faults": fault_rows}


def write_report(payload: dict) -> None:
    summary = payload["summary"]
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Evaluation on seeded fault cases",
        "",
        "This report scores the statistical baseline on held-out simulator runs.",
        "It is not a claim of field accuracy.",
        "",
        f"- Calibration seed: `{summary['calibration_seed']}`",
        f"- Evaluation seeds: `{', '.join(str(seed) for seed in summary['evaluation_seeds'])}`",
        f"- Assets: `{', '.join(summary['assets'])}`",
        f"- Detection budget: {summary['detection_budget_minutes']} simulated minutes after onset",
        "",
        "## Confusion counts",
        "",
        "| Outcome | Count |",
        "| --- | --- |",
        f"| Fault cases detected | {summary['confusion']['true_positive_fault_cases']} |",
        f"| Fault cases missed | {summary['confusion']['false_negative_fault_cases']} |",
        f"| Healthy series with any inspect/stop window | {summary['confusion']['false_positive_healthy_series']} |",
        f"| Healthy series with no inspect/stop window | {summary['confusion']['true_negative_healthy_series']} |",
        "",
        "## Healthy false-alarm rate",
        "",
        f"- Scored healthy windows: {summary['healthy_window_rates']['scored_windows']}",
        f"- Inspect or stop windows: {summary['healthy_window_rates']['inspect_or_stop_windows']}",
        f"- Watch windows: {summary['healthy_window_rates']['watch_windows']}",
        f"- Inspect/stop window rate: {summary['healthy_window_rates']['inspect_or_stop_rate']:.4f}",
        f"- Documented bound: inspect/stop window rate ≤ {summary['false_alarm_bound']['inspect_or_stop_window_rate_max']}",
        f"- Bound held: {'yes' if summary['false_alarm_bound']['passed'] else 'no'}",
        "",
        "## Recall by injected mode",
        "",
        "| Mode | Cases | Detected | Recall | Median delay (min) | Health dropped |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for mode, row in summary["by_mode"].items():
        delay = "—" if row["median_delay_minutes"] is None else str(row["median_delay_minutes"])
        lines.append(
            f"| {mode} | {row['cases']} | {row['detected']} | {row['recall']:.2f} | {delay} | {row['health_drop_cases']} |"
        )
    lines.extend(
        [
            "",
            "## Limits",
            "",
        ]
    )
    for note in summary["notes"]:
        lines.append(f"- {note}")
    lines.append("")
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    payload = run()
    write_report(payload)
    summary = payload["summary"]
    print(json.dumps(summary["confusion"], indent=2))
    print("inspect/stop window rate", summary["healthy_window_rates"]["inspect_or_stop_rate"])
    print("bound held", summary["false_alarm_bound"]["passed"])
    for mode, row in summary["by_mode"].items():
        print(mode, "recall", row["recall"], "delay", row["median_delay_minutes"])


if __name__ == "__main__":
    main()
