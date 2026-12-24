from evaluation.cases import CALIBRATION_SEED, EVALUATION_SEEDS
from evaluation.run_evaluation import run


def test_evaluation_seeds_are_held_out():
    assert CALIBRATION_SEED not in EVALUATION_SEEDS


def test_baseline_detects_held_out_faults_within_bound():
    payload = run()
    summary = payload["summary"]
    assert summary["fault_cases"] == 3 * 3 * 7
    assert summary["confusion"]["true_positive_fault_cases"] >= 50
    assert summary["false_alarm_bound"]["passed"] is True
    assert all(row["health_dropped"] for row in payload["faults"] if row["detected"])
