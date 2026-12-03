"""Shared deterministic fixtures. No network access is used anywhere."""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _business_days(count: int, end: date | None = None) -> list[str]:
    end = end or date(2026, 6, 12)
    days: list[str] = []
    cursor = end
    while len(days) < count:
        if cursor.weekday() < 5:
            days.append(cursor.isoformat())
        cursor -= timedelta(days=1)
    return list(reversed(days))


@pytest.fixture
def hawkish_macro_rows() -> list[dict]:
    days = _business_days(40)
    rows = []
    for i, day in enumerate(days):
        ten = 3.60 + i * 0.02          # +80bp over the window
        two = 4.20 - i * 0.005         # front end pinned/falling -> steepening
        rows.append(
            {
                "obs_date": day,
                "dgs10": round(ten, 3),
                "dgs2": round(two, 3),
                "fedfunds": 4.50 + (0.25 if i >= 30 else 0.0),
                "spread_10y2y": round(ten - two, 3),
                "source": "TEST",
            }
        )
    return rows


@pytest.fixture
def dovish_macro_rows(hawkish_macro_rows) -> list[dict]:
    rows = []
    for i, row in enumerate(reversed(hawkish_macro_rows)):
        ten = 4.40 - i * 0.02
        two = 4.05 + i * 0.005
        rows.append(
            {
                **row,
                "dgs10": round(ten, 3),
                "dgs2": round(two, 3),
                "fedfunds": 4.50 - (0.25 if i >= 30 else 0.0),
                "spread_10y2y": round(ten - two, 3),
            }
        )
    return rows


def _cot_history(end_net: float, weeks: int = 60, start_net: float = 120_000.0) -> list[dict]:
    days = _business_days(weeks, end=date(2026, 6, 12))[::1]
    rows = []
    step = (end_net - start_net) / (weeks - 1)
    for i, day in enumerate(days):
        net = start_net + step * i
        rows.append(
            {
                "report_date": day,
                "market": "EUR",
                "contract_name": "EURO FX - CHICAGO MERCANTILE EXCHANGE",
                "commercial_net": -net,
                "noncomm_net": round(net, 2),
                "noncomm_long": 0.0,
                "noncomm_short": 0.0,
                "open_interest": 500_000.0,
            }
        )
    return rows


@pytest.fixture
def bearish_usd_cot() -> dict[str, list[dict]]:
    """Speculators heavily short EUR/GBP/GOLD and long DXY."""
    return {
        "EUR": _cot_history(end_net=1_000.0),
        "GBP": _cot_history(end_net=2_000.0),
        "GOLD": _cot_history(end_net=5_000.0),
        "DXY": _cot_history(end_net=-1_000.0, start_net=-60_000.0),
    }


@pytest.fixture
def bullish_usd_cot() -> dict[str, list[dict]]:
    """Speculators heavily long EUR/GBP/GOLD and short DXY."""
    return {
        "EUR": _cot_history(end_net=160_000.0, start_net=120_000.0),
        "GBP": _cot_history(end_net=130_000.0, start_net=120_000.0),
        "GOLD": _cot_history(end_net=210_000.0, start_net=200_000.0),
        "DXY": _cot_history(end_net=-60_000.0, start_net=40_000.0),
    }


def _series(symbol: str, closes: list[float], end: date | None = None) -> list[dict]:
    """Daily bars that end on the fixed test as-of date (2026-06-12)."""
    end = end or date(2026, 6, 12)
    start = end - timedelta(days=len(closes) - 1)
    bars = []
    for i, close in enumerate(closes):
        day = start + timedelta(days=i)
        bars.append(
            {
                "obs_date": day.isoformat(),
                "symbol": symbol,
                "open": round(close - 0.1, 4),
                "high": round(close * 1.004, 4),
                "low": round(close * 0.996, 4),
                "close": round(close, 4),
                "volume": 1_000.0,
            }
        )
    return bars


@pytest.fixture
def strong_usd_prices() -> dict[str, list[dict]]:
    dxy = _series("DXY", [100 + i * 0.25 for i in range(120)])       # +30% trend
    spx = _series("SPX", [5000 + i * 2 for i in range(120)])          # mild risk-on
    vix = _series("VIX", [15.0] * 120)
    gold = _series("XAUUSD", [2400 - i * 3 for i in range(120)])      # falling
    eurusd = _series("EURUSD", [1.10 - i * 0.0005 for i in range(120)])
    gbpusd = _series("GBPUSD", [1.28 - i * 0.0006 for i in range(120)])
    return {"DXY": dxy, "SPX": spx, "VIX": vix, "XAUUSD": gold, "EURUSD": eurusd, "GBPUSD": gbpusd}


@pytest.fixture
def weak_usd_prices() -> dict[str, list[dict]]:
    dxy = _series("DXY", [120 - i * 0.25 for i in range(120)])
    spx = _series("SPX", [5000 + i * 3 for i in range(120)])
    vix = _series("VIX", [14.0] * 120)
    gold = _series("XAUUSD", [2000 + i * 4 for i in range(120)])
    eurusd = _series("EURUSD", [1.05 + i * 0.0008 for i in range(120)])
    gbpusd = _series("GBPUSD", [1.22 + i * 0.0009 for i in range(120)])
    return {"DXY": dxy, "SPX": spx, "VIX": vix, "XAUUSD": gold, "EURUSD": eurusd, "GBPUSD": gbpusd}


@pytest.fixture
def quiet_calendar() -> list[dict]:
    """One high-impact USD release far in the future (no lock at test time)."""
    return [
        {
            "event_id": "nfp",
            "event_time_utc": "2026-06-05T12:30:00+00:00",
            "event_time_pkt": "2026-06-05 17:30",
            "currency": "USD",
            "impact": "High",
            "title": "Non-Farm Employment Change",
            "forecast": "180K",
            "previous": "175K",
        }
    ]


@pytest.fixture
def locked_calendar() -> list[dict]:
    return [
        {
            "event_id": "cpi",
            "event_time_utc": "2026-06-05T12:30:00+00:00",
            "event_time_pkt": "2026-06-05 17:30",
            "currency": "USD",
            "impact": "High",
            "title": "CPI m/m",
            "forecast": "0.3%",
            "previous": "0.2%",
        }
    ]


@pytest.fixture
def lock_moment() -> datetime:
    return datetime(2026, 6, 5, 12, 40, tzinfo=timezone.utc)  # 10 min after release


def make_layers(
    l1: float = 0.0,
    l2: float = 0.0,
    l3: float = 0.0,
    news_lock: bool = False,
    available: tuple[bool, bool, bool] = (True, True, True),
    stale: tuple[bool, bool, bool] = (False, False, False),
) -> dict[int, dict]:
    """Build a layer stack with explicit USD biases for scoring tests."""
    from fx_config import LAYER_TITLES, LAYER_WEIGHTS

    biases = {1: l1, 2: l2, 3: l3, 4: 0.0}
    layers: dict[int, dict] = {}
    for n in (1, 2, 3, 4):
        layers[n] = {
            "layer": n,
            "title": LAYER_TITLES[n],
            "weight": LAYER_WEIGHTS[n],
            "usd_bias": biases[n],
            "label": "TEST",
            "available": available[n - 1] if n <= 3 else True,
            "stale": stale[n - 1] if n <= 3 else False,
            "detail": {},
            "summary": "test layer",
        }
    layers[4]["news_lock"] = news_lock
    layers[4]["detail"] = {
        "lock": {"active": news_lock, "until_utc": "2026-06-05T13:00:00+00:00" if news_lock else None},
        "next": None,
    }
    return layers
