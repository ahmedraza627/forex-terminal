"""The five dashboard boxes and the composite verdict engine.

Every function here is pure: callers pass stored rows / manual inputs and get
serialisable dicts back, which keeps the whole terminal unit-testable offline.

Boxes
-----
1 rate_gap         base-minus-quote 2Y spread, 5-day bps shift, divergence
2 positioning      52-week COT index (TFF leveraged+asset managers / managed money)
3 money_flow       futures Price x OI x Volume quadrant matrix
4 option_magnets   size/distance filtered strikes, 10:00 NY expiry cut
5 expected_range   IV/sqrt(252) range, exhaustion guard, -10..+10 verdict
"""

from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from zoneinfo import ZoneInfo

import fx_config as cfg

NY = ZoneInfo(cfg.NY_TIMEZONE)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def pair_label(symbol: str) -> str:
    if symbol == "CL":
        return "WTI/USD"
    if symbol == "NG":
        return "NG/USD"
    if symbol == "HG":
        return "HG/USD"
    if symbol == "NAS100":
        return "NAS100"
    if symbol == "SP500":
        return "SP500"
    if symbol == "UK100":
        return "UK100"
    if len(symbol) == 6:
        return f"{symbol[:3]}/{symbol[3:]}"
    return symbol


def pair_spec(symbol: str) -> dict | None:
    return cfg.ASSET_MAP.get(symbol)


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _direction(value: float | None, flat_band: float = 0.0) -> str:
    if value is None:
        return "flat"
    if value > flat_band:
        return "up"
    if value < -flat_band:
        return "down"
    return "flat"


def empty_manual_inputs() -> dict:
    return {
        "as_of": None,
        "expiry_label": cfg.OPTIONS_EXPIRY_LABEL,
        "bond_yields_2y": {},
        "bond_history": {},
        "pairs": {},
    }


def load_manual_inputs(path: str | Path | None = None) -> dict:
    """Read backend/data/manual_daily_inputs.json, tolerating a missing file."""
    target = Path(path) if path else cfg.MANUAL_INPUTS
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty_manual_inputs()
    if not isinstance(payload, dict):
        return empty_manual_inputs()

    manual = empty_manual_inputs()
    manual["as_of"] = payload.get("as_of")
    manual["expiry_label"] = payload.get("expiry_label") or cfg.OPTIONS_EXPIRY_LABEL

    bonds = payload.get("bond_yields_2y")
    if isinstance(bonds, dict):
        manual["bond_yields_2y"] = {
            str(key).upper(): value
            for key, value in bonds.items()
            if _as_float(value) is not None
        }

    bond_history = payload.get("bond_history")
    if isinstance(bond_history, dict):
        manual["bond_history"] = {
            str(date): {
                str(key).upper(): _as_float(value)
                for key, value in values.items()
                if _as_float(value) is not None
            }
            for date, values in bond_history.items()
            if isinstance(values, dict)
        }

    pairs = payload.get("pairs")
    if isinstance(pairs, dict):
        manual["pairs"] = {
            str(key).upper(): value for key, value in pairs.items() if isinstance(value, dict)
        }
    return manual


def parse_strike_text(text: str) -> list[dict]:
    """Parse pasted option strikes.

    Accepts one strike per line (or comma separated), in any of these shapes::

        1.0820 1.8
        1.0820 $1.8B
        1.0820, 1.8B
        1.0820 3200          # second number >= 1000 = option contracts
        1.0880
    """
    strikes: list[dict] = []
    for chunk in str(text or "").replace(";", "\n").replace(",", "\n").splitlines():
        parts = chunk.split()
        if not parts:
            continue
        strike = _as_float(parts[0].replace("$", ""))
        if strike is None or strike <= 0:
            continue
        notional = None
        contracts = None
        if len(parts) > 1:
            raw = (
                parts[1]
                .replace("$", "")
                .replace("B", "")
                .replace("b", "")
                .replace("bn", "")
                .upper()
            )
            value = _as_float(raw)
            if value is not None:
                if value >= 1000:
                    contracts = int(value)
                else:
                    notional = value
        strikes.append({"strike": strike, "notional_b": notional, "contracts": contracts})
    strikes.sort(key=lambda item: item["strike"])
    return strikes


def normalize_strikes(raw: Any) -> list[dict]:
    if isinstance(raw, str):
        return parse_strike_text(raw)
    strikes: list[dict] = []
    if not isinstance(raw, list):
        return strikes
    for item in raw:
        if isinstance(item, dict):
            strike = _as_float(item.get("strike") or item.get("price"))
            notional = _as_float(item.get("notional_b") or item.get("notional"))
            contracts = _as_float(item.get("contracts"))
        elif isinstance(item, (list, tuple)) and item:
            strike = _as_float(item[0])
            notional = _as_float(item[1]) if len(item) > 1 else None
            contracts = None
        else:
            strike = _as_float(item)
            notional = None
            contracts = None
        if strike is not None and strike > 0:
            strikes.append(
                {
                    "strike": strike,
                    "notional_b": notional,
                    "contracts": int(contracts) if contracts is not None else None,
                }
            )
    strikes.sort(key=lambda item: item["strike"])
    return strikes


