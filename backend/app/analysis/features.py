"""Window features used by the statistical baseline.

All functions are pure. They operate on 1-d NumPy arrays of one channel.
"""

from __future__ import annotations

import numpy as np

SENSOR_CHANNELS = ("temperature_c", "vibration_mm_s", "pressure_bar")
CONTEXT_CHANNELS = ("load_pct",)
MAD_SCALE = 1.4826
MIN_SCALE = 1e-6


def as_array(values: list[float] | np.ndarray) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError("expected a non-empty 1-d series")
    return arr


def median_mad(values: np.ndarray) -> tuple[float, float]:
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    scale = max(MAD_SCALE * mad, MIN_SCALE)
    return median, scale


def classic_z(value: float, mean: float, std: float) -> float:
    scale = max(float(std), MIN_SCALE)
    return (float(value) - float(mean)) / scale


def robust_z(value: float, median: float, mad_scale: float) -> float:
    return (float(value) - float(median)) / max(float(mad_scale), MIN_SCALE)


def ewma_series(values: np.ndarray, lam: float, start: float | None = None) -> np.ndarray:
    if not 0.0 < lam <= 1.0:
        raise ValueError("lambda must be in (0, 1]")
    out = np.empty_like(values, dtype=float)
    prev = float(values[0] if start is None else start)
    for i, value in enumerate(values):
        prev = lam * float(value) + (1.0 - lam) * prev
        out[i] = prev
    return out


def ewma_sigma(baseline_std: float, lam: float) -> float:
    return max(float(baseline_std), MIN_SCALE) * np.sqrt(lam / (2.0 - lam))


def rolling_mean_std(values: np.ndarray) -> tuple[float, float]:
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if values.size > 1 else 0.0
    return mean, std


def baseline_from_series(values: np.ndarray) -> dict[str, float]:
    values = as_array(values)
    mean, std = rolling_mean_std(values)
    median, mad_scale = median_mad(values)
    return {
        "mean": mean,
        "std": max(std, MIN_SCALE),
        "median": median,
        "mad_scale": mad_scale,
        "minimum": float(values.min()),
        "maximum": float(values.max()),
        "count": int(values.size),
        "load_beta": 0.0,
        "load_median": 0.0,
    }


def fit_load_baseline(channel_values: np.ndarray, load_values: np.ndarray) -> dict[str, float]:
    """Freeze a healthy baseline after removing the linear load coupling.

    Temperature, vibration, and pressure all move with load in the simulator.
    Scoring the residual keeps a normal afternoon load rise from looking like a
    thermal fault.
    """

    channel_values = as_array(channel_values)
    load_values = as_array(load_values)
    if channel_values.size != load_values.size:
        raise ValueError("channel and load series must be the same length")
    load_median = float(np.median(load_values))
    centered_load = load_values - load_median
    variance = float(np.dot(centered_load, centered_load))
    if variance < MIN_SCALE:
        beta = 0.0
    else:
        beta = float(np.dot(centered_load, channel_values - np.median(channel_values)) / variance)
    residual = channel_values - beta * (load_values - load_median)
    stats = baseline_from_series(residual)
    stats["load_beta"] = beta
    stats["load_median"] = load_median
    stats["raw_median"] = float(np.median(channel_values))
    return stats


def load_adjust(values: np.ndarray, load_values: np.ndarray, stats: dict[str, float]) -> np.ndarray:
    values = as_array(values)
    load_values = as_array(load_values)
    beta = float(stats.get("load_beta", 0.0))
    load_median = float(stats.get("load_median", 0.0))
    return values - beta * (load_values - load_median)
