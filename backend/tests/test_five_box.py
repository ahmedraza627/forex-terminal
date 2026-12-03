"""The five boxes, the 52-week COT index, magnets and the composite score."""

from __future__ import annotations

import math
from datetime import datetime, timezone

import five_box
import fx_config
import fx_db
from process_fx_session import build_snapshot

UTC = timezone.utc


def _manual(**bonds: float) -> dict:
    manual = five_box.empty_manual_inputs()
    manual["bond_yields_2y"] = dict(bonds)
    manual["as_of"] = "2026-12-03"
    return manual


def _macro(dgs2: list[float], dfii10: list[float] | None = None) -> list[dict]:
    rows = []
    for index, value in enumerate(dgs2):
        row = {"obs_date": f"2026-11-{index + 1:02d}", "dgs2": value}
        if dfii10:
            row["dfii10"] = dfii10[index]
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Box 1 - rate gap & macro driver
# ---------------------------------------------------------------------------
def test_rate_gap_uses_base_minus_quote_and_favor_tags():
    box = five_box.compute_rate_gap(
        4.84,
        _manual(DE02Y=2.05, GB02Y=4.30, JP02Y=1.05, AU02Y=4.10, CA02Y=5.00, CH02Y=4.80, NZ02Y=3.10),
    )
    rows = {row["symbol"]: row for row in box["rows"]}

    assert rows["EURUSD"]["spread"] == -2.79  # DE02Y - US02Y
    assert rows["EURUSD"]["favor"] == "Favors USD"
    assert rows["USDJPY"]["spread"] == 3.79  # US02Y - JP02Y
    assert rows["USDJPY"]["favor"] == "Favors USD"
    assert rows["USDCAD"]["spread"] == -0.16
    assert rows["USDCAD"]["favor"] == "Favors CAD"
    assert rows["USDCHF"]["favor"] == "Neutral"
    assert rows["EURUSD"]["signal"] == "SELL"
    assert rows["USDJPY"]["signal"] == "BUY"
    assert len(box["rows"]) == 7
    assert "XAUUSD" not in rows


def test_rate_gap_5d_change_and_strong_buy():
    manual = _manual(DE02Y=2.05)
    # US 2Y fell 16 bps over five sessions -> the EUR spread widened.
    macro = _macro([5.00, 4.98, 4.95, 4.92, 4.88, 4.84])
    box = five_box.compute_rate_gap(4.84, manual, macro, {})
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["spread_5d_ago"] == -2.95
    assert row["change_bps_5d"] == 16.0
    assert row["score"] == -2  # still a negative (USD-favoring) spread


def test_rate_gap_price_divergence_marks_fake_move():
    manual = _manual(DE02Y=2.05)
    macro = _macro([5.00, 4.98, 4.95, 4.92, 4.88, 4.84])  # spread narrowing for EUR
    history = {"EURUSD": [{"close": 1.0900}, {"close": 1.0800}]}  # spot down, spread up
    box = five_box.compute_rate_gap(4.84, manual, macro, history)
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["divergence"] is True
    assert row["signal"] == "FAKE MOVE / DIVERGENCE"
    assert row["score"] == 0


def test_rate_gap_reports_missing_data_instead_of_guessing():
    box = five_box.compute_rate_gap(None, _manual(DE02Y=2.05))
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["spread"] is None
    assert row["favor"] == "No data"
    assert row["signal"] == "NO DATA"
    assert row["score"] == 0


def test_real_yield_drives_gold_and_oil_curve_is_flagged():
    manual = _manual()
    manual["pairs"] = {"CL": {"front_price": 82.0, "forward_3m": 78.5}}
    macro = _macro(
        [4.8] * 6,
        [2.20, 2.18, 2.15, 2.10, 2.05, 2.00],  # real yield falling -> gold bullish
    )
    box = five_box.compute_rate_gap(4.8, manual, macro, {})
    macro_rows = {row["symbol"]: row for row in box["macro_rows"]}
    assert macro_rows["XAUUSD"]["change_bps_5d"] == -20.0
    assert macro_rows["XAUUSD"]["score"] == 3
    assert "BACKWARDATION" in macro_rows["CL"]["signal"]
    assert macro_rows["CL"]["score"] == 2


