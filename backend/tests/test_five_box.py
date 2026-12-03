"""The five boxes: rate gap, positioning, flow, magnets and expected range."""

from __future__ import annotations

import math
from datetime import datetime, timezone

import five_box
import fx_config
import fx_db
from process_fx_session import build_snapshot


def _manual(**bonds: float) -> dict:
    manual = five_box.empty_manual_inputs()
    manual["bond_yields_2y"] = dict(bonds)
    manual["as_of"] = "2026-12-03"
    return manual


# ---------------------------------------------------------------------------
# Box 1 - rate gap
# ---------------------------------------------------------------------------
def test_rate_gap_favor_tags_follow_the_spread():
    box = five_box.compute_rate_gap(
        4.84,
        _manual(EUR=2.05, GBP=4.30, JPY=1.05, AUD=4.10, CAD=5.00, CHF=4.80),
    )
    rows = {row["symbol"]: row for row in box["rows"]}

    assert rows["EURUSD"]["spread"] == 2.79
    assert rows["EURUSD"]["favor"] == "Favors USD"
    assert rows["EURUSD"]["favor_side"] == "USD"

    assert rows["USDJPY"]["spread"] == 3.79
    assert rows["USDJPY"]["favor"] == "Favors USD"

    assert rows["USDCAD"]["spread"] == -0.16
    assert rows["USDCAD"]["favor"] == "Favors CAD"
    assert rows["USDCAD"]["favor_side"] == "CAD"

    # Inside the neutral band.
    assert rows["USDCHF"]["spread"] == 0.04
    assert rows["USDCHF"]["favor"] == "Neutral"

    # Gold has no rate-gap row.
    assert "XAUUSD" not in rows
    assert len(box["rows"]) == 6


def test_rate_gap_reports_missing_data_instead_of_guessing():
    box = five_box.compute_rate_gap(None, _manual(EUR=2.05))
    rows = {row["symbol"]: row for row in box["rows"]}
    assert rows["EURUSD"]["spread"] is None
    assert rows["EURUSD"]["favor"] == "No data"
    assert rows["EURUSD"]["foreign_source"] == "MANUAL"


def test_rate_gap_us_leg_can_be_overridden_manually():
    box = five_box.compute_rate_gap(4.0, _manual(USD=5.0, EUR=4.0))
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["us_2y"] == 5.0
    assert row["us_source"] == "MANUAL"
    assert row["spread"] == 1.0


# ---------------------------------------------------------------------------
# Box 2 - positioning
# ---------------------------------------------------------------------------
def _cot_row(longs: float, shorts: float, date: str = "2026-12-01") -> dict:
    return {
        "market": "EUR",
        "report_date": date,
        "noncomm_long": longs,
        "noncomm_short": shorts,
        "noncomm_net": longs - shorts,
        "open_interest": 500_000.0,
    }


def test_positioning_percentages_and_status_bands():
    cot = {
        "EUR": [_cot_row(900, 100)],
        "GBP": [_cot_row(600, 400)],
        "JPY": [_cot_row(400, 600)],
        "AUD": [_cot_row(500, 500)],
        "CAD": [_cot_row(800, 200)],
        "CHF": [_cot_row(150, 850)],
    }
    box = five_box.compute_positioning(cot)
    rows = {row["market"]: row for row in box["rows"]}

    assert rows["EUR"]["long_pct"] == 90.0
    assert rows["EUR"]["status"] == "Extreme Watch Out"
    assert rows["GBP"]["status"] == "Banks Bullish"
    assert rows["JPY"]["status"] == "Banks Bearish"
    assert rows["AUD"]["status"] == "Balanced"
    assert rows["CHF"]["long_pct"] == 15.0
    assert rows["CHF"]["status"] == "Extreme Watch Out"
    # Gold stays in the universe even without a cached report.
    assert rows["GOLD"]["status"] == "No data"
    assert len(box["rows"]) == 7


def test_positioning_long_and_short_percentages_complete_to_100():
    box = five_box.compute_positioning({"EUR": [_cot_row(630, 370)]})
    row = {item["market"]: item for item in box["rows"]}["EUR"]
    assert row["long_pct"] + row["short_pct"] == 100.0


# ---------------------------------------------------------------------------
# Box 3 - money flow
# ---------------------------------------------------------------------------
def _flow(date: str, price: float, change: float, oi: float, volume: float = 1000.0) -> dict:
    return {
        "obs_date": date,
        "price": price,
        "prev_close": price / (1 + change / 100.0),
        "price_chg_pct": change,
        "volume": volume,
        "open_interest": oi,
    }


def test_money_flow_verdicts():
    futures = {
        "EURUSD": [_flow("2026-12-02", 1.08, 0.5, 1000), _flow("2026-12-03", 1.09, 1.0, 1100)],
        "GBPUSD": [_flow("2026-12-02", 1.29, 0.5, 1000), _flow("2026-12-03", 1.30, 1.0, 900)],
        # 6J is quoted as USD per JPY, the inverse of USD/JPY.
        "USDJPY": [
            _flow("2026-12-02", 1 / 160.0, 0.0, 1000),
            {**_flow("2026-12-03", 1 / 159.0, 0.0, 1050), "prev_close": 1 / 160.0},
        ],
        "AUDUSD": [_flow("2026-12-02", 0.66, 0.2, 1000), _flow("2026-12-03", 0.65, -1.0, 950)],
    }
    box = five_box.compute_money_flow(futures, {})
    rows = {row["symbol"]: row for row in box["rows"]}

    assert rows["EURUSD"]["verdict"] == "REAL"
    assert rows["EURUSD"]["price_dir"] == "up"
    assert rows["EURUSD"]["oi_dir"] == "up"
    assert rows["EURUSD"]["oi_basis"] == "1d"

    assert rows["GBPUSD"]["verdict"] == "FAKE"
    assert rows["GBPUSD"]["oi_dir"] == "down"

    assert rows["USDJPY"]["verdict"] == "REAL"
    assert rows["USDJPY"]["price_dir"] == "down"

    assert rows["AUDUSD"]["verdict"] == "FAKE"

    # No daily flow cached: no invented badge.
    assert rows["USDCAD"]["verdict"] == "—"
    assert rows["XAUUSD"]["verdict"] == "—"


