"""Priority & timeframe brief generation (data-only, no trade signals)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import priority_brief
from process_fx_session import build_snapshot


def test_build_priority_brief_from_layer_stack():
    # Minimal layer stack built inline to avoid conftest coupling.
    layers = {
        1: {
            "layer": 1,
            "title": "Macro / Rate Differential",
            "weight": 0.3,
            "usd_bias": 0.6,
            "label": "HAWKISH / USD BULLISH",
            "available": True,
            "stale": False,
            "detail": {
                "as_of": "2026-06-12",
                "dgs10": 4.4,
                "dgs2": 4.1,
                "spread_10y2y": 0.3,
                "ten_year_chg_bp": 30.0,
                "source": "TEST",
            },
            "summary": "test",
        },
        2: {
            "layer": 2,
            "title": "CFTC Positioning",
            "weight": 0.25,
            "usd_bias": 0.4,
            "label": "SPECS LONG USD",
            "available": True,
            "stale": False,
            "detail": {
                "as_of": "2026-06-12",
                "markets": {
                    "EUR": {
                        "market": "EUR",
                        "contract_name": "EURO FX",
                        "report_date": "2026-06-12",
                        "noncomm_net": 1000.0,
                        "net_change_wow": -50000.0,
                        "cot_index": 10.0,
                        "extreme": "LIGHT LONG",
                    }
                },
            },
            "summary": "test",
        },
        3: {
            "layer": 3,
            "title": "Intermarket Regime",
            "weight": 0.3,
            "usd_bias": 0.5,
            "label": "DXY BULLISH",
            "available": True,
            "stale": False,
            "detail": {
                "regime": "RISK-ON",
                "dxy_alignment": "DXY BULLISH",
                "dxy_close": 105.0,
                "dxy_change_1d_pct": 0.2,
                "dxy_change_20d_pct": 2.5,
                "spx_change_20d_pct": 1.0,
                "vix": 15.0,
                "vix_change_1d_pct": -1.0,
                "vix_change_20d_pct": -5.0,
                "atr14": 0.5,
                "atr_state": "NORMAL",
            },
            "summary": "test",
        },
        4: {
            "layer": 4,
            "title": "Event Risk",
            "weight": 0.15,
            "usd_bias": 0.0,
            "label": "CLEAR",
            "available": True,
            "stale": False,
            "news_lock": False,
            "detail": {"lock": {"active": False}, "next": None},
            "summary": "test",
        },
    }

    brief = priority_brief.build_priority_brief(
        layers,
        regime="RISK-ON",
        atr_state="NORMAL",
        session_label="LONDON KILLZONE",
        markets=[
            {"symbol": "EURUSD", "name": "Euro / US Dollar", "class": "FX MAJOR", "price": 1.08, "change_pct_1d": -0.5, "change_pct_20d": -2.0},
            {"symbol": "XAUUSD", "name": "Gold", "class": "METAL", "price": 2300.0, "change_pct_1d": 1.2, "change_pct_20d": 3.0},
        ],
    )

    assert "focus_priority" in brief
    assert len(brief["focus_priority"]) == 2
    assert brief["focus_priority"][0]["symbol"] in {"EURUSD", "XAUUSD"}
    assert isinstance(brief["short_term"], str) and brief["short_term"]
    assert isinstance(brief["medium_term"], str) and brief["medium_term"]
    assert isinstance(brief["long_term"], str) and brief["long_term"]
    assert "trade" not in brief["short_term"].lower()
    assert "buy" not in brief["short_term"].lower()
    assert "sell" not in brief["short_term"].lower()


def test_snapshot_contains_priority_brief(tmp_path, monkeypatch):
    import fx_config

    monkeypatch.setattr(fx_config, "FRONTEND_DATA_DIR", tmp_path)
    monkeypatch.setattr(fx_config, "LATEST_JSON", tmp_path / "latest.json")
    monkeypatch.setattr(fx_config, "HISTORY_JSON", tmp_path / "history.json")

    import fx_db

    conn = fx_db.init_db()
    snap = build_snapshot(conn, datetime(2026, 6, 12, 12, 0, tzinfo=timezone.utc))
    conn.close()

    assert "priority_brief" in snap
    assert snap["priority_brief"]["focus_priority"] is not None
    assert "short_term" in snap["priority_brief"]
    # Aliases are present for forward/backward compatibility.
    assert snap["priority_summary"] == snap["priority_brief"]
    assert snap["brief"] == snap["priority_brief"]
