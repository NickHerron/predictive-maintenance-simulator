"""Window features used by the statistical baseline.

Pandas holds the aligned channel windows. SciPy supplies the robust scale and
the load-coupling fit. NumPy remains the array layer underneath both.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

SENSOR_CHANNELS = ("temperature_c", "vibration_mm_s", "pressure_bar")
CONTEXT_CHANNELS = ("load_pct",)
MIN_SCALE = 1e-6


def as_array(values: list[float] | np.ndarray | pd.Series) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError("expected a non-empty 1-d series")
    return arr


def as_series(values: list[float] | np.ndarray | pd.Series) -> pd.Series:
    series = pd.Series(as_array(values), dtype=float)
    return series


def median_mad(values: np.ndarray) -> tuple[float, float]:
    series = as_series(values)
    median = float(series.median())
    scale = float(stats.median_abs_deviation(series.to_numpy(), scale="normal"))
    return median, max(scale, MIN_SCALE)


def classic_z(value: float, mean: float, std: float) -> float:
    scale = max(float(std), MIN_SCALE)
    return (float(value) - float(mean)) / scale


def robust_z(value: float, median: float, mad_scale: float) -> float:
    return (float(value) - float(median)) / max(float(mad_scale), MIN_SCALE)


def ewma_series(values: np.ndarray, lam: float, start: float | None = None) -> np.ndarray:
    if not 0.0 < lam <= 1.0:
        raise ValueError("lambda must be in (0, 1]")
    series = as_series(values)
    if start is None:
        return series.ewm(alpha=lam, adjust=False).mean().to_numpy()
    seeded = pd.concat([pd.Series([float(start)]), series], ignore_index=True)
    return seeded.ewm(alpha=lam, adjust=False).mean().to_numpy()[1:]


def ewma_sigma(baseline_std: float, lam: float) -> float:
    return max(float(baseline_std), MIN_SCALE) * np.sqrt(lam / (2.0 - lam))


def rolling_mean_std(values: np.ndarray) -> tuple[float, float]:
    series = as_series(values)
    mean = float(series.mean())
    std = float(series.std(ddof=1)) if len(series) > 1 else 0.0
    return mean, std


def baseline_from_series(values: np.ndarray) -> dict[str, float]:
    series = as_series(values)
    mean, std = rolling_mean_std(series.to_numpy())
    median, mad_scale = median_mad(series.to_numpy())
    return {
        "mean": mean,
        "std": max(std, MIN_SCALE),
        "median": median,
        "mad_scale": mad_scale,
        "minimum": float(series.min()),
        "maximum": float(series.max()),
        "count": int(series.size),
        "load_beta": 0.0,
        "load_median": 0.0,
    }


def fit_load_baseline(channel_values: np.ndarray, load_values: np.ndarray) -> dict[str, float]:
    """Freeze a healthy baseline after removing the linear load coupling.

    Temperature, vibration, and pressure all move with load in the simulator.
    Scoring the residual keeps a normal afternoon load rise from looking like a
    thermal fault.
    """

    frame = pd.DataFrame(
        {
            "channel": as_array(channel_values),
            "load": as_array(load_values),
        }
    )
    if len(frame) != len(channel_values) or frame["channel"].size != frame["load"].size:
        raise ValueError("channel and load series must be the same length")
    load_median = float(frame["load"].median())
    if float(frame["load"].var(ddof=0)) < MIN_SCALE:
        beta = 0.0
    else:
        fit = stats.linregress(frame["load"], frame["channel"])
        beta = float(fit.slope)
    residual = frame["channel"] - beta * (frame["load"] - load_median)
    stats_out = baseline_from_series(residual.to_numpy())
    stats_out["load_beta"] = beta
    stats_out["load_median"] = load_median
    stats_out["raw_median"] = float(frame["channel"].median())
    return stats_out


def load_adjust(values: np.ndarray, load_values: np.ndarray, stats: dict[str, float]) -> np.ndarray:
    frame = pd.DataFrame(
        {
            "channel": as_array(values),
            "load": as_array(load_values),
        }
    )
    beta = float(stats.get("load_beta", 0.0))
    load_median = float(stats.get("load_median", 0.0))
    return (frame["channel"] - beta * (frame["load"] - load_median)).to_numpy()
