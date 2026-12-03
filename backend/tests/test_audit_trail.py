"""Universe guard and the post-snapshot audit trail."""

from __future__ import annotations

import fx_config
from process_fx_session import annotate_history


def test_universe_is_the_seven_majors_plus_gold_with_secondary_assets_configured():
    symbols = [pair["symbol"] for pair in fx_config.PAIRS]
    assert symbols == [
        "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD", "XAUUSD",
    ]
    assert [pair["symbol"] for pair in fx_config.FX_PAIRS] == symbols[:7]
    assert fx_config.PAIR_MAP["XAUUSD"]["cot"] == "GOLD"
    assert all(pair["secondary"] is False for pair in fx_config.PAIRS)
    # Secondary assets are fully configured but stay off the main view.
    assert {"XAGUSD", "CL", "BTCUSD", "ETHUSD"} <= set(fx_config.ASSET_MAP)
    assert all(fx_config.ASSET_MAP[s]["secondary"] for s in ("XAGUSD", "CL", "BTCUSD", "ETHUSD"))
    assert fx_config.FUTURES_SYMBOLS["EURUSD"] == "6E=F"
    assert fx_config.FUTURES_SYMBOLS["XAUUSD"] == "GC=F"
    assert fx_config.FUTURES_SYMBOLS["XAGUSD"] == "SI=F"
    assert fx_config.FUTURES_SYMBOLS["CL"] == "CL=F"
    assert fx_config.FUTURES_SYMBOLS["BTCUSD"] == "BTC=F"
    assert fx_config.FUTURES_SYMBOLS["ETHUSD"] == "ETH=F"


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