# ---------------------------------------------------------------------------
# Box 1 - rate gap & macro driver
# ---------------------------------------------------------------------------
def _yield_for(currency: str, us_2y: float | None, bonds: dict, history: dict | None = None, us_2y_5d: float | None = None) -> tuple[float | None, str | None, float | None]:
    series = cfg.YIELD_SERIES.get(currency, currency)
    value = _as_float(bonds.get(series))
    source = "MANUAL"
    if value is None:
        value = _as_float(bonds.get(currency))
    if currency == "USD" and value is None:
        value = _as_float(us_2y)
        source = "FRED" if value is not None else None
    if value is None:
        source = "[FEED DELAYED]" if currency != "USD" else None

    five_day = None
    if history:
        ordered = sorted(history)
        if len(ordered) >= 6:
            five_day = _as_float((history[ordered[-6]] or {}).get(series))
            if five_day is None:
                five_day = _as_float((history[ordered[-6]] or {}).get(currency))
    if currency == "USD" and five_day is None:
        five_day = _as_float(us_2y_5d)
    return value, source, five_day


def _rate_signal(spread_bps: float | None, change_bps: float | None) -> tuple[str, int]:
    if spread_bps is None:
        return "NO DATA", 0
    change = change_bps or 0.0
    if spread_bps > cfg.SPREAD_NEUTRAL_BPS and change >= cfg.SPREAD_CHANGE_BPS:
        return "STRONG BUY", 3
    if spread_bps > cfg.SPREAD_NEUTRAL_BPS:
        return "BUY", 2
    if spread_bps < -cfg.SPREAD_NEUTRAL_BPS and change <= -cfg.SPREAD_CHANGE_BPS:
        return "STRONG SELL", -3
    if spread_bps < -cfg.SPREAD_NEUTRAL_BPS:
        return "SELL", -2
    if change >= cfg.SPREAD_CHANGE_BPS:
        return "BUY", 1
    if change <= -cfg.SPREAD_CHANGE_BPS:
        return "SELL", -1
    return "NEUTRAL", 0


def _spot_change_pct(history: Sequence[dict] | None) -> float | None:
    rows = [row for row in (history or []) if _as_float(row.get("close")) is not None]
    if len(rows) < 2:
        return None
    previous = _as_float(rows[-2].get("close"))
    latest = _as_float(rows[-1].get("close"))
    if not previous or latest is None:
        return None
    return round((latest - previous) / previous * 100.0, 3)


def compute_rate_gap(
    us_2y: float | None,
    manual: dict,
    macro_rows: Sequence[dict] | None = None,
    price_history: dict[str, Sequence[dict]] | None = None,
) -> dict:
    """Base-minus-quote 2Y spread, its 5-day shift, and price divergence."""
    bonds = manual.get("bond_yields_2y") or {}
    history = manual.get("bond_history") or {}
    price_history = price_history or {}

    us_series = [row for row in (macro_rows or []) if _as_float(row.get("dgs2")) is not None]
    us_2y_5d = None
    if len(us_series) >= 6:
        us_2y_5d = _as_float(us_series[-6].get("dgs2"))

    rows = []
    for pair in cfg.FX_PAIRS:
        symbol = pair["symbol"]
        base = pair["base"]
        quote = pair["quote"]

        base_yield, base_source, base_5d = _yield_for(base, us_2y, bonds, history, us_2y_5d)
        quote_yield, quote_source, quote_5d = _yield_for(quote, us_2y, bonds, history, us_2y_5d)

        spread = None
        if base_yield is not None and quote_yield is not None:
            spread = round(base_yield - quote_yield, 3)

        spread_5d = None
        if spread is not None:
            prior_base = base_5d if base_5d is not None else base_yield
            prior_quote = quote_5d if quote_5d is not None else quote_yield
            spread_5d = round(prior_base - prior_quote, 3)

        change_bps = None
        if spread is not None and spread_5d is not None:
            change_bps = round((spread - spread_5d) * 100.0, 1)

        signal, score = _rate_signal(
            None if spread is None else spread * 100.0, change_bps
        )

        spot_change = _spot_change_pct(price_history.get(symbol))
        divergence = False
        if spot_change is not None and change_bps is not None:
            if spot_change > 0 and change_bps <= -cfg.SPREAD_CHANGE_BPS:
                divergence = True
            elif spot_change < 0 and change_bps >= cfg.SPREAD_CHANGE_BPS:
                divergence = True
        if divergence:
            signal, score = "FAKE MOVE / DIVERGENCE", 0

        if spread is None:
            favor, side = "No data", "NONE"
        elif spread * 100.0 > cfg.SPREAD_NEUTRAL_BPS:
            favor, side = f"Favors {base}", base
        elif spread * 100.0 < -cfg.SPREAD_NEUTRAL_BPS:
            favor, side = f"Favors {quote}", quote
        else:
            favor, side = "Neutral", "NEUTRAL"

        rows.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "base": base,
                "quote": quote,
                "base_yield": _round(base_yield, 3),
                "quote_yield": _round(quote_yield, 3),
                "base_series": cfg.YIELD_SERIES.get(base, base),
                "quote_series": cfg.YIELD_SERIES.get(quote, quote),
                "base_source": base_source,
                "quote_source": quote_source,
                "spread": spread,
                "spread_5d_ago": spread_5d,
                "change_bps_5d": change_bps,
                "favor": favor,
                "favor_side": side,
                "signal": signal,
                "score": score,
                "spot_change_pct": spot_change,
                "divergence": divergence,
            }
        )

    return {
        "key": "rate_gap",
        "index": 1,
        "title": "RATE GAP",
        "subtitle": "2Y bond spread + 5-day shift: who pays more, and is the move real?",
        "rows": rows,
        "macro_rows": _compute_macro_driver(macro_rows, manual),
        "as_of": manual.get("as_of"),
    }


