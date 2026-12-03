"""Confluence engine: scoring, hard rules, and no-fabrication guarantees."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from conftest import make_layers
from fx_config import DIVERGENCE_BLOCK_RATIO, LONG_THRESHOLD, MIN_CONVICTION_SCORE, SHORT_THRESHOLD
from institutional_fx_desk import (
    POSTURE_LONG,
    POSTURE_LOW_CONVICTION,
    POSTURE_NEWS_LOCK,
    POSTURE_SHORT,
    POSTURE_STAND_ASIDE,
    build_desk,
    compute_cot_layer,
    compute_intermarket_layer,
    compute_macro_layer,
    compute_news_layer,
    score_instrument,
)

AS_OF = date(2026, 6, 12)


# ---------------------------------------------------------------------------
# layer maths
# ---------------------------------------------------------------------------
def test_macro_layer_flags_hawkish_usd(hawkish_macro_rows):
    layer = compute_macro_layer(hawkish_macro_rows, as_of=AS_OF)
    assert layer["available"] is True
    assert layer["label"] == "HAWKISH / USD BULLISH"
    assert layer["usd_bias"] > 0.5
    assert layer["detail"]["ten_year_trend"] == "RISING"
    assert layer["detail"]["ten_year_chg_bp"] >= 30


def test_macro_layer_flags_dovish_usd(dovish_macro_rows):
    layer = compute_macro_layer(dovish_macro_rows, as_of=AS_OF)
    assert layer["label"] == "DOVISH / USD BEARISH"
    assert layer["usd_bias"] < -0.3


def test_macro_layer_without_data_is_unavailable():
    layer = compute_macro_layer([], as_of=AS_OF)
    assert layer["available"] is False
    assert layer["usd_bias"] == 0.0
    assert layer["label"] == "NO DATA"


def test_cot_layer_marks_crowded_extremes(bearish_usd_cot):
    layer = compute_cot_layer(bearish_usd_cot, as_of=AS_OF)
    markets = layer["detail"]["markets"]
    assert markets["EUR"]["cot_index"] <= 15
    assert markets["EUR"]["extreme"] == "LIGHT LONG"
    assert markets["DXY"]["cot_index"] >= 85
    assert markets["DXY"]["extreme"] == "LIGHT SHORT"
    assert markets["GOLD"]["cot_index"] <= 15
    assert markets["GOLD"]["extreme"] == "LIGHT LONG"
    # Short specs in EUR/GBP/GOLD + long DXY => bullish USD
    assert layer["usd_bias"] > 0.5


def test_intermarket_regime_classification(strong_usd_prices, weak_usd_prices):
    strong = compute_intermarket_layer(strong_usd_prices, as_of=AS_OF)
    assert strong["detail"]["dxy_alignment"] == "DXY BULLISH"
    assert strong["usd_bias"] > 0.3
    assert strong["detail"]["atr_state"] in ("LOW", "NORMAL", "HIGH")

    weak = compute_intermarket_layer(weak_usd_prices, as_of=AS_OF)
    assert weak["detail"]["dxy_alignment"] == "DXY BEARISH"
    assert weak["usd_bias"] < -0.3


def test_intermarket_requires_history():
    layer = compute_intermarket_layer({"DXY": []}, as_of=AS_OF)
    assert layer["available"] is False


# ---------------------------------------------------------------------------
# scoring / posture
# ---------------------------------------------------------------------------
def test_strong_usd_layers_produce_short_bias_only():
    """Short signals sit low on the USD-centric score, so conviction is mirrored."""
    layers = make_layers(l1=0.8, l2=0.7, l3=0.7)
    result = score_instrument("EURUSD", layers, regime="RISK-ON", atr_state="NORMAL")
    assert result["score"] < SHORT_THRESHOLD
    assert result["bias_side"] == "SHORT"
    assert result["conviction"] >= MIN_CONVICTION_SCORE
    assert result["posture"] == POSTURE_SHORT
    assert result["direction"] == "SHORT"
    assert result["tradeable"] is True
    assert result["support_count"] == 3


def test_conviction_is_symmetric_across_both_directions():
    short_side = score_instrument("EURUSD", make_layers(0.6, 0.6, 0.6), "RISK-ON", "NORMAL")
    long_side = score_instrument("EURUSD", make_layers(-0.6, -0.6, -0.6), "RISK-ON", "NORMAL")
    assert short_side["posture"] == POSTURE_SHORT
    assert long_side["posture"] == POSTURE_LONG
    assert short_side["conviction"] >= MIN_CONVICTION_SCORE
    assert long_side["conviction"] >= MIN_CONVICTION_SCORE
    assert short_side["conviction"] == pytest.approx(long_side["conviction"])


def test_mid_band_bias_without_directional_edge_is_low_conviction():
    layers = make_layers(l1=0.2, l2=0.2, l3=0.2)
    result = score_instrument("GBPUSD", layers, regime="RISK-ON", atr_state="NORMAL")
    assert SHORT_THRESHOLD < result["score"] < 50
    assert result["bias_side"] == "SHORT"
    assert result["support_count"] >= 2
    assert result["posture"] == POSTURE_LOW_CONVICTION
    assert result["direction"] == "NONE"
    assert result["tradeable"] is False


def test_weak_usd_layers_produce_long_bias_only():
    layers = make_layers(l1=-0.8, l2=-0.7, l3=-0.7)
    for symbol in ("EURUSD", "GBPUSD", "XAUUSD"):
        result = score_instrument(symbol, layers, regime="RISK-ON", atr_state="NORMAL")
        assert result["posture"] == POSTURE_LONG
        assert result["score"] > 62
        assert result["direction"] == "LONG"


def test_score_is_symmetric_and_bounded():
    bull = score_instrument("EURUSD", make_layers(-0.6, -0.6, -0.6), "RISK-ON", "NORMAL")
    bear = score_instrument("EURUSD", make_layers(0.6, 0.6, 0.6), "RISK-ON", "NORMAL")
    assert 0.0 <= bull["score"] <= 100.0
    assert 0.0 <= bear["score"] <= 100.0
    assert bull["score"] + bear["score"] == pytest.approx(100.0, abs=0.001)


def test_news_lock_overrides_a_valid_directional_signal():
    layers = make_layers(l1=0.9, l2=0.9, l3=0.9, news_lock=True)
    result = score_instrument("EURUSD", layers, regime="RISK-ON", atr_state="NORMAL")
    assert result["posture"] == POSTURE_NEWS_LOCK
    assert result["tradeable"] is False


def test_contradicting_layers_force_stand_aside():
    layers = make_layers(l1=0.8, l2=0.6, l3=-0.8)
    result = score_instrument("GBPUSD", layers, regime="RISK-ON", atr_state="NORMAL")
    assert result["posture"] == POSTURE_STAND_ASIDE
    assert result["contradiction"] is True
    assert "contradiction" in result["reason"].lower()


def test_chop_with_high_volatility_blocks_entries():
    layers = make_layers(l1=0.8, l2=0.8, l3=0.8)
    result = score_instrument("XAUUSD", layers, regime="MIXED/CHOP", atr_state="HIGH")
    assert result["posture"] == POSTURE_STAND_ASIDE
    assert result["tradeable"] is False


def test_missing_layer_never_fabricates_a_signal():
    layers = make_layers(l1=0.9, l2=0.9, l3=0.9, available=(True, False, True))
    result = score_instrument("EURUSD", layers, regime="RISK-ON", atr_state="NORMAL")
    assert result["posture"] == POSTURE_STAND_ASIDE
    assert result["tradeable"] is False
    assert "missing layer data" in result["reason"].lower()


def test_stale_layer_blocks_entries():
    layers = make_layers(l1=0.9, l2=0.9, l3=0.9, stale=(True, False, False))
    result = score_instrument("EURUSD", layers, regime="RISK-ON", atr_state="NORMAL")
    assert result["posture"] == POSTURE_STAND_ASIDE
    assert "stale" in result["reason"].lower()


def test_neutral_band_returns_low_conviction():
    # Layers support each other but the net edge stays inside the 38-62 band.
    layers = make_layers(l1=0.15, l2=0.15, l3=0.15)
    result = score_instrument("EURUSD", layers, regime="RISK-ON", atr_state="NORMAL")
    assert result["posture"] == POSTURE_LOW_CONVICTION
    assert result["tradeable"] is False
    assert SHORT_THRESHOLD <= result["score"] <= LONG_THRESHOLD


def test_single_supporting_layer_is_not_enough():
    layers = make_layers(l1=0.9, l2=0.02, l3=0.02)
    result = score_instrument("EURUSD", layers, regime="RISK-ON", atr_state="NORMAL")
    assert result["support_count"] == 1
    assert result["posture"] == POSTURE_STAND_ASIDE


def test_empty_layer_stack_stands_aside_for_every_instrument():
    empty = {
        1: compute_macro_layer([], as_of=AS_OF),
        2: compute_cot_layer({}, as_of=AS_OF),
        3: compute_intermarket_layer({}, as_of=AS_OF),
        4: compute_news_layer([], now=datetime(2026, 6, 12, 12, 0, tzinfo=timezone.utc)),
    }
    desk = build_desk(["EURUSD", "GBPUSD", "XAUUSD"], empty, None, None)
    assert len(desk) == 3
    for row in desk:
        assert row["posture"] == POSTURE_STAND_ASIDE
        assert row["tradeable"] is False
        assert row["score"] == 50.0


def test_breakdown_exposes_all_four_layers():
    result = score_instrument("EURUSD", make_layers(0.4, 0.4, 0.4), "RISK-ON", "NORMAL")
    assert [layer["layer"] for layer in result["layer_breakdown"]] == [1, 2, 3, 4]
    assert sum(layer["weight"] for layer in result["layer_breakdown"]) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# instrument-specific sensitivity / divergence
# ---------------------------------------------------------------------------
def test_layer_weights_differ_per_instrument_without_changing_the_total():
    layers = make_layers(l1=0.8, l2=0.1, l3=0.1)
    desk = {
        row["symbol"]: row
        for row in build_desk(["EURUSD", "GBPUSD", "XAUUSD"], layers, "RISK-ON", "NORMAL")
    }
    # Same flow, three different sensitivities: macro-led EUR vs COT-led GBP vs
    # intermarket-led gold must not collapse onto one identical number.
    assert len({row["score"] for row in desk.values()}) == 3
    assert desk["EURUSD"]["score"] < desk["GBPUSD"]["score"] < desk["XAUUSD"]["score"]
    for row in desk.values():
        assert sum(layer["weight"] for layer in row["layer_breakdown"]) == pytest.approx(1.0)


def test_instruments_carry_their_correlation_group():
    layers = make_layers(-0.6, -0.6, -0.6)
    desk = build_desk(["EURUSD", "GBPUSD", "XAUUSD"], layers, "RISK-ON", "NORMAL")
    groups = {row["symbol"]: row["correlation_group"] for row in desk}
    assert groups == {"EURUSD": "USD-FX", "GBPUSD": "USD-FX", "XAUUSD": "METALS"}


def test_gold_rallying_against_a_firm_usd_flow_is_demoted():
    layers = make_layers(l1=0.8, l2=0.7, l3=0.7)
    aligned = score_instrument("XAUUSD", layers, "RISK-ON", "NORMAL", price_change_20d_pct=-2.0)
    divergent = score_instrument("XAUUSD", layers, "RISK-ON", "NORMAL", price_change_20d_pct=6.0)

    assert aligned["divergence"]["against_flow"] is False
    assert divergent["divergence"]["against_flow"] is True
    assert divergent["divergence"]["ratio"] >= DIVERGENCE_BLOCK_RATIO
    # Discounted toward neutral, and no longer published as a tradeable short.
    assert divergent["score"] > aligned["score"]
    assert divergent["flow_score"] == aligned["flow_score"]
    assert divergent["posture"] == POSTURE_LOW_CONVICTION
    assert divergent["tradeable"] is False
    assert "divergence" in divergent["reason"].lower()


def test_price_aligned_with_flow_never_changes_the_score():
    layers = make_layers(0.7, 0.6, 0.6)
    base = score_instrument("EURUSD", layers, "RISK-ON", "NORMAL")
    aligned = score_instrument("EURUSD", layers, "RISK-ON", "NORMAL", price_change_20d_pct=-1.6)
    assert aligned["score"] == base["score"]
    assert aligned["divergence"]["ratio"] == 0.0


def test_end_to_end_hawkish_desk_produces_short_posture(
    hawkish_macro_rows, bearish_usd_cot, strong_usd_prices, quiet_calendar
):
    layers = {
        1: compute_macro_layer(hawkish_macro_rows, as_of=AS_OF),
        2: compute_cot_layer(bearish_usd_cot, as_of=AS_OF),
        3: compute_intermarket_layer(strong_usd_prices, as_of=AS_OF),
        4: compute_news_layer(quiet_calendar, now=datetime(2026, 6, 3, 9, 0, tzinfo=timezone.utc)),
    }
    desk = build_desk(["EURUSD", "GBPUSD", "XAUUSD"], layers, regime="RISK-ON", atr_state="NORMAL")
    for row in desk:
        assert row["bias_side"] == "SHORT"
        assert row["conviction"] >= MIN_CONVICTION_SCORE
        assert row["posture"] == POSTURE_SHORT
        assert row["tradeable"] is True
        assert row["score"] < 50