# ---------------------------------------------------------------------------
# Box 2 - 52-week COT index
# ---------------------------------------------------------------------------
def _cot_series(market: str, nets: list[float], group: bool = True) -> list[dict]:
    rows = []
    for index, net in enumerate(nets):
        row = {
            "market": market,
            "report_date": f"2026-{1 + index // 28:02d}-{1 + index % 28:02d}",
            "report_type": "TFF" if group else "LEGACY",
            "group_net": net if group else None,
            "group_long": max(net, 0) + 100,
            "group_short": max(-net, 0) + 100,
            "noncomm_long": max(net, 0) + 100,
            "noncomm_short": max(-net, 0) + 100,
            "noncomm_net": net,
            "open_interest": 500_000.0,
        }
        rows.append(row)
    return rows


def _ramp(last: float) -> list[float]:
    return [float(value) for value in range(0, 100, 2)] + [last]


def test_cot_index_bands_and_scores():
    cot = {
        "EUR": _cot_series("EUR", _ramp(66)),      # index ~66 -> bullish, +2
        "GBP": _cot_series("GBP", _ramp(0)),       # index 0 -> extreme short, 0
        "JPY": _cot_series("JPY", _ramp(66)),
        "AUD": _cot_series("AUD", _ramp(50)),
        "CAD": _cot_series("CAD", _ramp(66)),
        "CHF": _cot_series("CHF", _ramp(50)),
        "NZD": _cot_series("NZD", _ramp(50)),
        "GOLD": _cot_series("GOLD", _ramp(66)),
    }
    box = five_box.compute_positioning(cot)
    rows = {row["symbol"]: row for row in box["rows"]}

    assert 60 <= rows["EURUSD"]["cot_index"] <= 75
    assert rows["EURUSD"]["status"] == "BULLISH TREND"
    assert rows["EURUSD"]["score"] == 2
    assert rows["EURUSD"]["window_weeks"] == 51

    assert rows["GBPUSD"]["cot_index"] == 0.0
    assert rows["GBPUSD"]["status"] == "EXTREME SHORT / OVERSOLD"
    assert rows["GBPUSD"]["warning"] is not None
    assert rows["GBPUSD"]["score"] == 0

    assert rows["AUDUSD"]["status"] == "NEUTRAL / MIXED"
    assert rows["AUDUSD"]["score"] == 0
    assert len(box["rows"]) == 8


def test_cot_index_inverts_usd_base_pairs():
    cot = {"JPY": _cot_series("JPY", _ramp(66)), "CAD": _cot_series("CAD", _ramp(66))}
    box = five_box.compute_positioning(cot)
    rows = {row["symbol"]: row for row in box["rows"]}
    # JPY/CAD futures strongly long -> the USD/XXX pair is bearish.
    assert rows["USDJPY"]["inverted"] is True
    assert rows["USDJPY"]["cot_index"] < 40
    assert rows["USDJPY"]["status"] == "BEARISH TREND"
    assert rows["USDJPY"]["score"] == -2
    assert rows["EURUSD"]["cot_index"] is None


def test_cot_index_falls_back_to_noncommercial_and_labels_partial_window():
    rows = _cot_series("EUR", [float(v) for v in range(10)], group=False)
    box = five_box.compute_positioning({"EUR": rows})
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["group"] == "LEGACY"
    assert row["window_weeks"] == 10
    assert row["window_label"] == "10/52w"
    assert row["cot_index"] == 100.0


# ---------------------------------------------------------------------------
# Box 3 - Price x OI x Volume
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


def _series(price_change: float, oi_from: float, oi_to: float, volume: float) -> list[dict]:
    rows = [
        _flow(f"2026-11-{day:02d}", 1.0, 0.0, oi_from, 1000.0) for day in range(1, 22)
    ]
    rows.append(_flow("2026-12-03", 1.0 + price_change / 100, price_change, oi_to, volume))
    return rows


def test_money_flow_four_quadrants_and_volume_matrix():
    futures = {
        "EURUSD": _series(1.0, 1000, 1100, 1500),   # up/up high vol
        "GBPUSD": _series(1.0, 1000, 1100, 800),    # up/up low vol
        "AUDUSD": _series(1.0, 1000, 900, 1500),    # up/down
        "NZDUSD": _series(-1.0, 1000, 1100, 1500),  # down/up
        "XAUUSD": _series(-1.0, 1000, 900, 1500),   # down/down (not inverse-quoted)
    }
    box = five_box.compute_money_flow(futures, {})
    rows = {row["symbol"]: row for row in box["rows"]}

    assert rows["EURUSD"]["quadrant"] == "STRONG ASLI BUYING"
    assert rows["EURUSD"]["verdict"] == "REAL"
    assert rows["EURUSD"]["score"] == 3
    assert rows["EURUSD"]["volume_ratio"] == 1.5
    assert rows["EURUSD"]["high_volume"] is True

    assert rows["GBPUSD"]["quadrant"] == "SLOW ACCUMULATION"
    assert rows["GBPUSD"]["verdict"] == "REAL"
    assert rows["GBPUSD"]["score"] == 2

    assert rows["AUDUSD"]["quadrant"] == "WEAK RALLY / SHORT COVERING"
    assert rows["AUDUSD"]["verdict"] == "FAKE"
    assert rows["AUDUSD"]["score"] == 0

    assert rows["NZDUSD"]["quadrant"] == "STRONG ASLI SELLING"
    assert rows["NZDUSD"]["score"] == -3

    assert rows["XAUUSD"]["quadrant"] == "SELLING EXHAUSTION"
    assert rows["XAUUSD"]["verdict"] == "FAKE"
    assert rows["XAUUSD"]["score"] == 0