def _compute_macro_driver(macro_rows: Sequence[dict] | None, manual: dict) -> list[dict]:
    """Macro driver rows for every non-FX asset."""
    macro_rows = macro_rows or []
    rows: list[dict] = []
    manual_pairs = manual.get("pairs") or {}

    # Gold / silver: US 10Y real yield (DFII10).
    real_series = [row for row in macro_rows if _as_float(row.get("dfii10")) is not None]
    real_latest = _as_float(real_series[-1].get("dfii10")) if real_series else None
    real_prior = (
        _as_float(real_series[-6].get("dfii10")) if len(real_series) >= 6 else real_latest
    )
    real_change = (
        round((real_latest - real_prior) * 100.0, 1)
        if real_latest is not None and real_prior is not None
        else None
    )
    if real_change is None:
        real_signal, real_score = "NO DATA", 0
    elif real_change <= -cfg.SPREAD_CHANGE_BPS:
        real_signal, real_score = "BULLISH · real yield falling", 3
    elif real_change >= cfg.SPREAD_CHANGE_BPS:
        real_signal, real_score = "BEARISH · real yield rising", -3
    else:
        real_signal, real_score = "NEUTRAL", 0

    # US 10Y nominal (DGS10) 5-day change for indices.
    dgs10_series = [row for row in macro_rows if _as_float(row.get("dgs10")) is not None]
    dgs10_latest = _as_float(dgs10_series[-1].get("dgs10")) if dgs10_series else None
    dgs10_prior = (
        _as_float(dgs10_series[-6].get("dgs10")) if len(dgs10_series) >= 6 else dgs10_latest
    )
    dgs10_change = (
        round((dgs10_latest - dgs10_prior) * 100.0, 1)
        if dgs10_latest is not None and dgs10_prior is not None
        else None
    )
    # VIX for indices.
    vix_series = [row for row in macro_rows if _as_float(row.get("vixcls")) is not None]
    vix_latest = _as_float(vix_series[-1].get("vixcls")) if vix_series else None
    vix_prior = _as_float(vix_series[-6].get("vixcls")) if len(vix_series) >= 6 else vix_latest
    vix_change = round(vix_latest - vix_prior, 2) if vix_latest is not None and vix_prior is not None else None

    if dgs10_change is None and vix_change is None:
        idx_signal, idx_score = "NO DATA", 0
    else:
        idx_score = 0
        if dgs10_change is not None:
            if dgs10_change <= -cfg.SPREAD_CHANGE_BPS:
                idx_score += 2
            elif dgs10_change >= cfg.SPREAD_CHANGE_BPS:
                idx_score -= 2
        if vix_change is not None:
            if vix_change >= 3.0:
                idx_score -= 1
            elif vix_change <= -3.0:
                idx_score += 1
        if idx_score > 0:
            idx_signal = "BULLISH · yields falling" if dgs10_change is not None and dgs10_change <= -cfg.SPREAD_CHANGE_BPS else "BULLISH · vol easing"
        elif idx_score < 0:
            idx_signal = "BEARISH · yields rising" if dgs10_change is not None and dgs10_change >= cfg.SPREAD_CHANGE_BPS else "BEARISH · vol rising"
        else:
            idx_signal = "NEUTRAL"

    # US 2Y + Fed liquidity for crypto.
    us2_series = [row for row in macro_rows if _as_float(row.get("dgs2")) is not None]
    us2_latest = _as_float(us2_series[-1].get("dgs2")) if us2_series else None
    us2_prior = _as_float(us2_series[-6].get("dgs2")) if len(us2_series) >= 6 else us2_latest
    us2_change = (
        round((us2_latest - us2_prior) * 100.0, 1)
        if us2_latest is not None and us2_prior is not None
        else None
    )
    liq_latest = None
    liq_prior = None
    for row in macro_rows:
        walcl = _as_float(row.get("walcl"))
        wtregen = _as_float(row.get("wtregen"))
        rrp = _as_float(row.get("rrpontsyd"))
        if walcl is not None:
            liq = walcl - (wtregen or 0.0) - (rrp or 0.0)
            if liq_latest is None:
                liq_latest = liq
            liq_prior = liq
    # use first/last available
    liq_series = [
        _as_float(row.get("walcl")) - (_as_float(row.get("wtregen")) or 0.0) - (_as_float(row.get("rrpontsyd")) or 0.0)
        for row in macro_rows
        if _as_float(row.get("walcl")) is not None
    ]
    if liq_series:
        liq_latest = liq_series[-1]
        liq_prior = liq_series[-6] if len(liq_series) >= 6 else liq_series[0]
    liq_change = (
        round(liq_latest - liq_prior, 1) if liq_latest is not None and liq_prior is not None else None
    )
    if us2_change is None and liq_change is None:
        crypto_signal, crypto_score = "NO DATA", 0
    else:
        score = 0
        if us2_change is not None and us2_change <= -cfg.SPREAD_CHANGE_BPS:
            score += 2
        elif us2_change is not None and us2_change >= cfg.SPREAD_CHANGE_BPS:
            score -= 2
        if liq_change is not None and liq_change > 0:
            score += 1
        elif liq_change is not None and liq_change < 0:
            score -= 1
        crypto_signal = "BULLISH" if score > 0 else ("BEARISH" if score < 0 else "NEUTRAL")
        crypto_score = _clamp(score, -3, 3)

    for pair in cfg.PAIRS:
        symbol = pair["symbol"]
        driver_type = pair.get("macro_driver")
        if driver_type is None:
            continue
        if driver_type == "real_yield":
            rows.append(
                {
                    "symbol": symbol,
                    "pair": pair_label(symbol),
                    "driver": "10Y REAL YIELD",
                    "value": _round(real_latest, 2),
                    "change_bps_5d": real_change,
                    "signal": real_signal,
                    "score": real_score,
                }
            )
        elif driver_type in ("term_structure", "oil_curve"):
            entry = manual_pairs.get(symbol) or {}
            front = _as_float(entry.get("front_price"))
            forward = _as_float(entry.get("forward_3m"))
            if front is not None and forward is not None:
                if front > forward:
                    sig, sc = "BACKWARDATION · bullish", 2
                elif front < forward:
                    sig, sc = "CONTANGO · bearish", -2
                else:
                    sig, sc = "FLAT CURVE", 0
                value = round(front, 2)
            else:
                sig, sc, value = "NO CURVE DATA", 0, None
            rows.append(
                {
                    "symbol": symbol,
                    "pair": pair_label(symbol),
                    "driver": "FRONT vs 3M",
                    "value": value,
                    "change_bps_5d": None,
                    "signal": sig,
                    "score": sc,
                }
            )
        elif driver_type == "index":
            rows.append(
                {
                    "symbol": symbol,
                    "pair": pair_label(symbol),
                    "driver": "DGS10 + VIX",
                    "value": _round(dgs10_latest, 2),
                    "change_bps_5d": dgs10_change,
                    "signal": idx_signal,
                    "score": idx_score,
                }
            )
        elif driver_type == "crypto":
            rows.append(
                {
                    "symbol": symbol,
                    "pair": pair_label(symbol),
                    "driver": "DGS2 + LIQUIDITY",
                    "value": _round(us2_latest, 2),
                    "change_bps_5d": us2_change,
                    "signal": crypto_signal,
                    "score": crypto_score,
                }
            )
    return rows


