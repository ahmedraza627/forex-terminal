"""4-layer institutional confluence engine.

Pure, deterministic scoring functions. Nothing here touches the network: the
callers (sync scripts / process_fx_session) hand in plain dicts, which keeps the
whole engine unit-testable offline.

Layer contract
--------------
Every layer returns a dict with:

    layer       int 1..4
    title       str
    weight      float (see fx_config.LAYER_WEIGHTS)
    usd_bias    float in [-1, 1]   (+ = USD bullish / hawkish)
    label       str  human readable verdict
    available   bool data present
    stale       bool data older than its staleness budget
    detail      dict raw numbers for the UI
    summary     str  one-line desk note

Layers 1-3 are directional. Layer 4 is a hard risk gate (news lock) and a
conviction discount, so its directional bias is always 0.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Sequence

import fx_config as cfg
from fx_math import (
    atr,
    atr_series,
    clamp,
    classify_atr_state,
    cot_flag,
    cot_index,
    mean,
    pct_change,
    trend_label,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _norm(value: float, scale: float) -> float:
    """Scale a raw change into [-1, 1] with a full-conviction band of `scale`."""
    if scale <= 0:
        return 0.0
    return clamp(value / scale)


def _layer_stub(layer: int, reason: str, **extra: Any) -> dict:
    return {
        "layer": layer,
        "title": cfg.LAYER_TITLES[layer],
        "weight": cfg.LAYER_WEIGHTS[layer],
        "usd_bias": 0.0,
        "label": "NO DATA",
        "available": False,
        "stale": False,
        "detail": {"reason": reason},
        "summary": reason,
        **extra,
    }


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _is_stale(obs_date: str | None, max_age_days: int, as_of: date | None = None) -> bool:
    parsed = _parse_date(obs_date)
    if parsed is None:
        return True
    as_of = as_of or date.today()
    return (as_of - parsed).days > max_age_days


def _usd_label(bias: float, bull: str, bear: str) -> str:
    if bias >= 0.2:
        return bull
    if bias <= -0.2:
        return bear
    return "NEUTRAL"


# ---------------------------------------------------------------------------
# Layer 1 - Macro / rate differential
# ---------------------------------------------------------------------------
def compute_macro_layer(rows: Sequence[dict], as_of: date | None = None) -> dict:
    usable = [row for row in rows if row.get("dgs10") is not None]
    if len(usable) < 5:
        return _layer_stub(1, "Insufficient yield history")

    latest = usable[-1]
    lookback = usable[-cfg.MACRO_LOOKBACK_ROWS] if len(usable) > cfg.MACRO_LOOKBACK_ROWS else usable[0]

    ten_now = latest.get("dgs10")
    ten_prev = lookback.get("dgs10")
    spread_now = latest.get("spread_10y2y")
    spread_prev = lookback.get("spread_10y2y")
    fed_now = latest.get("fedfunds")
    fed_prev = usable[-min(len(usable), 63)].get("fedfunds")  # ~3 months back

    ten_chg_bp = (ten_now - ten_prev) * 100.0 if ten_now is not None and ten_prev is not None else 0.0
    spread_chg_bp = (
        (spread_now - spread_prev) * 100.0
        if spread_now is not None and spread_prev is not None
        else 0.0
    )
    fed_chg_bp = (
        (fed_now - fed_prev) * 100.0 if fed_now is not None and fed_prev is not None else 0.0
    )

    usd_bias = round(
        0.50 * _norm(ten_chg_bp, 25.0)
        + 0.30 * _norm(spread_chg_bp, 25.0)
        + 0.20 * _norm(fed_chg_bp, 50.0),
        4,
    )
    label = _usd_label(usd_bias, "HAWKISH / USD BULLISH", "DOVISH / USD BEARISH")

    return {
        "layer": 1,
        "title": cfg.LAYER_TITLES[1],
        "weight": cfg.LAYER_WEIGHTS[1],
        "usd_bias": usd_bias,
        "label": label,
        "available": True,
        "stale": _is_stale(latest.get("obs_date"), cfg.MACRO_STALE_DAYS, as_of),
        "detail": {
            "as_of": latest.get("obs_date"),
            "dgs10": latest.get("dgs10"),
            "dgs2": latest.get("dgs2"),
            "fedfunds": latest.get("fedfunds"),
            "spread_10y2y": spread_now,
            "ten_year_chg_bp": round(ten_chg_bp, 1),
            "spread_chg_bp": round(spread_chg_bp, 1),
            "fed_chg_bp": round(fed_chg_bp, 1),
            "ten_year_trend": trend_label(ten_chg_bp, 5.0),
            "source": latest.get("source"),
        },
        "summary": (
            f"10Y {ten_now:.2f}% ({ten_chg_bp:+.0f}bp), 2s10s {spread_now:+.2f} "
            f"({spread_chg_bp:+.0f}bp)"
            if ten_now is not None and spread_now is not None
            else "Yield history too short for a spread read"
        ),
    }


# ---------------------------------------------------------------------------
# Layer 2 - CFTC positioning
# ---------------------------------------------------------------------------
def compute_cot_layer(cot_by_market: dict[str, Sequence[dict]], as_of: date | None = None) -> dict:
    markets: dict[str, dict] = {}
    usd_parts: list[float] = []
    newest_date: str | None = None

    # Speculators long a non-USD contract are short USD; long DXY is long USD.
    usd_sign = {market: (1.0 if market == "DXY" else -1.0) for market in cot_by_market}

    for market, rows in cot_by_market.items():
        usable = [row for row in rows if row.get("noncomm_net") is not None]
        if not usable:
            continue
        latest = usable[-1]
        series = [row["noncomm_net"] for row in usable]
        index = cot_index(series, latest["noncomm_net"])
        flag = cot_flag(index, latest["noncomm_net"])

        previous = usable[-2]["noncomm_net"] if len(usable) > 1 else None
        wow = (
            latest["noncomm_net"] - previous
            if previous is not None
            else float(latest.get("net_change_wow") or 0.0)
        )

        commercial_net = latest.get("commercial_net")
        markets[market] = {
            "market": market,
            "contract_name": latest.get("contract_name") or cfg.COT_MARKETS.get(market, market),
            "report_date": latest.get("report_date"),
            "noncomm_net": round(float(latest["noncomm_net"]), 2),
            "noncomm_long": latest.get("noncomm_long"),
            "noncomm_short": latest.get("noncomm_short"),
            "commercial_net": commercial_net,
            "net_change_wow": round(float(wow), 2),
            "cot_index": index,
            "extreme": flag,
            "weeks": len(series),
        }
        usd_parts.append(usd_sign.get(market, 0.0) * (index / 50.0 - 1.0))
        if latest.get("report_date") and (newest_date is None or latest["report_date"] > newest_date):
            newest_date = latest["report_date"]

    if not usd_parts:
        return _layer_stub(2, "No CFTC contract data")

    usd_bias = round(mean(usd_parts), 4)
    label = _usd_label(usd_bias, "SPECS LONG USD", "SPECS SHORT USD")
    crowded = [m for m, data in markets.items() if data["extreme"] != "BALANCED"]

    return {
        "layer": 2,
        "title": cfg.LAYER_TITLES[2],
        "weight": cfg.LAYER_WEIGHTS[2],
        "usd_bias": usd_bias,
        "label": label,
        "available": True,
        "stale": _is_stale(newest_date, cfg.COT_STALE_DAYS, as_of),
        "detail": {
            "as_of": newest_date,
            "markets": markets,
            "coverage": len(usd_parts),
            "crowded": crowded,
        },
        "summary": " · ".join(
            f"{m} {data['cot_index']:.0f}%" for m, data in sorted(markets.items())
        ),
    }


# ---------------------------------------------------------------------------
# Layer 3 - Intermarket regime
# ---------------------------------------------------------------------------
def classify_regime(spx_change_20d: float, vix_level: float) -> str:
    if spx_change_20d >= 0.5 and vix_level < 18.0:
        return "RISK-ON"
    if spx_change_20d <= -0.5 or vix_level >= 22.0:
        return "RISK-OFF"
    return "MIXED/CHOP"


def compute_intermarket_layer(prices: dict[str, Sequence[dict]], as_of: date | None = None) -> dict:
    dxy = prices.get("DXY") or []
    spx = prices.get("SPX") or []
    vix_rows = prices.get("VIX") or []
    gold = prices.get("XAUUSD") or []

    dxy_closes = [row["close"] for row in dxy if row.get("close") is not None]
    if len(dxy_closes) < 25:
        return _layer_stub(3, "DXY history insufficient")
    spx_closes = [row["close"] for row in spx if row.get("close") is not None]
    if len(spx_closes) < 21:
        return _layer_stub(3, "S&P 500 history insufficient")
    vix_closes = [row["close"] for row in vix_rows if row.get("close") is not None]
    if not vix_closes:
        return _layer_stub(3, "VIX history insufficient")

    vix_level = float(vix_closes[-1])
    spx_chg = pct_change(spx_closes, 20)
    regime = classify_regime(spx_chg, vix_level)

    dxy_chg = pct_change(dxy_closes, 20)
    dxy_trend = _norm(dxy_chg, 2.0)  # +/-2% over a month = full conviction

    risk_usd = {"RISK-OFF": 0.35, "RISK-ON": -0.15, "MIXED/CHOP": 0.0}[regime]

    gold_usd = 0.0
    gold_closes = [row["close"] for row in gold if row.get("close") is not None]
    if len(gold_closes) > 21:
        gold_usd = -_norm(pct_change(gold_closes, 20), 3.0)

    usd_bias = round(0.60 * dxy_trend + 0.25 * risk_usd + 0.15 * gold_usd, 4)

    highs = [row["high"] for row in dxy if row.get("high") is not None]
    lows = [row["low"] for row in dxy if row.get("low") is not None]
    closes = [row["close"] for row in dxy if row.get("close") is not None]
    atr14 = atr(highs, lows, closes, cfg.ATR_PERIOD)
    atr_history = atr_series(highs, lows, closes, cfg.ATR_PERIOD)[-60:]
    atr_state = classify_atr_state(atr14, atr_history)

    if dxy_trend >= 0.2:
        alignment = "DXY BULLISH"
    elif dxy_trend <= -0.2:
        alignment = "DXY BEARISH"
    else:
        alignment = "DXY NEUTRAL"

    return {
        "layer": 3,
        "title": cfg.LAYER_TITLES[3],
        "weight": cfg.LAYER_WEIGHTS[3],
        "usd_bias": usd_bias,
        "label": alignment,
        "available": True,
        "stale": _is_stale(dxy[-1].get("obs_date"), cfg.INTERMARKET_STALE_DAYS, as_of),
        "detail": {
            "as_of": dxy[-1].get("obs_date"),
            "regime": regime,
            "dxy_alignment": alignment,
            "dxy_close": round(dxy_closes[-1], 4),
            "dxy_change_1d_pct": pct_change(dxy_closes, 1),
            "dxy_change_20d_pct": dxy_chg,
            "spx_change_20d_pct": spx_chg,
            "vix": round(vix_level, 2),
            "vix_change_1d_pct": pct_change(vix_closes, 1),
            "vix_change_20d_pct": pct_change(vix_closes, 20),
            "gold_change_20d_pct": pct_change(gold_closes, 20) if len(gold_closes) > 21 else None,
            "atr14": atr14,
            "atr_state": atr_state,
        },
        "summary": f"{regime} · {alignment} · ATR {atr_state} (VIX {vix_level:.1f})",
    }


# ---------------------------------------------------------------------------
# Layer 4 - Event risk / news lock
# ---------------------------------------------------------------------------
def compute_news_layer(
    events: Sequence[dict],
    now: datetime | None = None,
    currencies: tuple[str, ...] | None = None,
) -> dict:
    from sync_news_calendar import is_news_lock_active, next_event, parse_event_time

    now = now or datetime.now(timezone.utc)
    currencies = currencies or cfg.NEWS_CURRENCIES
    relevant = [e for e in events if e.get("currency") in currencies]
    if not relevant:
        return {
            "layer": 4,
            "title": cfg.LAYER_TITLES[4],
            "weight": cfg.LAYER_WEIGHTS[4],
            "usd_bias": 0.0,
            "label": "CALENDAR EMPTY",
            "available": False,
            "stale": True,
            "news_lock": False,
            "detail": {"events": [], "lock": {"active": False}, "next": None},
            "summary": "No high-impact USD/EUR/GBP events cached",
        }

    lock = is_news_lock_active(relevant, now, currencies)
    upcoming = next_event(relevant, now)
    newest_cached = max((e.get("event_time_utc") or "") for e in relevant)
    stale = _is_stale(newest_cached[:10], cfg.NEWS_STALE_DAYS)

    # Event density inside 24h reduces conviction without blocking entries.
    near_term = [
        e
        for e in relevant
        if parse_event_time(e.get("event_time_utc") or "")
        and 0 <= (parse_event_time(e["event_time_utc"]) - now).total_seconds() <= 86400
    ]
    if lock["active"]:
        label = "NEWS LOCK"
    elif near_term:
        label = f"{len(near_term)} HIGH-IMPACT <24H"
    else:
        label = "CLEAR"

    return {
        "layer": 4,
        "title": cfg.LAYER_TITLES[4],
        "weight": cfg.LAYER_WEIGHTS[4],
        "usd_bias": 0.0,
        "label": label,
        "available": True,
        "stale": stale,
        "news_lock": bool(lock["active"]),
        "detail": {
            "lock": lock,
            "next": upcoming,
            "near_term_count": len(near_term),
            "events": relevant[:40],
            "window": f"±{cfg.NEWS_LOCK_MINUTES} min",
            "timezone": cfg.TIMEZONE_LABEL,
        },
        "summary": (
            f"LOCK until {lock['until_utc']}"
            if lock["active"]
            else (f"Next: {upcoming['event_time_pkt']} PKT {upcoming['title']}" if upcoming else "No upcoming releases")
        ),
    }


# ---------------------------------------------------------------------------
# Confluence scoring
# ---------------------------------------------------------------------------
POSTURE_LONG = "LONG BIAS ONLY"
POSTURE_SHORT = "SHORT BIAS ONLY"
POSTURE_STAND_ASIDE = "STAND ASIDE / CHOP"
POSTURE_LOW_CONVICTION = "STAND ASIDE / LOW CONVICTION"
POSTURE_NEWS_LOCK = "NEWS LOCK (NO ENTRY)"


def instrument_profile(symbol: str) -> dict:
    """Sensitivity profile for a tradeable expression (see fx_config)."""
    return cfg.INSTRUMENT_PROFILES.get(symbol, cfg.DEFAULT_PROFILE)


def price_divergence(
    symbol: str, net: float, change_20d_pct: float | None
) -> dict[str, Any]:
    """Compare the instrument's own 20-day move with the direction of the flow.

    `net` is already instrument-directional, so a positive `alignment` means
    price and flow agree. A reading against the flow (e.g. gold rallying while
    the USD stack is bullish) is the only case that discounts the score.
    """
    profile = instrument_profile(symbol)
    block: dict[str, Any] = {
        "price_change_20d_pct": None,
        "price_bias": None,
        "alignment": None,
        "ratio": 0.0,
        "against_flow": False,
    }
    if change_20d_pct is None:
        return block

    try:
        change = float(change_20d_pct)
    except (TypeError, ValueError):
        return block

    price_bias = round(_norm(change, float(profile["momentum_scale_pct"])), 4)
    block["price_change_20d_pct"] = round(change, 3)
    block["price_bias"] = price_bias
    if abs(net) < 1e-9:
        return block

    alignment = round(price_bias * (1.0 if net > 0 else -1.0), 4)
    ratio = round(max(0.0, -alignment), 4)
    block["alignment"] = alignment
    block["ratio"] = ratio
    block["against_flow"] = ratio >= cfg.DIVERGENCE_NOTE_RATIO
    return block


def score_instrument(
    symbol: str,
    layers: dict[int, dict],
    regime: str | None = None,
    atr_state: str | None = None,
    price_change_20d_pct: float | None = None,
) -> dict:
    """Turn the four layers into one audited, instrument-aware directional posture."""
    sign = cfg.PAIR_SIGN.get(symbol, -1.0)
    profile = instrument_profile(symbol)
    weights = profile["layer_weights"]
    required = (1, 2, 3)

    missing = [layers[n]["title"] for n in required if not layers.get(n, {}).get("available")]
    stale = [layers[n]["title"] for n in required if layers.get(n, {}).get("available") and layers[n].get("stale")]

    pair_biases = {
        n: round(float(layers.get(n, {}).get("usd_bias", 0.0)) * sign, 4) for n in (1, 2, 3, 4)
    }
    net = sum(weights[n] * pair_biases[n] for n in (1, 2, 3, 4))
    flow_score = round(clamp(50.0 + 50.0 * net, 0.0, 100.0), 1)

    divergence = price_divergence(symbol, net, price_change_20d_pct)
    discount = float(profile["divergence_penalty"]) * divergence["ratio"]
    score = round(clamp(50.0 + (flow_score - 50.0) * (1.0 - discount), 0.0, 100.0), 1)

    news_lock = bool(layers.get(4, {}).get("news_lock"))
    news_detail = layers.get(4, {}).get("detail", {})

    directional = [pair_biases[n] for n in required]
    positives = [b for b in directional if b > cfg.CONTRADICTION_ABS_BIAS]
    negatives = [b for b in directional if b < -cfg.CONTRADICTION_ABS_BIAS]
    contradiction = bool(positives) and bool(negatives)

    support_sign = 1 if net > 0 else -1
    supporting = [
        n
        for n in required
        if abs(pair_biases[n]) >= cfg.SUPPORT_MIN_ABS_BIAS and pair_biases[n] * support_sign > 0
    ]

    # Conviction is direction-aware. The score is USD-centric, so a bearish
    # stack sits low on the 0-100 scale by construction; a short's conviction
    # is therefore measured from the other end of the scale.
    bias_side = "LONG" if net > 0 else "SHORT"
    conviction = round(score if bias_side == "LONG" else 100.0 - score, 1)

    reasons: list[str] = []
    if missing:
        posture = POSTURE_STAND_ASIDE
        reason = "Missing layer data: " + ", ".join(missing)
    elif stale:
        posture = POSTURE_STAND_ASIDE
        reason = "Stale data: " + ", ".join(stale)
    elif news_lock:
        posture = POSTURE_NEWS_LOCK
        reason = "High-impact release inside the ±30 minute lock window"
    elif regime == "MIXED/CHOP" and atr_state == "HIGH":
        posture = POSTURE_STAND_ASIDE
        reason = "Chop regime with high volatility - no edge"
    elif contradiction:
        posture = POSTURE_STAND_ASIDE
        reason = "Layer contradiction (macro vs intermarket disagree)"
    elif len(supporting) < cfg.MIN_SUPPORTING_LAYERS:
        posture = POSTURE_STAND_ASIDE
        reason = "Insufficient layer confluence"
    elif divergence["ratio"] >= cfg.DIVERGENCE_BLOCK_RATIO:
        # Price is running against the flow: the layer edge may be real, but the
        # market is not paying it yet, so publish no tradeable posture.
        posture = POSTURE_LOW_CONVICTION
        reason = (
            f"{symbol} price {divergence['price_change_20d_pct']:+.1f}% over 20d "
            f"fights the {bias_side.lower()} flow (divergence {divergence['ratio']:.2f})"
        )
    elif conviction < cfg.MIN_CONVICTION_SCORE:
        # Confluence gates passed, but the edge is under the hard floor.
        posture = POSTURE_LOW_CONVICTION
        reason = (
            f"{bias_side.title()} conviction {conviction:.1f} below the "
            f"{cfg.MIN_CONVICTION_SCORE:.1f} floor"
        )
    elif bias_side == "LONG" and score >= cfg.LONG_THRESHOLD:
        posture = POSTURE_LONG
        reason = f"{len(supporting)}/3 directional layers aligned long"
    elif bias_side == "SHORT" and score <= cfg.SHORT_THRESHOLD:
        posture = POSTURE_SHORT
        reason = f"{len(supporting)}/3 directional layers aligned short"
    else:
        posture = POSTURE_LOW_CONVICTION
        reason = (
            f"Score {score:.1f} inside the {cfg.SHORT_THRESHOLD:.0f}-"
            f"{cfg.LONG_THRESHOLD:.0f} band - bias {bias_side.lower()}, no directional edge"
        )

    reasons.append(reason)
    if divergence["against_flow"]:
        reasons.append(
            f"price/flow divergence {divergence['ratio']:.2f} "
            f"({divergence['price_change_20d_pct']:+.1f}% 20d)"
        )

    breakdown = []
    for n in (1, 2, 3, 4):
        layer = layers.get(n, {})
        breakdown.append(
            {
                "layer": n,
                "title": layer.get("title", cfg.LAYER_TITLES[n]),
                "weight": weights[n],
                "usd_bias": round(float(layer.get("usd_bias", 0.0)), 4),
                "pair_bias": pair_biases[n],
                "label": layer.get("label", "NO DATA"),
                "available": bool(layer.get("available")),
                "stale": bool(layer.get("stale")),
                "contribution": round(weights[n] * pair_biases[n] * 50.0, 2),
                "summary": layer.get("summary", ""),
                "detail": layer.get("detail", {}),
            }
        )

    return {
        "symbol": symbol,
        "score": score,
        "flow_score": flow_score,
        "net_bias": round(net, 4),
        "bias_side": bias_side,
        "conviction": conviction,
        "correlation_group": profile["correlation_group"],
        "divergence": divergence,
        "direction": "LONG" if posture == POSTURE_LONG else ("SHORT" if posture == POSTURE_SHORT else "NONE"),
        "posture": posture,
        "tradeable": posture in (POSTURE_LONG, POSTURE_SHORT),
        "news_lock": news_lock,
        "news_lock_detail": news_detail.get("lock", {}),
        "supporting_layers": [f"L{n}" for n in supporting],
        "support_count": len(supporting),
        "contradiction": contradiction,
        "reason": "; ".join(reasons),
        "layer_breakdown": breakdown,
        "next_event": news_detail.get("next"),
    }


def build_desk(
    symbols: Sequence[str],
    layers: dict[int, dict],
    regime: str | None,
    atr_state: str | None,
    price_changes: dict[str, float | None] | None = None,
) -> list[dict]:
    """Score every instrument with its own weights and price-divergence read."""
    price_changes = price_changes or {}
    return [
        score_instrument(symbol, layers, regime, atr_state, price_changes.get(symbol))
        for symbol in symbols
    ]


# Re-export priority brief helpers so callers can import them from either module.
try:
    import priority_brief  # noqa: E402
except Exception:  # pragma: no cover - defensive
    priority_brief = None  # type: ignore

if priority_brief is not None:
    build_priority_brief = priority_brief.build_priority_brief
    build_priority_summary = priority_brief.build_priority_summary
    build_horizon_summary = priority_brief.build_horizon_summary
    build_priority_and_timeframe_brief = priority_brief.build_priority_and_timeframe_brief
    build_brief = priority_brief.build_brief
    generate_priority_brief = priority_brief.generate_priority_brief
    priority_brief_fn = priority_brief.priority_brief
