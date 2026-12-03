"""The five dashboard boxes, computed from plain data (no network access).

Every function here is pure: callers pass stored rows / manual inputs and get
serialisable dicts back, which keeps the whole terminal unit-testable offline.

Boxes
-----
1 rate_gap         2Y government yield spread, who pays more
2 positioning      CFTC COT long% vs short%
3 money_flow       futures price direction vs open-interest direction
4 option_magnets   today's expiry strikes and notional
5 expected_range   implied-vol daily range in pips
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any, Sequence

import fx_config as cfg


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
    return f"{symbol[:3]}/{symbol[3:]}"


def pair_spec(symbol: str) -> dict | None:
    return cfg.PAIR_MAP.get(symbol)


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def empty_manual_inputs() -> dict:
    return {
        "as_of": None,
        "expiry_label": cfg.OPTIONS_EXPIRY_LABEL,
        "bond_yields_2y": {},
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
        if len(parts) > 1:
            raw = (
                parts[1]
                .replace("$", "")
                .replace("B", "")
                .replace("b", "")
                .replace("bn", "")
                .upper()
            )
            notional = _as_float(raw)
        strikes.append({"strike": strike, "notional_b": notional})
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
        elif isinstance(item, (list, tuple)) and item:
            strike = _as_float(item[0])
            notional = _as_float(item[1]) if len(item) > 1 else None
        else:
            strike = _as_float(item)
            notional = None
        if strike is not None and strike > 0:
            strikes.append({"strike": strike, "notional_b": notional})
    strikes.sort(key=lambda item: item["strike"])
    return strikes


# ---------------------------------------------------------------------------
# Box 1 - rate gap
# ---------------------------------------------------------------------------
def compute_rate_gap(us_2y: float | None, manual: dict) -> dict:
    """US 2Y minus the pair's local 2Y, with a plain-English favour tag."""
    manual_bonds = manual.get("bond_yields_2y") or {}
    us_value = _as_float(us_2y)
    us_override = _as_float(manual_bonds.get("USD"))
    if us_override is not None:
        us_value, us_source = us_override, "MANUAL"
    else:
        us_source = "FRED" if us_value is not None else None

    rows = []
    for pair in cfg.FX_PAIRS:
        currency = pair["bond_currency"]
        raw = manual_bonds.get(currency)
        foreign = _as_float(raw)
        foreign_source = "MANUAL" if foreign is not None else None

        if foreign is None:
            foreign = _as_float((manual.get("bond_yields_fallback") or {}).get(currency))
            foreign_source = "FALLBACK" if foreign is not None else None

        spread = None
        favor = "No data"
        side = "NONE"
        if us_value is not None and foreign is not None:
            spread = round(us_value - foreign, 3)
            if spread > cfg.RATE_FAVOR_THRESHOLD:
                favor, side = "Favors USD", "USD"
            elif spread < -cfg.RATE_FAVOR_THRESHOLD:
                # The non-USD leg is the currency paying more.
                favor, side = f"Favors {currency}", currency
            else:
                favor, side = "Neutral", "NEUTRAL"

        rows.append(
            {
                "symbol": pair["symbol"],
                "pair": pair_label(pair["symbol"]),
                "base": pair["base"],
                "quote": pair["quote"],
                "us_2y": _round(us_value, 2),
                "foreign_2y": _round(foreign, 2),
                "foreign_currency": currency,
                "spread": spread,
                "favor": favor,
                "favor_side": side,
                "us_source": us_source,
                "foreign_source": foreign_source,
            }
        )

    return {
        "key": "rate_gap",
        "index": 1,
        "title": "RATE GAP",
        "subtitle": "2Y bond spread · who pays more?",
        "rows": rows,
        "as_of": manual.get("as_of"),
    }