# ---------------------------------------------------------------------------
# Box 2 - 52-week COT index
# ---------------------------------------------------------------------------
def _cot_index_status(index: float | None) -> tuple[str, str]:
    if index is None:
        return "No data", "NO DATA"
    if index <= cfg.COT_EXTREME_LOW:
        return "EXTREME SHORT / OVERSOLD", "Reversal Watch"
    if index <= cfg.COT_BEARISH_MAX:
        return "BEARISH TREND", "Bearish"
    if index <= cfg.COT_BULLISH_MIN - 1:
        return "NEUTRAL / MIXED", "Neutral"
    if index < cfg.COT_EXTREME_HIGH:
        return "BULLISH TREND", "Bullish"
    return "EXTREME LONG / OVERBOUGHT", "Crowded"


def _cot_group_values(row: dict) -> tuple[float | None, float | None]:
    """Group long/short, falling back to legacy non-commercial."""
    group_long = _as_float(row.get("group_long"))
    group_short = _as_float(row.get("group_short"))
    if group_long is None and group_short is None:
        group_long = _as_float(row.get("noncomm_long"))
        group_short = _as_float(row.get("noncomm_short"))
    return group_long, group_short


def _cot_net(row: dict) -> float | None:
    net = _as_float(row.get("group_net"))
    if net is None:
        net = _as_float(row.get("noncomm_net"))
    return net


def compute_positioning(cot_by_market: dict[str, Sequence[dict]]) -> dict:
    rows = []
    report_date = None

    for pair in cfg.PAIRS:
        symbol = pair["symbol"]
        market = pair["cot"]
        history = [row for row in (cot_by_market.get(market) or []) if _cot_net(row) is not None]
        if not history:
            rows.append(
                {
                    "symbol": symbol,
                    "pair": pair_label(symbol),
                    "market": market,
                    "label": cfg.CURRENCY_LABELS.get(pair["base"], pair["base"]),
                    "long_pct": None,
                    "short_pct": None,
                    "net": None,
                    "net_change_wow": None,
                    "cot_index": None,
                    "index_raw": None,
                    "window_weeks": 0,
                    "window_label": "0/52w",
                    "inverted": symbol in ("USDJPY", "USDCAD", "USDCHF"),
                    "status": "No data",
                    "tag": "NO DATA",
                    "score": 0,
                    "warning": None,
                    "report_date": None,
                }
            )
            continue

        latest = history[-1]
        longs, shorts = _cot_group_values(latest)
        longs = longs or 0.0
        shorts = shorts or 0.0
        total = longs + shorts
        long_pct = round(longs / total * 100.0, 1) if total > 0 else None
        short_pct = round(100.0 - long_pct, 1) if long_pct is not None else None

        window = [net for net in (_cot_net(row) for row in history[-cfg.COT_INDEX_WINDOW:]) if net is not None]
        current = _cot_net(latest)
        if len(window) >= 2 and current is not None:
            low, high = min(window), max(window)
            raw_index = 50.0 if high - low <= 1e-9 else round(
                _clamp((current - low) / (high - low) * 100.0, 0.0, 100.0), 1
            )
        else:
            raw_index = 50.0

        inverted = symbol in ("USDJPY", "USDCAD", "USDCHF")
        index = round(100.0 - raw_index, 1) if inverted else raw_index
        status, tag = _cot_index_status(index)
        warning = "EXTREME — reversal risk" if index is not None and (
            index >= cfg.COT_EXTREME_HIGH or index <= cfg.COT_EXTREME_LOW
        ) else None

        if index is None or warning:
            score = 0
        elif index >= cfg.COT_BULLISH_MIN:
            score = 2
        elif index <= cfg.COT_BEARISH_MAX:
            score = -2
        else:
            score = 0

        previous_net = _cot_net(history[-2]) if len(history) > 1 else None
        wow = round(current - previous_net, 0) if current is not None and previous_net is not None else None

        report_date = latest.get("report_date") or report_date
        rows.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "market": market,
                "label": cfg.CURRENCY_LABELS.get(pair["base"], pair["base"]),
                "contract_name": latest.get("contract_name"),
                "group": latest.get("report_type") or "LEGACY",
                "long_pct": long_pct,
                "short_pct": short_pct,
                "net": _round(current, 0),
                "net_change_wow": wow,
                "cot_index": index,
                "index_raw": raw_index,
                "window_weeks": len(window),
                "window_label": f"{len(window)}/{cfg.COT_INDEX_WINDOW}w",
                "inverted": inverted,
                "status": status,
                "tag": tag,
                "score": score,
                "warning": warning,
                "report_date": latest.get("report_date"),
            }
        )

    return {
        "key": "positioning",
        "index": 2,
        "title": "BIG BANK POSITIONING",
        "subtitle": "52-week COT index: are the big banks crowded long or short?",
        "rows": rows,
        "as_of": report_date,
    }


