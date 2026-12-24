"""Optional Isolation Forest comparison against the statistical baseline.

The forest is trained only on healthy windows from calibration seed 42.
It is scored on the same held-out cases as the baseline. The product keeps
the statistical detector unless this comparison beats that baseline.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest

from app.analysis.detectors import WINDOW, score_window
from app.simulator.engine import SensorSimulator
from app.simulator.faults import FaultInjection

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
from evaluation.run_evaluation import freeze_baseline, window_at

ROOT = Path(__file__).resolve().parents[2]
RESULTS_PATH = ROOT / "evaluation" / "ml_comparison.json"
REPORT_PATH = ROOT / "docs" / "ML_COMPARISON.md"


def feature_vector(rows, baseline) -> np.ndarray:
    score = score_window(
        {
            "temperature_c": [row.temperature_c for row in rows],
            "vibration_mm_s": [row.vibration_mm_s for row in rows],
            "pressure_bar": [row.pressure_bar for row in rows],
            "load_pct": [row.load_pct for row in rows],
        },
        baseline,
    )
    values = []
    for channel in ("temperature_c", "vibration_mm_s", "pressure_bar"):
        feat = score["features"][channel]
        values.extend(
            [
                feat["robust_z"],
                feat["classic_z"],
                feat["ewma_z"],
                feat["std_ratio"],
            ]
        )
    return np.array(values, dtype=float)


def windows_from(rows, start_end: int, stop_end: int):
    for end in range(start_end, stop_end + 1):
        yield end, rows[end - WINDOW : end]


def train_forest():
    samples = []
    for tag in ASSETS:
        rows = SensorSimulator(seed=CALIBRATION_SEED).history(tag, HEALTHY_MINUTES)
        baseline = freeze_baseline(tag, CALIBRATION_SEED)
        for _end, chunk in windows_from(rows, BASELINE_MINUTES, HEALTHY_MINUTES):
            samples.append(feature_vector(chunk, baseline))
    forest = IsolationForest(
        n_estimators=200,
        contamination=0.02,
        random_state=CALIBRATION_SEED,
    )
    forest.fit(np.vstack(samples))
    return forest


def forest_flags(forest: IsolationForest, rows, baseline, start_end: int) -> list[tuple[int, bool]]:
    flags = []
    for end, chunk in windows_from(rows, start_end, len(rows)):
        pred = forest.predict(feature_vector(chunk, baseline).reshape(1, -1))[0]
        flags.append((end - 1, pred == -1))
    return flags


def run() -> dict:
    forest = train_forest()
    healthy_flags = 0
    healthy_windows = 0
    healthy_series_fp = 0
    for seed in EVALUATION_SEEDS:
        for tag in ASSETS:
            rows = SensorSimulator(seed=seed).history(tag, HEALTHY_MINUTES)
            baseline = freeze_baseline(tag, seed)
            flags = forest_flags(forest, rows, baseline, BASELINE_MINUTES)
            series_fp = any(flag for _minute, flag in flags)
            healthy_series_fp += int(series_fp)
            healthy_flags += sum(1 for _minute, flag in flags if flag)
            healthy_windows += len(flags)

    fault_detected = 0
    fault_cases = 0
    delays = []
    by_mode: dict[str, dict[str, int]] = {case.mode.value: {"cases": 0, "detected": 0} for case in FAULT_CASES}
    for seed in EVALUATION_SEEDS:
        for tag in ASSETS:
            baseline = freeze_baseline(tag, seed)
            for case in FAULT_CASES:
                rows = SensorSimulator(seed=seed).history(
                    tag,
                    FAULT_MINUTES,
                    FaultInjection(mode=case.mode, onset_minute=FAULT_ONSET, severity=case.severity),
                )
                flags = forest_flags(forest, rows, baseline, FAULT_ONSET + 1)
                hit_minute = next((minute for minute, flag in flags if flag), None)
                delay = None if hit_minute is None else hit_minute - FAULT_ONSET
                detected = delay is not None and delay <= DETECTION_BUDGET_MINUTES
                fault_cases += 1
                fault_detected += int(detected)
                by_mode[case.mode.value]["cases"] += 1
                by_mode[case.mode.value]["detected"] += int(detected)
                if delay is not None:
                    delays.append(delay)

    baseline = json.loads((ROOT / "evaluation" / "results.json").read_text(encoding="utf-8"))["summary"]
    ml_recall = fault_detected / fault_cases
    ml_fpr = healthy_flags / healthy_windows
    base_recall = baseline["confusion"]["true_positive_fault_cases"] / baseline["fault_cases"]
    base_fpr = baseline["healthy_window_rates"]["inspect_or_stop_rate"]
    beats = (ml_recall > base_recall) or (ml_recall == base_recall and ml_fpr < base_fpr)
    return {
        "trained_on": {
            "seed": CALIBRATION_SEED,
            "assets": list(ASSETS),
            "windows": "healthy only",
        },
        "evaluated_on_seeds": list(EVALUATION_SEEDS),
        "baseline": {
            "case_recall": base_recall,
            "healthy_inspect_or_stop_window_rate": base_fpr,
        },
        "isolation_forest": {
            "case_recall": ml_recall,
            "detected": fault_detected,
            "cases": fault_cases,
            "healthy_flag_window_rate": ml_fpr,
            "healthy_series_with_any_flag": healthy_series_fp,
            "median_delay_minutes": sorted(delays)[len(delays) // 2] if delays else None,
            "by_mode": by_mode,
        },
        "beats_baseline": beats,
        "ship_ml_detector": False if not beats else True,
        "decision": (
            "Isolation Forest beat the statistical baseline on held-out cases and may be offered as an optional overlay."
            if beats
            else "Isolation Forest did not beat the statistical baseline on the same held-out cases. The product detector remains the interpretable rules."
        ),
        "notes": [
            "The forest never trained on evaluation seeds 101, 202, or 303.",
            "Training and testing still share the same injected fault mechanisms, so this is not field accuracy.",
            "A higher recall with a worse false-alarm rate does not count as beating the baseline.",
        ],
    }


def write_report(payload: dict) -> None:
    RESULTS_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    ml = payload["isolation_forest"]
    base = payload["baseline"]
    lines = [
        "# Optional machine-learning comparison",
        "",
        payload["decision"],
        "",
        f"- Baseline case recall: {base['case_recall']:.3f}",
        f"- Baseline healthy inspect/stop window rate: {base['healthy_inspect_or_stop_window_rate']:.4f}",
        f"- Isolation Forest case recall: {ml['case_recall']:.3f}",
        f"- Isolation Forest healthy flag window rate: {ml['healthy_flag_window_rate']:.4f}",
        f"- Isolation Forest median delay: {ml['median_delay_minutes']} minutes",
        f"- Beat the baseline: {'yes' if payload['beats_baseline'] else 'no'}",
        f"- Shipped as the product detector: {'yes' if payload['ship_ml_detector'] else 'no'}",
        "",
        "## Limits",
        "",
    ]
    for note in payload["notes"]:
        lines.append(f"- {note}")
    lines.append("")
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    payload = run()
    write_report(payload)
    print(json.dumps({k: payload[k] for k in ("beats_baseline", "ship_ml_detector", "decision")}, indent=2))
    print("ml recall", payload["isolation_forest"]["case_recall"])
    print("ml fpr", payload["isolation_forest"]["healthy_flag_window_rate"])


if __name__ == "__main__":
    main()