# ---------------------------------------------------------------------------
# Box 2 - big bank positioning
# ---------------------------------------------------------------------------
def _positioning_status(long_pct: float | None) -> str:
    if long_pct is None:
        return "No data"
    if long_pct >= cfg.EXTREME_POSITIONING_PCT or long_pct <= 100.0 - cfg.EXTREME_POSITIONING_PCT:
        return "Extreme Watch Out"
    if long_pct >= cfg.BULLISH_POSITIONING_PCT:
        return "Banks Bullish"
    if long_pct <= cfg.BEARISH_POSITIONING_PCT:
        return "Banks Bearish"
    return "Balanced"


def compute_positioning(cot_by_market: dict[str, Sequence[dict]]) -> dict:
    rows = []
    report_date = None

    for market in cfg.COT_MARKETS:
        history = [
            row
            for row in (cot_by_market.get(market) or [])
            if _as_float(row.get("noncomm_long")) is not None
            or _as_float(row.get("noncomm_short")) is not None
        ]
        if not history:
            rows.append(
                {
                    "market": market,
                    "label": cfg.CURRENCY_LABELS.get(market, market),
                    "long_pct": None,
                    "short_pct": None,
                    "status": "No data",
                    "report_date": None,
                }
            )
            continue

        latest = history[-1]
        longs = _as_float(latest.get("noncomm_long")) or 0.0
        shorts = _as_float(latest.get("noncomm_short")) or 0.0
        total = longs + shorts
        long_pct = round(longs / total * 100.0, 1) if total > 0 else None
        short_pct = round(100.0 - long_pct, 1) if long_pct is not None else None
        status = _positioning_status(long_pct)

        previous_net = _as_float(history[-2].get("noncomm_net")) if len(history) > 1 else None
        net = _as_float(latest.get("noncomm_net"))
        wow = round(net - previous_net, 0) if net is not None and previous_net is not None else None

        report_date = latest.get("report_date") or report_date
        rows.append(
            {
                "market": market,
                "label": cfg.CURRENCY_LABELS.get(market, market),
                "contract_name": latest.get("contract_name"),
                "long_pct": long_pct,
                "short_pct": short_pct,
                "net": _round(net, 0),
                "net_change_wow": wow,
                "status": status,
                "report_date": latest.get("report_date"),
            }
        )

    return {
        "key": "positioning",
        "index": 2,
        "title": "BIG BANK POSITIONING",
        "subtitle": "CFTC COT crowd meter",
        "rows": rows,
        "as_of": report_date,
    }


# ---------------------------------------------------------------------------
# Box 3 - real money flow
# ---------------------------------------------------------------------------
def _direction(value: float | None, flat_band: float = 0.0) -> str:
    if value is None:
        return "flat"
    if value > flat_band:
        return "up"
    if value < -flat_band:
        return "down"
    return "flat"


def _flow_verdict(price_dir: str, oi_dir: str) -> str:
    """REAL when open interest expands, FAKE when it contracts."""
    if oi_dir == "up":
        return "REAL"
    if oi_dir == "down":
        return "FAKE"
    return "—"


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
            (
                row
                for row in reversed(history[:-1])
                if _as_float(row.get("open_interest")) is not None
            ),
            None,
        )
        prior_oi = _as_float(prior_daily.get("open_interest")) if prior_daily else None
        if oi is not None and prior_oi:
            oi_change_abs = oi - prior_oi
            oi_change_pct = round(oi_change_abs / prior_oi * 100.0, 2)
            oi_basis = "1d"

        if oi_basis is None:
            # Weekly CFTC open interest gives an honest fallback before the
            # first two daily futures snapshots exist.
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

        price_dir = _direction(price_chg, 0.0)
        oi_dir = _direction(oi_change_pct, 0.0) if oi_change_pct is not None else "flat"
        verdict = _flow_verdict(price_dir, oi_dir) if oi_change_pct is not None else "—"

        rows.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "label": cfg.CURRENCY_LABELS.get(pair["cot"], symbol),
                "futures": pair["futures"],
                "price": _round(price, pair["decimals"]),
                "price_chg_pct": _round(price_chg, 2),
                "price_dir": price_dir,
                "volume": _round(volume, 0),
                "open_interest": _round(oi, 0),
                "oi_change": _round(oi_change_abs, 0),
                "oi_change_pct": oi_change_pct,
                "oi_dir": oi_dir,
                "oi_basis": oi_basis,
                "verdict": verdict,
                "as_of": latest.get("obs_date"),
            }
        )

    return {
        "key": "money_flow",
        "index": 3,
        "title": "REAL MONEY FLOW",
        "subtitle": "Futures volume & open interest",
        "rows": rows,
        "as_of": next((row["as_of"] for row in rows if row.get("as_of")), None),
    }