# ---------------------------------------------------------------------------
# Box 3 - real money flow (Price x OI x Volume)
# ---------------------------------------------------------------------------
QUADRANTS = {
    ("up", "up"): ("STRONG BUYING", "REAL", 3),
    ("up", "down"): ("WEAK RALLY / SHORT COVERING", "FAKE", 0),
    ("down", "up"): ("STRONG SELLING", "REAL", -3),
    ("down", "down"): ("SELLING EXHAUSTION", "FAKE", 0),
}


def _flow_verdict(price_dir: str, oi_dir: str) -> str:
    return QUADRANTS.get((price_dir, oi_dir), ("—", "—", 0))[1]


def compute_money_flow(
    futures: dict[str, Sequence[dict]],
    cot_by_market: dict[str, Sequence[dict]],
) -> dict:
    rows = []
    for pair in cfg.PAIRS:
        symbol = pair["symbol"]
        history = [row for row in (futures.get(symbol) or []) if _as_float(row.get("price")) is not None]
        latest = history[-1] if history else {}
        price = _as_float(latest.get("price"))
        price_chg = _as_float(latest.get("price_chg_pct"))
        volume = _as_float(latest.get("volume"))

        # 6J / 6C / 6S are quoted as foreign currency per USD, the inverse of
        # the pair, so normalise both the level and the one-day move.
        if pair.get("inverse_futures") and price:
            previous = _as_float(latest.get("prev_close"))
            price = 1.0 / price
            if previous:
                previous_pair = 1.0 / previous
                price_chg = round((price - previous_pair) / previous_pair * 100.0, 4)

        oi = _as_float(latest.get("open_interest"))
        oi_change_pct = None
        oi_basis = None
        oi_change_abs = None

        prior_daily = next(
            (row for row in reversed(history[:-1]) if _as_float(row.get("open_interest")) is not None),
            None,
        )
        prior_oi = _as_float(prior_daily.get("open_interest")) if prior_daily else None
        if oi is not None and prior_oi:
            oi_change_abs = oi - prior_oi
            oi_change_pct = round(oi_change_abs / prior_oi * 100.0, 2)
            oi_basis = "1d"

        if oi_basis is None:
            # Weekly CFTC open interest is the honest fallback before two daily
            # futures snapshots exist.
            cot_rows = [
                row
                for row in (cot_by_market.get(pair["cot"]) or [])
                if _as_float(row.get("open_interest")) is not None
            ]
            if len(cot_rows) >= 2:
                current = _as_float(cot_rows[-1].get("open_interest"))
                previous = _as_float(cot_rows[-2].get("open_interest"))
                if current is not None and previous:
                    oi = oi if oi is not None else current
                    oi_change_abs = current - previous
                    oi_change_pct = round(oi_change_abs / previous * 100.0, 2)
                    oi_basis = "wk"

        # Volume versus the trailing 20-day average (excluding today).
        prior_volumes = [
            _as_float(row.get("volume"))
            for row in history[:-1][-cfg.VOLUME_LOOKBACK_DAYS:]
            if _as_float(row.get("volume")) is not None
        ]
        avg_volume = sum(prior_volumes) / len(prior_volumes) if prior_volumes else None
        vol_ratio = round(volume / avg_volume, 2) if volume and avg_volume else None
        high_volume = vol_ratio is not None and vol_ratio >= cfg.HIGH_VOLUME_RATIO

        deferred_change = None
        deferred_oi = _as_float(latest.get("deferred_oi"))
        prior_deferred = _as_float(prior_daily.get("deferred_oi")) if prior_daily else None
        if deferred_oi is not None and prior_deferred is not None:
            deferred_change = round(deferred_oi - prior_deferred, 0)

        price_dir = _direction(price_chg, 0.0)
        oi_dir = _direction(oi_change_pct, 0.0) if oi_change_pct is not None else "flat"
        if oi_change_pct is None:
            quadrant, verdict, score = "NO OI DATA", "—", 0
        else:
            quadrant, verdict, score = QUADRANTS.get(
                (price_dir, oi_dir), ("NO CLEAR FLOW", "—", 0)
            )
        if quadrant == "STRONG BUYING" and not high_volume:
            quadrant = "SLOW ACCUMULATION"
            score = 2

        rows.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "label": cfg.CURRENCY_LABELS.get(pair["base"], symbol),
                "futures": pair["futures"],
                "price": _round(price, pair["decimals"]),
                "price_chg_pct": _round(price_chg, 2),
                "price_dir": price_dir,
                "volume": _round(volume, 0),
                "avg_volume_20d": _round(avg_volume, 0),
                "volume_ratio": vol_ratio,
                "high_volume": high_volume,
                "open_interest": _round(oi, 0),
                "oi_change": _round(oi_change_abs, 0),
                "oi_change_pct": oi_change_pct,
                "oi_dir": oi_dir,
                "oi_basis": oi_basis,
                "deferred_oi_change": deferred_change,
                "quadrant": quadrant,
                "verdict": verdict,
                "score": score,
                "as_of": latest.get("obs_date"),
            }
        )

    return {
        "key": "money_flow",
        "index": 3,
        "title": "REAL MONEY FLOW",
        "subtitle": "Price x open interest x volume: real buying, short covering, or exhaustion?",
        "rows": rows,
        "as_of": next((row["as_of"] for row in rows if row.get("as_of")), None),
    }


