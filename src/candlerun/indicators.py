"""Technical indicators, axis ticks, and financial number formatting."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np


def compute_sma(closes: Sequence[float], period: int) -> list[float | None]:
    """Compute Simple Moving Average (SMA). Returns None for warmup indices."""
    if period <= 0:
        raise ValueError("SMA period must be positive.")
    n = len(closes)
    result: list[float | None] = [None] * n
    if n < period:
        return result
    arr = np.asarray(closes, dtype=np.float64)
    csum = np.cumsum(arr)
    for i in range(period - 1, n):
        window_sum = csum[i] - (csum[i - period] if i >= period else 0.0)
        result[i] = float(window_sum / period)
    return result


def compute_ema(closes: Sequence[float], period: int) -> list[float | None]:
    """Compute Exponential Moving Average (EMA) seeded with initial SMA."""
    if period <= 0:
        raise ValueError("EMA period must be positive.")
    n = len(closes)
    result: list[float | None] = [None] * n
    if n < period:
        return result
    arr = np.asarray(closes, dtype=np.float64)
    k = 2.0 / (period + 1.0)
    ema = float(np.mean(arr[:period]))
    result[period - 1] = ema
    for i in range(period, n):
        ema = float(arr[i]) * k + ema * (1.0 - k)
        result[i] = ema
    return result


def compute_bollinger(
    closes: Sequence[float],
    period: int = 20,
    num_std: float = 2.0,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Compute Bollinger Bands (upper, middle, lower)."""
    if period <= 1:
        raise ValueError("Bollinger period must be > 1.")
    n = len(closes)
    upper: list[float | None] = [None] * n
    middle: list[float | None] = [None] * n
    lower: list[float | None] = [None] * n
    if n < period:
        return upper, middle, lower
    arr = np.asarray(closes, dtype=np.float64)
    for i in range(period - 1, n):
        window = arr[i - period + 1 : i + 1]
        mean = float(np.mean(window))
        std = float(np.std(window, ddof=0))
        middle[i] = mean
        upper[i] = mean + num_std * std
        lower[i] = mean - num_std * std
    return upper, middle, lower


def nice_ticks(vmin: float, vmax: float, count: int = 6) -> list[float]:
    """Generate clean, human-readable axis tick values within [vmin, vmax]."""
    if vmax <= vmin:
        return [vmin]
    span = vmax - vmin
    raw_step = span / max(1, count - 1)
    magnitude = 10.0 ** math.floor(math.log10(raw_step))
    residual = raw_step / magnitude
    if residual <= 1.2:
        step = 1.0 * magnitude
    elif residual <= 2.2:
        step = 2.0 * magnitude
    elif residual <= 2.8:
        step = 2.5 * magnitude
    elif residual <= 5.5:
        step = 5.0 * magnitude
    else:
        step = 10.0 * magnitude

    start = math.ceil(vmin / step) * step
    ticks: list[float] = []
    cur = start
    guard = 0
    while cur <= vmax + step * 1e-6 and guard < 32:
        ticks.append(round(cur, 8))
        cur += step
        guard += 1
    return ticks


def format_price(value: float, currency: str = "$") -> str:
    """Format a price with appropriate precision and comma separators."""
    abs_v = abs(value)
    if abs_v >= 1000:
        formatted = f"{value:,.1f}" if abs_v < 10000 else f"{value:,.0f}"
    elif abs_v >= 10:
        formatted = f"{value:,.2f}"
    elif abs_v >= 1:
        formatted = f"{value:,.3f}"
    else:
        formatted = f"{value:,.4f}"
    return f"{currency}{formatted}" if currency else formatted


def format_volume(value: float) -> str:
    """Format trading volume compactly (K, M, B)."""
    abs_v = abs(value)
    if abs_v >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f}B"
    if abs_v >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if abs_v >= 1_000:
        return f"{value / 1_000:.0f}K"
    return f"{value:.0f}"