# ---------------------------------------------------------------------------
# Box 4 - option magnets
# ---------------------------------------------------------------------------
def compute_option_magnets(manual: dict, spots: dict[str, float | None]) -> dict:
    pairs = manual.get("pairs") or {}
    rows = []
    for pair in cfg.PAIRS:
        symbol = pair["symbol"]
        entry = pairs.get(symbol) or {}
        spot = _as_float(spots.get(symbol))
        strikes = []
        for strike in normalize_strikes(entry.get("strikes")):
            distance = None
            if spot is not None:
                distance = int(round((strike["strike"] - spot) / pair["pip_size"]))
            strikes.append(
                {
                    **strike,
                    "distance_pips": distance,
                }
            )
        rows.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "spot": _round(spot, pair["decimals"]),
                "decimals": pair["decimals"],
                "strikes": strikes,
                "iv_pct": _as_float(entry.get("iv_pct")),
            }
        )

    return {
        "key": "option_magnets",
        "index": 4,
        "title": "TODAY'S OPTION MAGNETS",
        "subtitle": f"{manual.get('expiry_label') or cfg.OPTIONS_EXPIRY_LABEL} expiry",
        "expiry_label": manual.get("expiry_label") or cfg.OPTIONS_EXPIRY_LABEL,
        "rows": rows,
        "as_of": manual.get("as_of"),
    }


# ---------------------------------------------------------------------------
# Box 5 - expected daily range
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
        closes = [
            _as_float(row.get("close"))
            for row in (price_history.get(symbol) or [])
            if _as_float(row.get("close")) is not None
        ]
        estimate = realized_vol_pct(closes)

        entry = pairs.get(symbol) or {}
        manual_iv = _as_float(entry.get("iv_pct"))
        iv = manual_iv if manual_iv is not None else estimate
        iv_source = "IV" if manual_iv is not None else ("Est" if estimate is not None else None)

        move = None
        low = high = None
        pips = None
        if spot is not None and iv is not None:
            move = spot * (iv / 100.0) / math.sqrt(cfg.TRADING_DAYS)
            low = round(spot - move, pair["decimals"])
            high = round(spot + move, pair["decimals"])
            pips = int(round(move / pair["pip_size"]))

        rows.append(
            {
                "symbol": symbol,
                "pair": pair_label(symbol),
                "spot": _round(spot, pair["decimals"]),
                "decimals": pair["decimals"],
                "pip_size": pair["pip_size"],
                "unit": "pts" if pair["class"] == "METAL" else "pips",
                "iv_pct": _round(iv, 2),
                "iv_source": iv_source,
                "move": _round(move, pair["decimals"]),
                "move_units": pips,
                "low": low,
                "high": high,
            }
        )

    return {
        "key": "expected_range",
        "index": 5,
        "title": "DAILY EXPECTED RANGE",
        "subtitle": "Options implied vol · one-day limit",
        "rows": rows,
        "as_of": manual.get("as_of"),
    }


# ---------------------------------------------------------------------------
# assembly
# ---------------------------------------------------------------------------
def build_boxes(
    *,
    us_2y: float | None,
    manual: dict,
    spots: dict[str, float | None],
    cot_by_market: dict[str, Sequence[dict]],
    futures: dict[str, Sequence[dict]],
    price_history: dict[str, Sequence[dict]],
) -> dict:
    return {
        "rate_gap": compute_rate_gap(us_2y, manual),
        "positioning": compute_positioning(cot_by_market),
        "money_flow": compute_money_flow(futures, cot_by_market),
        "option_magnets": compute_option_magnets(manual, spots),
        "expected_range": compute_expected_range(manual, spots, price_history),
    }