# ---------------------------------------------------------------------------
# Box 4 - option magnets
# ---------------------------------------------------------------------------
def _option_cut(now: datetime) -> tuple[datetime, datetime]:
    now_ny = now.astimezone(NY)
    cut_ny = now_ny.replace(
        hour=cfg.OPTION_CUT_NY[0], minute=cfg.OPTION_CUT_NY[1], second=0, microsecond=0
    )
    return cut_ny, cut_ny.astimezone(timezone.utc)


def _magnet_tag(notional: float | None, abs_pips: int | None, expired: bool, qualified: bool) -> str:
    if expired:
        return "EXPIRED"
    if not qualified:
        return "IGNORED"
    if notional is not None and notional >= cfg.MAGNET_WALL_NOTIONAL_B:
        return "GAMMA WALL"
    if abs_pips is not None and cfg.MAGNET_ACTIVE_MIN_PIPS <= abs_pips <= cfg.MAGNET_ACTIVE_MAX_PIPS:
        return "ACTIVE MAGNET"
    return "WATCH"


def compute_option_magnets(
    manual: dict,
    spots: dict[str, float | None],
    expected: Sequence[dict] | None = None,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    cut_ny, cut_utc = _option_cut(now)
    expired = now.astimezone(NY) >= cut_ny
    minutes_to_cut = int((cut_utc - now.astimezone(timezone.utc)).total_seconds() // 60)

    expected_by_symbol = {row["symbol"]: row for row in (expected or [])}
    pairs = manual.get("pairs") or {}
    rows = []
    for pair in cfg.MAIN_ASSETS:
        symbol = pair["symbol"]
        entry = pairs.get(symbol) or {}
        spot = _as_float(spots.get(symbol))
        expected_units = _as_float((expected_by_symbol.get(symbol) or {}).get("move_units"))
        max_distance = cfg.MAGNET_MAX_DISTANCE_PIPS
        if expected_units:
            max_distance = max(max_distance, int(round(expected_units * 1.5)))

        strikes = []
        for strike in normalize_strikes(entry.get("strikes")):
            distance = None
            if spot is not None:
                distance = int(round((strike["strike"] - spot) / pair["pip_size"]))
            abs_distance = abs(distance) if distance is not None else None
            size_ok = (
                (strike["notional_b"] is not None and strike["notional_b"] >= cfg.MAGNET_MIN_NOTIONAL_B)
                or (strike["contracts"] is not None and strike["contracts"] >= cfg.MAGNET_MIN_CONTRACTS)
            )
            distance_ok = abs_distance is not None and abs_distance <= max_distance
            qualified = bool(size_ok and distance_ok)
            strikes.append(
                {
                    **strike,
                    "distance_pips": distance,
                    "size_ok": size_ok,
                    "distance_ok": distance_ok,
                    "qualified": qualified,
                    "tag": _magnet_tag(strike["notional_b"], abs_distance, expired, qualified),
                    "unit": pair["unit"],
                }
            )

        magnets = [
            strike
            for strike in strikes
            if strike["qualified"] and not expired
        ]
        rows.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "spot": _round(spot, pair["decimals"]),
                "decimals": pair["decimals"],
                "pip_size": pair["pip_size"],
                "unit": pair["unit"],
                "strikes": strikes,
                "magnets": magnets,
                "magnet_count": len(magnets),
                "iv_pct": _as_float(entry.get("iv_pct")),
                "max_distance": max_distance,
            }
        )

    return {
        "key": "option_magnets",
        "index": 4,
        "title": "TODAY'S OPTION MAGNETS",
        "subtitle": "Strikes with $1B+ / 2,500+ contracts inside 80 pips or 1.5x daily range.",
        "expiry_label": manual.get("expiry_label") or cfg.OPTIONS_EXPIRY_LABEL,
        "cut_at_utc": cut_utc.isoformat(),
        "cut_status": "EXPIRED" if expired else "OPEN",
        "minutes_to_cut": minutes_to_cut,
        "rows": rows,
        "as_of": manual.get("as_of"),
    }