def test_money_flow_normalises_inverse_futures_quotes():
    futures = {
        "USDJPY": [
            _flow("2026-12-02", 1 / 161.0, 0.0, 1000, 1000),
            {**_flow("2026-12-03", 1 / 160.0, -0.62, 1050, 1000), "prev_close": 1 / 161.0},
        ]
    }
    box = five_box.compute_money_flow(futures, {})
    row = {item["symbol"]: item for item in box["rows"]}["USDJPY"]
    assert row["price"] == 160.0
    assert row["price_chg_pct"] < 0
    assert row["price_dir"] == "down"
    assert row["quadrant"] == "STRONG ASLI SELLING"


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


def test_money_flow_without_data_invents_nothing():
    box = five_box.compute_money_flow({}, {})
    rows = {row["symbol"]: row for row in box["rows"]}
    assert rows["EURUSD"]["quadrant"] == "NO OI DATA"
    assert rows["EURUSD"]["verdict"] == "—"
    assert rows["XAUUSD"]["score"] == 0


# ---------------------------------------------------------------------------
# Box 4 - option magnets
# ---------------------------------------------------------------------------
def test_parse_strike_text_accepts_notional_and_contracts():
    strikes = five_box.parse_strike_text("1.0820 1.8\n1.0880 $1.2B, 1.0750 3200")
    assert [item["strike"] for item in strikes] == [1.0750, 1.0820, 1.0880]
    assert strikes[1]["notional_b"] == 1.8
    assert strikes[2]["notional_b"] == 1.2
    assert strikes[0]["contracts"] == 3200
    assert strikes[0]["notional_b"] is None


def _magnets(now: datetime | None = None):
    manual = five_box.empty_manual_inputs()
    manual["pairs"] = {
        "EURUSD": {
            "strikes": [
                {"strike": 1.0830, "notional_b": 1.8},   # 30 pips -> ACTIVE MAGNET
                {"strike": 1.0850, "notional_b": 2.5},   # 50 pips -> GAMMA WALL
                {"strike": 1.0900, "notional_b": 3.0},   # 100 pips -> distance filter
                {"strike": 1.0790, "notional_b": 0.5},   # too small -> IGNORED
                {"strike": 1.0800, "contracts": 3000},   # 0 pips, 3,000 contracts
            ]
        }
    }
    expected = [{"symbol": "EURUSD", "move_units": 60}]
    return five_box.compute_option_magnets(
        manual, {"EURUSD": 1.0800}, expected, now or datetime(2026, 12, 3, 14, 0, tzinfo=UTC)
    )


def test_option_magnets_filter_size_and_distance():
    row = {item["symbol"]: item for item in _magnets()["rows"]}["EURUSD"]
    strikes = {item["strike"]: item for item in row["strikes"]}

    assert strikes[1.0830]["distance_pips"] == 30
    assert strikes[1.0830]["tag"] == "ACTIVE MAGNET"
    assert strikes[1.0830]["qualified"] is True

    assert strikes[1.0850]["tag"] == "GAMMA WALL"
    assert strikes[1.0850]["qualified"] is True

    assert strikes[1.0900]["qualified"] is False
    assert strikes[1.0900]["tag"] == "IGNORED"

    assert strikes[1.0790]["size_ok"] is False
    assert strikes[1.0790]["qualified"] is False

    assert strikes[1.0800]["size_ok"] is True
    assert strikes[1.0800]["qualified"] is True
    assert {item["strike"] for item in row["magnets"]} == {1.0800, 1.0830, 1.0850}


