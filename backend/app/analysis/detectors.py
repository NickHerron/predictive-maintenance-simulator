"""Interpretable detector rules.

Each hit names the signal, the rule, the observed value, the threshold, and a
plain-language explanation. Thresholds were set on a calibration seed and are
checked on held-out seeds in the evaluation report.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .features import (
    SENSOR_CHANNELS,
    as_array,
    classic_z,
    ewma_series,
    ewma_sigma,
    load_adjust,
    robust_z,
    rolling_mean_std,
)

EWMA_LAMBDA = 0.2
EWMA_L = 4.4
WINDOW = 30
ROBUST_WATCH = 3.4
ROBUST_INSPECT = 5.0
ROBUST_STOP = 7.0
VARIANCE_WATCH = 2.4
VARIANCE_INSPECT = 3.2
STUCK_STD_RATIO = 0.12
PERSISTENCE = 3


@dataclass(frozen=True)
class DetectorHit:
    rule_id: str
    signal: str
    severity: str
    value: float
    threshold: float
    explanation: str

    def as_dict(self) -> dict:
        return asdict(self)


def _severity_from_abs_z(abs_z: float) -> str | None:
    if abs_z >= ROBUST_STOP:
        return "stop"
    if abs_z >= ROBUST_INSPECT:
        return "inspect"
    if abs_z >= ROBUST_WATCH:
        return "watch"
    return None


def _max_severity(hits: list[DetectorHit]) -> str | None:
    order = {"watch": 1, "inspect": 2, "stop": 3}
    if not hits:
        return None
    return max(hits, key=lambda hit: order[hit.severity]).severity


def score_window(
    window: dict[str, list[float] | np.ndarray],
    baseline: dict[str, dict[str, float]],
) -> dict:
    """Score one aligned window against a frozen healthy baseline."""

    series = {name: as_array(window[name]) for name in (*SENSOR_CHANNELS, "load_pct")}
    length = series["temperature_c"].size
    if length < 8:
        raise ValueError("window must contain at least 8 samples")
    for name, values in series.items():
        if values.size != length:
            raise ValueError("all channels must share the same window length")

    features: dict[str, dict[str, float]] = {}
    hits: list[DetectorHit] = []
    load_values = series["load_pct"]

    for channel in (*SENSOR_CHANNELS, "load_pct"):
        raw = series[channel]
        stats = baseline[channel]
        values = raw if channel == "load_pct" else load_adjust(raw, load_values, stats)
        latest_raw = float(raw[-1])
        latest = float(values[-1])
        mean, std = rolling_mean_std(values)
        raw_mean, raw_std = rolling_mean_std(raw)
        rz = robust_z(latest, stats["median"], stats["mad_scale"])
        cz = classic_z(latest, stats["mean"], stats["std"])
        ewma = ewma_series(values, EWMA_LAMBDA, start=stats["mean"])
        sigma_ewma = ewma_sigma(stats["std"], EWMA_LAMBDA)
        ewma_z = (float(ewma[-1]) - stats["mean"]) / max(sigma_ewma, 1e-6)
        features[channel] = {
            "latest": latest_raw,
            "adjusted_latest": latest,
            "rolling_mean": raw_mean,
            "rolling_std": raw_std,
            "adjusted_rolling_std": std,
            "classic_z": cz,
            "robust_z": rz,
            "ewma": float(ewma[-1]),
            "ewma_z": float(ewma_z),
            "std_ratio": std / max(stats["std"], 1e-6),
        }

    for channel in SENSOR_CHANNELS:
        feat = features[channel]
        unit = {
            "temperature_c": "°C",
            "vibration_mm_s": "mm/s RMS",
            "pressure_bar": "bar",
        }[channel]
        severity = _severity_from_abs_z(abs(feat["robust_z"]))
        if severity:
            direction = "above" if feat["robust_z"] > 0 else "below"
            hits.append(
                DetectorHit(
                    rule_id=f"robust_z_{channel}",
                    signal=channel,
                    severity=severity,
                    value=round(feat["robust_z"], 3),
                    threshold=ROBUST_WATCH if severity == "watch" else (
                        ROBUST_INSPECT if severity == "inspect" else ROBUST_STOP
                    ),
                    explanation=(
                        f"{channel} latest {feat['latest']:.3f} {unit} is {direction} "
                        f"the healthy median by robust z={feat['robust_z']:.2f} "
                        f"(classic z={feat['classic_z']:.2f})."
                    ),
                )
            )

        # EWMA trips only when the latest residual is also away from the
        # healthy median. That keeps a slow leftover drift from opening alerts
        # on an otherwise quiet machine.
        if abs(feat["ewma_z"]) >= EWMA_L and abs(feat["robust_z"]) >= 2.2:
            ewma_sev = "inspect" if abs(feat["ewma_z"]) >= EWMA_L + 1.6 else "watch"
            if abs(feat["ewma_z"]) >= EWMA_L + 3.0:
                ewma_sev = "stop"
            hits.append(
                DetectorHit(
                    rule_id=f"ewma_{channel}",
                    signal=channel,
                    severity=ewma_sev,
                    value=round(feat["ewma_z"], 3),
                    threshold=EWMA_L,
                    explanation=(
                        f"{channel} EWMA (λ={EWMA_LAMBDA}) is {feat['ewma']:.3f} {unit}, "
                        f"{feat['ewma_z']:.2f} EWMA-sigma from the healthy mean "
                        f"(limit L={EWMA_L})."
                    ),
                )
            )

    vib = features["vibration_mm_s"]
    if vib["std_ratio"] >= VARIANCE_WATCH:
        sev = "inspect" if vib["std_ratio"] >= VARIANCE_INSPECT else "watch"
        hits.append(
            DetectorHit(
                rule_id="rolling_variance_vibration",
                signal="vibration_mm_s",
                severity=sev,
                value=round(vib["std_ratio"], 3),
                threshold=VARIANCE_WATCH,
                explanation=(
                    f"Vibration rolling std is {vib['rolling_std']:.3f} mm/s, "
                    f"{vib['std_ratio']:.2f}× the healthy baseline std."
                ),
            )
        )

    for channel in SENSOR_CHANNELS:
        feat = features[channel]
        others_move = any(
            features[other]["std_ratio"] >= 0.45
            for other in SENSOR_CHANNELS
            if other != channel
        )
        if feat["rolling_std"] <= baseline[channel]["std"] * STUCK_STD_RATIO and others_move:
            hits.append(
                DetectorHit(
                    rule_id=f"stuck_{channel}",
                    signal=channel,
                    severity="inspect",
                    value=round(feat["rolling_std"], 5),
                    threshold=round(baseline[channel]["std"] * STUCK_STD_RATIO, 5),
                    explanation=(
                        f"{channel} rolling std collapsed to {feat['rolling_std']:.4f} "
                        f"while the other channels still vary, which matches a stuck sensor."
                    ),
                )
            )

    temp_z = features["temperature_c"]["robust_z"]
    vib_z = features["vibration_mm_s"]["robust_z"]
    press_z = features["pressure_bar"]["robust_z"]
    load_z = features["load_pct"]["robust_z"]

    if vib_z >= 3.0 and temp_z >= 2.2:
        sev = "stop" if vib_z >= 5.0 and temp_z >= 3.5 else "inspect"
        hits.append(
            DetectorHit(
                rule_id="multivariate_bearing_wear",
                signal="vibration_mm_s+temperature_c",
                severity=sev,
                value=round(min(vib_z, temp_z), 3),
                threshold=2.2,
                explanation=(
                    f"Vibration robust z={vib_z:.2f} and temperature robust z={temp_z:.2f} "
                    f"rose together, the documented bearing-wear pattern."
                ),
            )
        )

    if press_z <= -3.0 and (vib_z >= 2.0 or temp_z >= 2.0):
        hits.append(
            DetectorHit(
                rule_id="multivariate_pressure_loss",
                signal="pressure_bar",
                severity="inspect" if press_z > -5.0 else "stop",
                value=round(press_z, 3),
                threshold=-3.0,
                explanation=(
                    f"Pressure robust z={press_z:.2f} fell while vibration z={vib_z:.2f} "
                    f"or temperature z={temp_z:.2f} rose."
                ),
            )
        )

    if temp_z >= 3.2 and abs(load_z) < 2.4:
        hits.append(
            DetectorHit(
                rule_id="multivariate_thermal_unexplained",
                signal="temperature_c",
                severity="inspect" if temp_z < 5.5 else "stop",
                value=round(temp_z, 3),
                threshold=3.2,
                explanation=(
                    f"Temperature robust z={temp_z:.2f} rose without a matching load "
                    f"shift (load robust z={load_z:.2f})."
                ),
            )
        )

    return {
        "features": features,
        "hits": [hit.as_dict() for hit in hits],
        "severity": _max_severity(hits),
        "window_size": length,
    }


def persisted_hits(
    window_scores: list[dict],
    required: int = PERSISTENCE,
) -> list[dict]:
    """Keep a rule only if it fired on the last `required` windows."""

    if len(window_scores) < required:
        latest = window_scores[-1]["hits"] if window_scores else []
        return latest
    recent = window_scores[-required:]
    counts: dict[str, int] = {}
    latest_by_rule = {hit["rule_id"]: hit for hit in recent[-1]["hits"]}
    for score in recent:
        for hit in score["hits"]:
            counts[hit["rule_id"]] = counts.get(hit["rule_id"], 0) + 1
    kept = []
    for rule_id, hit in latest_by_rule.items():
        # Stop-level hits do not wait for the full persistence count.
        needed = 1 if hit["severity"] == "stop" else required
        if counts.get(rule_id, 0) >= needed:
            kept.append(hit)
    return kept