# ---------------------------------------------------------------------------
# Box 5 - expected range
# ---------------------------------------------------------------------------
def realized_vol_pct(closes: Sequence[float], lookback: int = None) -> float | None:
    """Annualised realised volatility (%) from daily log returns."""
    lookback = lookback or cfg.RANGE_LOOKBACK_DAYS
    clean = [float(value) for value in closes if value is not None and float(value) > 0]
    if len(clean) < 3:
        return None
    window = clean[-(lookback + 1):]
    returns = [
        math.log(window[i] / window[i - 1])
        for i in range(1, len(window))
        if window[i - 1] > 0
    ]
    if len(returns) < 2:
        return None
    return round(statistics.stdev(returns) * math.sqrt(cfg.TRADING_DAYS) * 100.0, 2)


def _range_guard(pct: float | None) -> tuple[str, str]:
    if pct is None:
        return "NO RANGE DATA", "none"
    if pct >= cfg.RANGE_EXHAUSTED_PCT:
        return "RANGE EXHAUSTED — DO NOT CHASE", "exhausted"
    if pct <= cfg.RANGE_ROOM_PCT:
        return "PLENTY OF ROOM", "room"
    return "NORMAL", "normal"


def compute_expected_range(
    manual: dict,
    spots: dict[str, float | None],
    price_history: dict[str, Sequence[dict]],
) -> dict:
    pairs = manual.get("pairs") or {}
    rows = []

    for pair in cfg.PAIRS:
        symbol = pair["symbol"]
        spot = _as_float(spots.get(symbol))
        history = price_history.get(symbol) or []
        closes = [_as_float(row.get("close")) for row in history if _as_float(row.get("close")) is not None]
        estimate = realized_vol_pct(closes)

        entry = pairs.get(symbol) or {}
        manual_iv = _as_float(entry.get("iv_pct"))
        iv = manual_iv if manual_iv is not None else estimate
        iv_source = "IV" if manual_iv is not None else ("Est" if estimate is not None else None)

        move = None
        low = high = None
        pips = None
        move_pct = None
        if spot is not None and iv is not None:
            move_pct = iv / cfg.EXPECTED_RANGE_DIVISOR
            move = spot * (move_pct / 100.0)
            low = round(spot - move, pair["decimals"])
            high = round(spot + move, pair["decimals"])
            pips = int(round(move / pair["pip_size"]))

        intraday = next(
            (
                row
                for row in reversed(history)
                if _as_float(row.get("high")) is not None and _as_float(row.get("low")) is not None
            ),
            None,
        )
        intraday_units = None
        used_pct = None
        range_basis = None
        guard, guard_tone = "NO RANGE DATA", "none"
        if intraday and pips:
            open_px = _as_float(intraday.get("open"))
            close_px = _as_float(intraday.get("close"))
            if open_px and close_px:
                # Session displacement from the open is what a trader chasing
                # now has already missed; a completed high-low bar always
                # exceeds one sigma and would mark every session exhausted.
                intraday_range = abs(close_px - open_px)
                range_basis = "open→close"
            else:
                intraday_range = _as_float(intraday.get("high")) - _as_float(intraday.get("low"))
                range_basis = "high-low"
            intraday_units = int(round(intraday_range / pair["pip_size"]))
            used_pct = round(intraday_units / pips, 3) if pips else None
            guard, guard_tone = _range_guard(used_pct)

        rows.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "spot": _round(spot, pair["decimals"]),
                "decimals": pair["decimals"],
                "pip_size": pair["pip_size"],
                "unit": pair["unit"],
                "iv_pct": _round(iv, 2),
                "iv_source": iv_source,
                "move_pct": _round(move_pct, 4),
                "move": _round(move, pair["decimals"]),
                "move_units": pips,
                "low": low,
                "high": high,
                "intraday_units": intraday_units,
                "range_basis": range_basis,
                "range_used_pct": used_pct,
                "guard": guard,
                "guard_tone": guard_tone,
                "score": 0,
                "verdict": "NO TRADE / WAIT",
                "reason": "",
                "components": {},
            }
        )

    return {
        "key": "expected_range",
        "index": 5,
        "title": "DAILY RANGE & VERDICT",
        "subtitle": "IV ÷ 15.87 = one-day range; exhaustion guard blocks late chasing.",
        "rows": rows,
        "as_of": manual.get("as_of"),
    }


# ---------------------------------------------------------------------------
# Composite verdict engine (-10 .. +10)
# ---------------------------------------------------------------------------
def verdict_for_score(score: float) -> str:
    if score >= 7:
        return "STRONG BUY"
    if score >= 4:
        return "MILD BUY"
    if score >= -3:
        return "NO TRADE / WAIT"
    if score >= -6:
        return "MILD SELL"
    return "STRONG SELL"


def _tone(verdict: str) -> str:
    return {
        "STRONG BUY": "Buy dips, trend strong.",
        "MILD BUY": "Buy dips only, small size.",
        "NO TRADE / WAIT": "No edge — wait for London/NY.",
        "MILD SELL": "Sell rallies only.",
        "STRONG SELL": "Sell rallies, trend strong.",
    }.get(verdict, "Wait.")


