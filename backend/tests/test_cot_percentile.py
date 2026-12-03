"""COT index / percentile maths and Legacy report parsing."""

from __future__ import annotations

import pytest

from fx_math import cot_flag, cot_index, percentile_rank
from sync_cftc_cot import enrich, match_market, parse_legacy_text

LEGACY_FIXTURE = """Market and Exchange Names,As of Date in Form YYMMDD,As of Date in Form YYYY-MM-DD,CFTC Contract Market Code,Open Interest (All),Noncommercial Positions-Long (All),Noncommercial Positions-Short (All),Commercial Positions-Long (All),Commercial Positions-Short (All)
"EURO FX - CHICAGO MERCANTILE EXCHANGE",260609,2026-06-09,099741,700000,180000,120000,300000,350000
"BRITISH POUND - CHICAGO MERCANTILE EXCHANGE",260609,2026-06-09,096742,250000,60000,40000,120000,130000
"GOLD - COMMODITY EXCHANGE INC.",260609,2026-06-09,088691,500000,250000,90000,150000,310000
"U.S. DOLLAR INDEX - ICE FUTURES U.S.",260609,2026-06-09,098662,60000,30000,10000,15000,32000
"EURO FX - CHICAGO MERCANTILE EXCHANGE",260602,2026-06-02,099741,690000,170000,125000,300000,345000
"JAPANESE YEN - CHICAGO MERCANTILE EXCHANGE",260609,2026-06-09,097741,300000,50000,80000,100000,70000
"""


# ---------------------------------------------------------------------------
# COT index
# ---------------------------------------------------------------------------
def test_cot_index_at_series_extremes():
    series = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    assert cot_index(series, 100) == 100.0
    assert cot_index(series, 0) == 0.0
    assert cot_index(series, 50) == 50.0


def test_cot_index_is_flat_safe():
    assert cot_index([5, 5, 5, 5], 5) == 50.0
    assert cot_index([], None) == 50.0


def test_cot_index_uses_only_trailing_window():
    history = [10_000] + list(range(0, 52))  # the 10k outlier must drop out
    index = cot_index(history, 51, window=52)
    assert index == 100.0
    # The outlier would have produced ~0.5% if the full history were used.
    assert cot_index(history, 51, window=len(history)) < 1.0


def test_cot_index_defaults_to_last_value():
    assert cot_index([0, 50, 100]) == 100.0


def test_cot_index_is_clamped():
    assert cot_index([10, 20, 30], 99) == 100.0
    assert cot_index([10, 20, 30], -99) == 0.0


def test_percentile_rank():
    assert percentile_rank([1, 2, 3, 4], 4) == 100.0
    assert percentile_rank([1, 2, 3, 4], 1) == 25.0


@pytest.mark.parametrize(
    "index,expected",
    [(100, "CROWDED LONG"), (85, "CROWDED LONG"), (84.9, "BALANCED"),
     (50, "BALANCED"), (15.1, "BALANCED"), (15, "CROWDED SHORT"), (0, "CROWDED SHORT")],
)
def test_cot_flag_thresholds(index, expected):
    assert cot_flag(index) == expected


# ---------------------------------------------------------------------------
# Legacy report parsing
# ---------------------------------------------------------------------------
def test_match_market_names():
    assert match_market("EURO FX - CHICAGO MERCANTILE EXCHANGE") == "EUR"
    assert match_market("BRITISH POUND - CHICAGO MERCANTILE EXCHANGE") == "GBP"
    assert match_market("GOLD - COMMODITY EXCHANGE INC.") == "GOLD"
    assert match_market("U.S. DOLLAR INDEX - ICE FUTURES U.S.") == "DXY"
    assert match_market("JAPANESE YEN - CHICAGO MERCANTILE EXCHANGE") == "JPY"
    assert match_market("") is None


def test_parse_legacy_text_keeps_target_contracts_only():
    rows = parse_legacy_text(LEGACY_FIXTURE)
    markets = {row["market"] for row in rows}
    assert markets == {"EUR", "GBP", "GOLD", "DXY", "JPY"}
    assert len(rows) == 6  # 5 contracts for 2026-06-09 + EUR for 2026-06-02

    eur = [r for r in rows if r["market"] == "EUR" and r["report_date"] == "2026-06-09"][0]
    assert eur["noncomm_net"] == 60_000
    assert eur["commercial_net"] == -50_000
    gold = [r for r in rows if r["market"] == "GOLD"][0]
    assert gold["noncomm_net"] == 160_000
    assert gold["commercial_net"] == -160_000


def test_enrich_adds_week_over_week_and_index():
    rows = parse_legacy_text(LEGACY_FIXTURE)
    enriched = enrich(rows)
    eur_week2 = [r for r in enriched if r["market"] == "EUR" and r["report_date"] == "2026-06-09"][0]
    assert eur_week2["net_change_wow"] == 15_000
    # Two observations only: the newest week sits at the top of the range.
    assert eur_week2["cot_index"] == 100.0
    assert eur_week2["extreme"] == "CROWDED LONG"


def test_enrich_handles_single_observation():
    rows = parse_legacy_text(LEGACY_FIXTURE)
    only_newest = [r for r in rows if r["report_date"] == "2026-06-09"]
    enriched = enrich(only_newest)
    assert all(row["net_change_wow"] == 0.0 for row in enriched)
    assert all(row["cot_index"] == 50.0 for row in enriched)
