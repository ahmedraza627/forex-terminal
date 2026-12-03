"""Data-only audit trail and expanded market universe guards."""

from __future__ import annotations

import fx_config
from process_fx_session import annotate_history


def test_market_universe_is_expanded_and_config_driven():
    symbols = [item["symbol"] for item in fx_config.INSTRUMENTS]
    assert len(symbols) >= 7
    assert {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "XAUUSD"}.issubset(symbols)
    assert "CL" in fx_config.INTERMARKET_SYMBOLS
    assert "VIX" in fx_config.INTERMARKET_SYMBOLS


def test_annotate_history_computes_follow_through():
    history = [
        {
            "session_date": "2026-01-01",
            "generated_at_utc": "2026-01-01T00:00:00+00:00",
            "markets": [
                {"symbol": "EURUSD", "price": 1.10},
                {"symbol": "XAUUSD", "price": 2000.0},
            ],
        },
        {
            "session_date": "2026-01-02",
            "generated_at_utc": "2026-01-02T00:00:00+00:00",
            "markets": [
                {"symbol": "EURUSD", "price": 1.12},
                {"symbol": "XAUUSD", "price": 1980.0},
            ],
        },
    ]

    annotated = annotate_history(history)
    first = next(item for item in annotated if item["session_date"] == "2026-01-01")
    assert first["follow_through"]["next_session_date"] == "2026-01-02"
    changes = {row["symbol"]: row["change_pct"] for row in first["follow_through"]["markets"]}
    assert changes["EURUSD"] == 1.818
    assert changes["XAUUSD"] == -1.0
    last = next(item for item in annotated if item["session_date"] == "2026-01-02")
    assert last["follow_through"] is None