def compute_verdicts(
    rate_gap: dict,
    positioning: dict,
    money_flow: dict,
    option_magnets: dict,
    expected_range: dict,
) -> list[dict]:
    rate_score = {row["symbol"]: row["score"] for row in rate_gap.get("rows", [])}
    for row in rate_gap.get("macro_rows", []):
        rate_score[row["symbol"]] = row["score"]
    rate_signal = {row["symbol"]: row["signal"] for row in rate_gap.get("rows", [])}
    for row in rate_gap.get("macro_rows", []):
        rate_signal[row["symbol"]] = row["signal"]

    pos = {row["symbol"]: row for row in positioning.get("rows", [])}
    flow = {row["symbol"]: row for row in money_flow.get("rows", [])}
    magnets = {row["symbol"]: row for row in option_magnets.get("rows", [])}
    ranges = {row["symbol"]: row for row in expected_range.get("rows", [])}

    verdicts: list[dict] = []
    for pair in cfg.PAIRS:
        symbol = pair["symbol"]
        pos_row = pos.get(symbol, {})
        flow_row = flow.get(symbol, {})
        magnet_row = magnets.get(symbol, {})
        range_row = ranges.get(symbol, {})

        s1 = rate_score.get(symbol, 0) or 0
        s2 = pos_row.get("score", 0) or 0
        s3 = flow_row.get("score", 0) or 0
        preliminary = _clamp(s1 + s2 + s3, cfg.SCORE_MIN, cfg.SCORE_MAX)

        magnet_score = 0
        if preliminary != 0:
            candidates = [
                strike
                for strike in magnet_row.get("magnets", [])
                if strike.get("distance_pips") is not None
                and abs(strike["distance_pips"]) <= cfg.MAGNET_SCORE_PIPS
            ]
            if preliminary > 0 and any(strike["distance_pips"] > 0 for strike in candidates):
                magnet_score = 2
            elif preliminary < 0 and any(strike["distance_pips"] < 0 for strike in candidates):
                magnet_score = -2

        score = _clamp(preliminary + magnet_score, cfg.SCORE_MIN, cfg.SCORE_MAX)
        guard_tone = range_row.get("guard_tone", "none")
        guard_note = None
        if guard_tone == "exhausted" and score != 0:
            score = math.copysign(min(abs(score), cfg.SCORE_EXHAUSTION_CAP), score)
            score = int(score)
            guard_note = "Range exhausted — do not chase."

        verdict = verdict_for_score(score)
        flow_label = flow_row.get("quadrant", "no flow")
        cot_status = pos_row.get("status", "no data")
        reason_parts = [
            rate_signal.get(symbol, "rate gap n/a"),
            cot_status.title(),
            flow_label.title(),
        ]
        reason = f"{' · '.join(reason_parts)}. {_tone(verdict)}"
        if guard_note:
            reason += f" {guard_note}"

        verdicts.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "score": int(score),
                "verdict": verdict,
                "reason": reason,
                "guard": guard_note,
                "quadrant": flow_label,
                "components": {
                    "rate_gap": s1,
                    "positioning": s2,
                    "money_flow": s3,
                    "magnets": magnet_score,
                },
            }
        )

    return verdicts


def market_mood(verdicts: Sequence[dict]) -> dict:
    """USD strength read: pair score flipped for USD-quoted symbols."""
    usd_scores = []
    for item in verdicts:
        symbol = item["symbol"]
        score = item["score"]
        if symbol.startswith("USD"):
            usd_scores.append(score)
        elif symbol.endswith("USD"):
            usd_scores.append(-score)
    avg = round(sum(usd_scores) / len(usd_scores), 2) if usd_scores else 0.0
    if avg >= cfg.MOOD_STRONG_USD:
        label = "USD STRONG"
    elif avg <= cfg.MOOD_WEAK_USD:
        label = "USD WEAK"
    else:
        label = "MIXED"
    return {"label": label, "usd_score": avg, "samples": len(usd_scores)}


# ---------------------------------------------------------------------------
# assembly
# ---------------------------------------------------------------------------
def build_report(
    *,
    us_2y: float | None,
    manual: dict,
    spots: dict[str, float | None],
    cot_by_market: dict[str, Sequence[dict]],
    futures: dict[str, Sequence[dict]],
    price_history: dict[str, Sequence[dict]],
    macro_rows: Sequence[dict] | None = None,
    now: datetime | None = None,
) -> dict:
    rate_gap = compute_rate_gap(us_2y, manual, macro_rows, price_history)
    positioning = compute_positioning(cot_by_market)
    money_flow = compute_money_flow(futures, cot_by_market)
    expected_range = compute_expected_range(manual, spots, price_history)
    option_magnets = compute_option_magnets(
        manual, spots, expected=expected_range["rows"], now=now
    )
    verdicts = compute_verdicts(
        rate_gap, positioning, money_flow, option_magnets, expected_range
    )

    verdict_by_symbol = {item["symbol"]: item for item in verdicts}
    for row in expected_range["rows"]:
        item = verdict_by_symbol.get(row["symbol"])
        if item:
            row["score"] = item["score"]
            row["verdict"] = item["verdict"]
            row["reason"] = item["reason"]
            row["components"] = item["components"]
    expected_range["verdicts"] = verdicts

    return {
        "boxes": {
            "rate_gap": rate_gap,
            "positioning": positioning,
            "money_flow": money_flow,
            "option_magnets": option_magnets,
            "expected_range": expected_range,
        },
        "verdicts": verdicts,
        "mood": market_mood(verdicts),
        "option_cut": {
            "at_utc": option_magnets["cut_at_utc"],
            "status": option_magnets["cut_status"],
            "minutes": option_magnets["minutes_to_cut"],
            "label": option_magnets["expiry_label"],
        },
    }


def build_boxes(**kwargs: Any) -> dict:
    """Backwards-compatible helper returning only the five boxes."""
    return build_report(**kwargs)["boxes"]