def test_money_flow_normalises_inverse_futures_quotes():
    """6J is quoted JPY-per-USD, so the pair level and direction must invert."""
    futures = {
        "USDJPY": [
            _flow("2026-12-02", 1 / 161.0, 0.0, 1000),
            {**_flow("2026-12-03", 1 / 160.0, -0.62, 1050), "prev_close": 1 / 161.0},
        ]
    }
    box = five_box.compute_money_flow(futures, {})
    row = {item["symbol"]: item for item in box["rows"]}["USDJPY"]
    # The futures quote rose (JPY stronger) while the USD/JPY pair fell.
    assert row["price"] == 160.0
    assert row["price_chg_pct"] < 0
    assert row["price_dir"] == "down"


def test_money_flow_falls_back_to_weekly_cot_open_interest():
    cot = {
        "EUR": [
            {"report_date": "2026-11-24", "noncomm_long": 1, "noncomm_short": 1, "noncomm_net": 0, "open_interest": 100_000},
            {"report_date": "2026-12-01", "noncomm_long": 1, "noncomm_short": 1, "noncomm_net": 0, "open_interest": 110_000},
        ]
    }
    futures = {"EURUSD": [_flow("2026-12-03", 1.09, 0.8, None)]}
    box = five_box.compute_money_flow(futures, cot)
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["oi_basis"] == "wk"
    assert row["oi_change"] == 10_000
    assert row["verdict"] == "REAL"


# ---------------------------------------------------------------------------
# Box 4 - option magnets
# ---------------------------------------------------------------------------
def test_parse_strike_text_accepts_pasted_blobs():
    strikes = five_box.parse_strike_text("1.0820 1.8\n1.0880 $1.2B, 1.0750")
    assert [item["strike"] for item in strikes] == [1.0750, 1.0820, 1.0880]
    assert strikes[1]["notional_b"] == 1.8
    assert strikes[2]["notional_b"] == 1.2
    assert strikes[0]["notional_b"] is None


def test_option_magnets_adds_distance_from_spot():
    manual = five_box.empty_manual_inputs()
    manual["pairs"] = {
        "EURUSD": {
            "strikes": [
                {"strike": 1.0830, "notional_b": 1.8},
                {"strike": 1.0770, "notional_b": 0.9},
            ]
        }
    }
    box = five_box.compute_option_magnets(manual, {"EURUSD": 1.0800})
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["strikes"][0]["distance_pips"] == -30
    assert row["strikes"][1]["distance_pips"] == 30
    assert row["strikes"][1]["notional_b"] == 1.8


# ---------------------------------------------------------------------------
# Box 5 - expected range
# ---------------------------------------------------------------------------
def test_expected_range_uses_manual_iv():
    manual = five_box.empty_manual_inputs()
    manual["pairs"] = {"EURUSD": {"iv_pct": 10.0}}
    box = five_box.compute_expected_range(manual, {"EURUSD": 1.10}, {})
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]

    expected = 1.10 * 0.10 / math.sqrt(252)
    assert row["iv_source"] == "IV"
    assert row["iv_pct"] == 10.0
    assert row["move"] == round(expected, 4)
    assert row["move_units"] == int(round(expected / 0.0001))
    assert row["low"] == round(1.10 - expected, 4)
    assert row["high"] == round(1.10 + expected, 4)


def test_expected_range_falls_back_to_realised_vol_labeled_est():
    history = {
        "EURUSD": [
            {"close": 1.10 + (0.001 if i % 2 else -0.001)} for i in range(30)
        ]
    }
    box = five_box.compute_expected_range(five_box.empty_manual_inputs(), {"EURUSD": 1.10}, history)
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["iv_source"] == "Est"
    assert row["iv_pct"] is not None and row["iv_pct"] > 0
    assert row["move_units"] is not None


def test_expected_range_without_spot_stays_empty():
    box = five_box.compute_expected_range(five_box.empty_manual_inputs(), {}, {})
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["low"] is None and row["high"] is None
    assert row["iv_source"] is None


# ---------------------------------------------------------------------------
# manual inputs + snapshot assembly
# ---------------------------------------------------------------------------
def test_missing_manual_inputs_file_degrades_cleanly(tmp_path):
    manual = five_box.load_manual_inputs(tmp_path / "nope.json")
    assert manual["pairs"] == {}
    assert manual["bond_yields_2y"] == {}


def test_snapshot_contains_all_five_boxes(tmp_path, monkeypatch):
    monkeypatch.setattr(fx_config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(fx_config, "MANUAL_INPUTS", tmp_path / "manual.json")
    conn = fx_db.init_db()
    snapshot = build_snapshot(conn, datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc))
    conn.close()

    assert snapshot["schema_version"] == 2
    assert list(snapshot["boxes"]) == [
        "rate_gap",
        "positioning",
        "money_flow",
        "option_magnets",
        "expected_range",
    ]
    assert len(snapshot["markets"]) == 7
    assert snapshot["freshness"]["status"] in ("OK", "STALE")
    for key, box in snapshot["boxes"].items():
        assert box["rows"], key