def test_option_magnets_expire_after_10am_new_york():
    before = _magnets(datetime(2026, 12, 3, 14, 0, tzinfo=UTC))  # 09:00 NY
    after = _magnets(datetime(2026, 12, 3, 16, 0, tzinfo=UTC))   # 11:00 NY

    assert before["cut_status"] == "OPEN"
    assert before["minutes_to_cut"] == 60
    assert after["cut_status"] == "EXPIRED"
    assert all(
        strike["tag"] == "EXPIRED"
        for strike in after["rows"][0]["strikes"]
    )
    assert after["rows"][0]["magnet_count"] == 0


# ---------------------------------------------------------------------------
# Box 5 - expected range & exhaustion guard
# ---------------------------------------------------------------------------
def test_expected_range_uses_iv_over_158745():
    manual = five_box.empty_manual_inputs()
    manual["pairs"] = {"EURUSD": {"iv_pct": 10.0}}
    box = five_box.compute_expected_range(manual, {"EURUSD": 1.10}, {})
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]

    expected = 1.10 * (10.0 / 15.8745) / 100.0
    assert row["iv_source"] == "IV"
    assert row["move"] == round(expected, 4)
    assert row["move_pct"] == 0.6299
    assert row["move_units"] == int(round(expected / 0.0001))
    assert row["low"] == round(1.10 - expected, 4)


def test_expected_range_falls_back_to_realised_vol_labeled_est():
    history = {
        "EURUSD": [{"close": 1.10 + (0.001 if i % 2 else -0.001)} for i in range(30)]
    }
    box = five_box.compute_expected_range(five_box.empty_manual_inputs(), {"EURUSD": 1.10}, history)
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["iv_source"] == "Est"
    assert row["iv_pct"] is not None and row["iv_pct"] > 0
    assert math.isclose(row["move_pct"], round(row["iv_pct"] / 15.8745, 4), rel_tol=0.01)


def test_range_exhaustion_guard_thresholds():
    manual = five_box.empty_manual_inputs()
    manual["pairs"] = {"EURUSD": {"iv_pct": 10.0}}
    expected = 1.10 * (10.0 / 15.8745) / 100.0

    exhausted = {
        "EURUSD": [
            {"close": 1.10, "high": 1.10 + expected * 0.50, "low": 1.10 - expected * 0.40},
        ]
    }
    row = {item["symbol"]: item for item in five_box.compute_expected_range(manual, {"EURUSD": 1.10}, exhausted)["rows"]}["EURUSD"]
    assert abs(row["range_used_pct"] - 0.9) < 0.02
    assert row["guard"] == "RANGE EXHAUSTED — DO NOT CHASE"

    roomy = {"EURUSD": [{"close": 1.10, "high": 1.10 + expected * 0.2, "low": 1.10 - expected * 0.1}]}
    row = {item["symbol"]: item for item in five_box.compute_expected_range(manual, {"EURUSD": 1.10}, roomy)["rows"]}["EURUSD"]
    assert row["guard"] == "PLENTY OF ROOM"


def test_expected_range_without_spot_stays_empty():
    box = five_box.compute_expected_range(five_box.empty_manual_inputs(), {}, {})
    row = {item["symbol"]: item for item in box["rows"]}["EURUSD"]
    assert row["low"] is None and row["high"] is None
    assert row["iv_source"] is None


# ---------------------------------------------------------------------------
# Composite verdict engine
# ---------------------------------------------------------------------------
def _fake_boxes(s1=3, s2=2, s3=3, magnet=1.0830, guard="normal"):
    rate_gap = {
        "rows": [
            {"symbol": "EURUSD", "score": s1, "signal": "STRONG BUY"},
        ],
        "macro_rows": [],
    }
    positioning = {
        "rows": [
            {
                "symbol": "EURUSD",
                "score": s2,
                "status": "BULLISH TREND" if s2 > 0 else "EXTREME LONG / OVERBOUGHT",
            }
        ]
    }
    money_flow = {
        "rows": [{"symbol": "EURUSD", "score": s3, "quadrant": "STRONG ASLI BUYING"}]
    }
    option_magnets = {
        "rows": [
            {
                "symbol": "EURUSD",
                "magnets": [{"strike": magnet, "distance_pips": 30 if magnet > 1.08 else -30}],
            }
        ]
    }
    expected = {
        "rows": [
            {"symbol": "EURUSD", "guard_tone": guard},
        ]
    }
    return rate_gap, positioning, money_flow, option_magnets, expected


def test_composite_score_adds_magnet_and_maps_verdict():
    verdicts = five_box.compute_verdicts(*_fake_boxes())
    row = {item["symbol"]: item for item in verdicts}["EURUSD"]
    assert row["components"] == {"rate_gap": 3, "positioning": 2, "money_flow": 3, "magnets": 2}
    assert row["score"] == 10
    assert row["verdict"] == "STRONG BUY"


