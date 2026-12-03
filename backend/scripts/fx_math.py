"""Pure numeric helpers used by the sync layers, the desk engine and tests."""

from __future__ import annotations

from typing import Iterable, Sequence

import fx_config as cfg


def clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def safe_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if text in ("", ".", "-", "N/A", "n/a", "null", "None"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def pct_change(values: Sequence[float], periods: int) -> float:
    """Percent change between the last value and `periods` bars earlier."""
    clean = [v for v in values if v is not None]
    if len(clean) <= periods or clean[-1 - periods] == 0:
        return 0.0
    base = clean[-1 - periods]
    return round((clean[-1] - base) / abs(base) * 100.0, 4)


def mean(values: Iterable[float]) -> float:
    items = [v for v in values if v is not None]
    if not items:
        return 0.0
    return sum(items) / len(items)


def cot_index(values: Sequence[float], current: float | None = None, window: int = None) -> float:
    """52-week COT Index percentile (0-100) of net positioning.

    Uses the trailing `window` observations (inclusive of the current week).
    A flat series returns 50.0 (no positional information).
    """
    window = window or cfg.COT_INDEX_WINDOW
    series = [v for v in values if v is not None][-window:]
    if not series:
        return 50.0
    current = series[-1] if current is None else current
    low, high = min(series), max(series)
    if high - low <= 1e-9:
        return 50.0
    return round(clamp((current - low) / (high - low) * 100.0, 0.0, 100.0), 1)


def percentile_rank(values: Sequence[float], current: float | None = None) -> float:
    """Percent of observations at or below `current` (0-100)."""
    series = [v for v in values if v is not None]
    if not series:
        return 50.0
    current = series[-1] if current is None else current
    below = sum(1 for v in series if v <= current)
    return round(below / len(series) * 100.0, 1)


def cot_flag(index: float, net_position: float | None = None) -> str:
    """Crowding label that cannot contradict the net position direction.

    ``net_position`` may be passed positionally or as ``net_position=``.
    With no net position the historical behaviour is preserved.
    """
    if net_position is None:
        if index >= cfg.COT_CROWDED_HIGH:
            return "CROWDED LONG"
        if index <= cfg.COT_CROWDED_LOW:
            return "CROWDED SHORT"
        return "BALANCED"
    net = float(net_position)
    if index >= cfg.COT_CROWDED_HIGH:
        return "CROWDED LONG" if net >= 0 else "LIGHT SHORT"
    if index <= cfg.COT_CROWDED_LOW:
        return "CROWDED SHORT" if net <= 0 else "LIGHT LONG"
    return "BALANCED"


def round_or_none(value: float | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    return round(value, digits)