def test_composite_exhaustion_caps_and_blocks_chasing():
    verdicts = five_box.compute_verdicts(*_fake_boxes(guard="exhausted"))
    row = {item["symbol"]: item for item in verdicts}["EURUSD"]
    assert row["score"] == 3
    assert row["verdict"] == "NO TRADE / WAIT"
    assert "do not chase" in row["reason"]


def test_composite_without_magnet_in_direction_scores_zero():
    verdicts = five_box.compute_verdicts(*_fake_boxes(magnet=1.0700))  # magnet below spot
    row = {item["symbol"]: item for item in verdicts}["EURUSD"]
    assert row["components"]["magnets"] == 0
    assert row["score"] == 8


def test_verdict_band_mapping():
    assert five_box.verdict_for_score(10) == "STRONG BUY"
    assert five_box.verdict_for_score(7) == "STRONG BUY"
    assert five_box.verdict_for_score(4) == "MILD BUY"
    assert five_box.verdict_for_score(3) == "NO TRADE / WAIT"
    assert five_box.verdict_for_score(-3) == "NO TRADE / WAIT"
    assert five_box.verdict_for_score(-4) == "MILD SELL"
    assert five_box.verdict_for_score(-10) == "STRONG SELL"


def test_market_mood_reads_usd_strength():
    verdicts = [
        {"symbol": "EURUSD", "score": -8},
        {"symbol": "USDJPY", "score": 8},
        {"symbol": "XAUUSD", "score": -6},
    ]
    mood = five_box.market_mood(verdicts)
    assert mood["label"] == "USD STRONG"
    assert mood["usd_score"] > 0


# ---------------------------------------------------------------------------
# config / manual inputs / snapshot assembly
# ---------------------------------------------------------------------------
def test_official_cftc_codes_and_series_are_configured():
    assert fx_config.COT_CODES["EUR"]["code"] == "099741"
    assert fx_config.COT_CODES["GBP"]["code"] == "096742"
    assert fx_config.COT_CODES["JPY"]["code"] == "097741"
    assert fx_config.COT_CODES["AUD"]["code"] == "232741"
    assert fx_config.COT_CODES["CAD"]["code"] == "090741"
    assert fx_config.COT_CODES["CHF"]["code"] == "092741"
    assert fx_config.COT_CODES["NZD"]["code"] == "112741"
    assert fx_config.COT_CODES["DXY"]["code"] == "098662"
    assert fx_config.COT_CODES["BTC"]["code"] == "133741"
    assert fx_config.COT_CODES["ETH"]["code"] == "146021"
    assert fx_config.COT_CODES["GOLD"]["code"] == "088691"
    assert fx_config.COT_CODES["SILVER"]["code"] == "084691"
    assert fx_config.COT_CODES["OIL"]["code"] == "067651"
    assert fx_config.FRED_SERIES["DFII10"] == "dfii10"
    assert fx_config.FRED_SERIES["DCOILWTICO"] == "dcoilwtico"
    assert fx_config.YIELD_SERIES["EUR"] == "DE02Y"
    assert fx_config.FUTURES_SYMBOLS["NZDUSD"] == "6N=F"
    assert fx_config.FUTURES_SYMBOLS["BTCUSD"] == "BTC=F"


def test_missing_manual_inputs_file_degrades_cleanly(tmp_path):
    manual = five_box.load_manual_inputs(tmp_path / "nope.json")
    assert manual["pairs"] == {}
    assert manual["bond_yields_2y"] == {}


def test_snapshot_contains_all_five_boxes_and_verdicts(tmp_path, monkeypatch):
    monkeypatch.setattr(fx_config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(fx_config, "MANUAL_INPUTS", tmp_path / "manual.json")
    conn = fx_db.init_db()
    snapshot = build_snapshot(conn, datetime(2026, 12, 3, 12, 0, tzinfo=UTC))
    conn.close()

    assert snapshot["schema_version"] == 3
    assert list(snapshot["boxes"]) == [
        "rate_gap",
        "positioning",
        "money_flow",
        "option_magnets",
        "expected_range",
    ]
    assert len(snapshot["markets"]) == 8
    assert len(snapshot["verdicts"]) == 8
    assert snapshot["mood"]["label"] in ("USD STRONG", "USD WEAK", "MIXED")
    assert snapshot["option_cut"]["status"] in ("OPEN", "EXPIRED")
    assert snapshot["freshness"]["status"] in ("OK", "STALE")
    for key, box in snapshot["boxes"].items():
        assert box["rows"], key
