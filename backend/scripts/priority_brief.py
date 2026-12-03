"""Plain-English priority and timeframe brief for the data-only terminal.

This module turns an already-assembled session snapshot (or a raw layer stack)
into a concise, non-jargony summary that a trader can read before drilling into
the underlying macro, COT and intermarket panels. It never emits trade signals,
prop rules, news locks or technical indicators.
"""

from __future__ import annotations

from typing import Any

COT_SYMBOL_MAP = {
    "EURUSD": "EUR",
    "GBPUSD": "GBP",
    "USDJPY": "JPY",
    "AUDUSD": "AUD",
    "USDCAD": "CAD",
    "USDCHF": "CHF",
    "XAUUSD": "GOLD",
}


SESSION_WHEN = {
    "ASIAN": "Asian session: watch during early hours and lighter liquidity.",
    "LONDON KILLZONE": "London session: watch around the London open.",
    "NY KILLZONE": "New York session: watch around the US open.",
    "OFF-HOURS": "Off-hours: monitor, but liquidity is thinner.",
}


def _fmt_signed(value: Any, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    sign = "+" if number >= 0 else ""
    return f"{sign}{number:.{digits}f}%"


def _regime(snapshot: dict[str, Any]) -> dict[str, Any]:
    regime = snapshot.get("regime")
    intermarket = snapshot.get("intermarket") or {}
    merged = dict(intermarket) if isinstance(intermarket, dict) else {}
    if isinstance(regime, dict):
        merged.update({k: v for k, v in regime.items() if v is not None})
    elif isinstance(regime, str):
        merged.setdefault("label", regime)
    if "label" not in merged:
        merged["label"] = "MIXED/CHOP"
    return merged


def _cot_markets(snapshot: dict[str, Any]) -> dict[str, Any]:
    cot = snapshot.get("cot") or {}
    markets = cot.get("markets")
    if isinstance(markets, dict):
        return markets
    # Allow a layer-style cot dict.
    detail = cot.get("detail") if isinstance(cot, dict) else None
    if isinstance(detail, dict) and isinstance(detail.get("markets"), dict):
        return detail["markets"]
    return {}


def _as_snapshot(first: Any, **kwargs: Any) -> dict[str, Any]:
    """Accept either a full snapshot dict or a raw layer stack plus kwargs."""
    if isinstance(first, dict) and (
        "markets" in first or "regime" in first or "macro" in first or "priority_brief" in first
    ):
        snapshot = dict(first)
    elif isinstance(first, dict) and all(isinstance(key, int) for key in first):
        # Layer stack: {1: macro, 2: cot, 3: intermarket, 4: news}
        layers = first
        regime_label = kwargs.get("regime") or (layers.get(3, {}).get("detail", {}) or {}).get("regime")
        atr_state = kwargs.get("atr_state") or (layers.get(3, {}).get("detail", {}) or {}).get("atr_state")
        vix = kwargs.get("vix")
        if vix is None:
            vix = (layers.get(3, {}).get("detail", {}) or {}).get("vix")
        dxy_20 = kwargs.get("dxy_change_20d_pct")
        if dxy_20 is None:
            dxy_20 = (layers.get(3, {}).get("detail", {}) or {}).get("dxy_change_20d_pct")
        dxy_1 = kwargs.get("dxy_change_1d_pct")
        if dxy_1 is None:
            dxy_1 = (layers.get(3, {}).get("detail", {}) or {}).get("dxy_change_1d_pct")
        vix_1 = kwargs.get("vix_change_1d_pct")
        if vix_1 is None:
            vix_1 = (layers.get(3, {}).get("detail", {}) or {}).get("vix_change_1d_pct")
        vix_20 = kwargs.get("vix_change_20d_pct")
        if vix_20 is None:
            vix_20 = (layers.get(3, {}).get("detail", {}) or {}).get("vix_change_20d_pct")
        spx_20 = kwargs.get("spx_change_20d_pct")
        if spx_20 is None:
            spx_20 = (layers.get(3, {}).get("detail", {}) or {}).get("spx_change_20d_pct")
        gold_20 = kwargs.get("gold_change_20d_pct")
        if gold_20 is None:
            gold_20 = (layers.get(3, {}).get("detail", {}) or {}).get("gold_change_20d_pct")

        macro_layer = layers.get(1, {}) or {}
        macro_detail = macro_layer.get("detail", {}) if isinstance(macro_layer, dict) else {}
        cot_layer = layers.get(2, {}) or {}
        cot_detail = cot_layer.get("detail", {}) if isinstance(cot_layer, dict) else {}

        snapshot = {
            "session_label": kwargs.get("session_label") or kwargs.get("session") or "UNKNOWN",
            "regime": {
                "label": regime_label or "MIXED/CHOP",
                "dxy_alignment": (layers.get(3, {}).get("detail", {}) or {}).get("dxy_alignment", "DXY NEUTRAL"),
                "atr_state": atr_state or "NORMAL",
                "atr14": (layers.get(3, {}).get("detail", {}) or {}).get("atr14", 0.0),
                "vix": vix if vix is not None else 0.0,
                "dxy_close": (layers.get(3, {}).get("detail", {}) or {}).get("dxy_close", 0.0),
                "dxy_change_1d_pct": dxy_1,
                "dxy_change_20d_pct": dxy_20 if dxy_20 is not None else 0.0,
                "spx_change_20d_pct": spx_20 if spx_20 is not None else 0.0,
                "gold_change_20d_pct": gold_20,
                "vix_change_1d_pct": vix_1,
                "vix_change_20d_pct": vix_20,
            },
            "macro": {
                "label": macro_layer.get("label", "NO DATA") if isinstance(macro_layer, dict) else "NO DATA",
                "usd_bias": macro_layer.get("usd_bias", 0.0) if isinstance(macro_layer, dict) else 0.0,
                **(macro_detail if isinstance(macro_detail, dict) else {}),
            },
            "cot": {
                "label": cot_layer.get("label", "NO DATA") if isinstance(cot_layer, dict) else "NO DATA",
                "usd_bias": cot_layer.get("usd_bias", 0.0) if isinstance(cot_layer, dict) else 0.0,
                "as_of": cot_detail.get("as_of") if isinstance(cot_detail, dict) else None,
                "markets": cot_detail.get("markets", {}) if isinstance(cot_detail, dict) else {},
            },
            "intermarket": {
                "regime": regime_label or "MIXED/CHOP",
                "dxy_close": (layers.get(3, {}).get("detail", {}) or {}).get("dxy_close", 0.0),
                "dxy_change_1d_pct": dxy_1,
                "dxy_change_20d_pct": dxy_20 if dxy_20 is not None else 0.0,
                "vix": vix if vix is not None else 0.0,
                "vix_change_1d_pct": vix_1,
                "vix_change_20d_pct": vix_20,
                "atr_state": atr_state or "NORMAL",
                "atr14": (layers.get(3, {}).get("detail", {}) or {}).get("atr14", 0.0),
                "spx_change_20d_pct": spx_20 if spx_20 is not None else 0.0,
                "gold_change_20d_pct": gold_20,
            },
            "markets": kwargs.get("markets") or [],
            "data_status": kwargs.get("data_status") or {},
        }
    else:
        snapshot = {}
        for key in ("session_label", "session", "regime", "macro", "cot", "intermarket", "markets", "data_status"):
            if key in kwargs:
                snapshot[key] = kwargs[key]
        if "session" in snapshot and "session_label" not in snapshot:
            snapshot["session_label"] = snapshot.pop("session")

    # Overlay any explicit kwargs onto a snapshot.
    for key in ("session_label", "regime", "macro", "cot", "intermarket", "markets", "data_status"):
        if key in kwargs and kwargs[key] is not None:
            snapshot[key] = kwargs[key]

    if "session" in kwargs and kwargs["session"] is not None and "session_label" not in snapshot:
        snapshot["session_label"] = kwargs["session"]

    snapshot.setdefault("session_label", "UNKNOWN")
    snapshot.setdefault("markets", [])
    snapshot.setdefault("regime", {})
    snapshot.setdefault("macro", {})
    snapshot.setdefault("cot", {})
    snapshot.setdefault("intermarket", {})
    return snapshot


def _focus_rows(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    cot_markets = _cot_markets(snapshot)
    regime = _regime(snapshot)
    session_label = snapshot.get("session_label", "UNKNOWN")
    when = SESSION_WHEN.get(session_label, f"During the {session_label} session.")
    regime_label = regime.get("label", "MIXED/CHOP")
    rows: list[dict[str, Any]] = []

    for market in snapshot.get("markets", []) or []:
        symbol = market.get("symbol")
        if not symbol:
            continue
        cot_code = COT_SYMBOL_MAP.get(symbol)
        cot_row = cot_markets.get(cot_code) if cot_code else None

        score = 0.0
        reasons: list[str] = []

        move_1d = market.get("change_pct_1d")
        if move_1d is not None:
            try:
                mv = float(move_1d)
                score += abs(mv) * 3.0
                reasons.append(f"moved {mv:+.2f}% today")
            except (TypeError, ValueError):
                pass

        move_20d = market.get("change_pct_20d")
        if move_20d is not None:
            try:
                mv20 = float(move_20d)
                score += abs(mv20)
                reasons.append(f"{mv20:+.2f}% over 20 days")
            except (TypeError, ValueError):
                pass

        cot_extreme = None
        cot_percentile = None
        cot_weekly = None
        if isinstance(cot_row, dict):
            cot_extreme = cot_row.get("extreme")
            cot_percentile = cot_row.get("cot_index")
            cot_weekly = cot_row.get("net_change_wow")
            if cot_extreme and cot_extreme != "BALANCED":
                score += 4.0
                reasons.append(f"institutional positioning is {str(cot_extreme).lower()}")
            if cot_weekly is not None:
                try:
                    weekly = float(cot_weekly)
                    score += min(abs(weekly) / 50000.0, 1.0) * 3.0
                    if abs(weekly) >= 5000:
                        reasons.append(f"positioning shifted {weekly:+,.0f} contracts this week")
                except (TypeError, ValueError):
                    pass

        if not reasons:
            reasons.append("limited fresh movement in the latest snapshot")

        reasons.append(f"macro/risk backdrop is {regime_label.lower()}")

        rows.append(
            {
                "rank": 0,
                "symbol": symbol,
                "name": market.get("name") or symbol,
                "asset_class": market.get("class") or market.get("asset_class"),
                "focus_score": round(score, 3),
                "why": "; ".join(reasons).capitalize(),
                "when": when,
                "move_1d_pct": move_1d,
                "move_20d_pct": move_20d,
                "cot_extreme": cot_extreme,
                "cot_percentile": cot_percentile,
                "cot_weekly_change": cot_weekly,
            }
        )

    rows.sort(key=lambda item: (-item["focus_score"], item["symbol"]))
    for index, item in enumerate(rows, start=1):
        item["rank"] = index
    return rows


def _short_term(snapshot: dict[str, Any]) -> str:
    regime = _regime(snapshot)
    vix = regime.get("vix")
    vix_change = regime.get("vix_change_1d_pct")
    atr_state = regime.get("atr_state", "NORMAL")
    session_label = snapshot.get("session_label", "UNKNOWN")
    when = SESSION_WHEN.get(session_label, f"During the {session_label} session.")

    if vix is None:
        vol_read = "Volatility data is unavailable in this snapshot."
    else:
        try:
            v = float(vix)
            change_text = ""
            if vix_change is not None:
                try:
                    change_text = f" ({float(vix_change):+.1f}% today)"
                except (TypeError, ValueError):
                    change_text = ""
            if v >= 22:
                vol_read = f"Volatility is elevated (VIX {v:.1f}{change_text}), so expect wider swings."
            elif v <= 16:
                vol_read = f"Volatility is subdued (VIX {v:.1f}{change_text}), so short-term moves may be smaller."
            else:
                vol_read = f"Volatility is moderate (VIX {v:.1f}{change_text})."
        except (TypeError, ValueError):
            vol_read = "Volatility data is unavailable in this snapshot."

    movers = sorted(
        (m for m in snapshot.get("markets", []) or [] if m.get("change_pct_1d") is not None),
        key=lambda m: abs(float(m["change_pct_1d"])),
        reverse=True,
    )[:3]
    if movers:
        mover_text = ", ".join(
            f"{m.get('symbol')} ({_fmt_signed(m.get('change_pct_1d'))})" for m in movers
        )
        watch_text = f" Watch first: {mover_text}."
    else:
        watch_text = " No single asset has a standout one-day move."

    return f"{vol_read} ATR is {atr_state}. {when}{watch_text}"


def _medium_term(snapshot: dict[str, Any]) -> str:
    regime = _regime(snapshot)
    dxy_20 = regime.get("dxy_change_20d_pct")
    regime_label = regime.get("label", "MIXED/CHOP")
    cot_markets = _cot_markets(snapshot)

    if dxy_20 is None:
        trend_text = "The 20-day dollar trend is unavailable."
    else:
        try:
            d = float(dxy_20)
            if d >= 1.0:
                trend_text = f"The dollar has strengthened over 20 days (DXY {_fmt_signed(d)})."
            elif d <= -1.0:
                trend_text = f"The dollar has weakened over 20 days (DXY {_fmt_signed(d)})."
            else:
                trend_text = f"The dollar is roughly flat over 20 days (DXY {_fmt_signed(d)})."
        except (TypeError, ValueError):
            trend_text = "The 20-day dollar trend is unavailable."

    crowded = [
        f"{code} ({data.get('extreme')}, {data.get('cot_index'):.1f} percentile)"
        for code, data in cot_markets.items()
        if isinstance(data, dict) and data.get("extreme") and data.get("extreme") != "BALANCED"
    ]
    if crowded:
        risk_text = " Crowded positioning to monitor for unwind risk: " + ", ".join(crowded) + "."
    else:
        risk_text = " COT positioning is not at a crowded extreme in the latest report."

    return f"{trend_text} Risk mood is {regime_label}.{risk_text}"


def _long_term(snapshot: dict[str, Any]) -> str:
    macro = snapshot.get("macro") or {}
    regime = _regime(snapshot)
    regime_label = regime.get("label", "MIXED/CHOP")
    vix = regime.get("vix")

    dgs10 = macro.get("dgs10")
    dgs2 = macro.get("dgs2")
    spread = macro.get("spread_10y2y")
    ten_chg = macro.get("ten_year_chg_bp")

    rate_bits: list[str] = []
    if dgs10 is not None:
        rate_bits.append(f"10-year yield {float(dgs10):.2f}%")
    if dgs2 is not None:
        rate_bits.append(f"2-year yield {float(dgs2):.2f}%")
    if spread is not None:
        rate_bits.append(f"2s10s spread {float(spread):+.2f}")
    if ten_chg is not None:
        try:
            tc = float(ten_chg)
            if tc >= 20:
                rate_bits.append("long-term rates are rising")
            elif tc <= -20:
                rate_bits.append("long-term rates are falling")
            else:
                rate_bits.append("long-term rates are broadly steady")
        except (TypeError, ValueError):
            pass

    if rate_bits:
        rates_text = "Rates backdrop: " + ", ".join(rate_bits) + "."
    else:
        rates_text = "Rates backdrop: unavailable in this snapshot."

    vix_text = ""
    if vix is not None:
        try:
            vix_text = f" VIX is {float(vix):.1f}."
        except (TypeError, ValueError):
            vix_text = ""

    return f"{rates_text} Broader regime is {regime_label}.{vix_text} This is the slower-moving context for multi-month positioning."


def build_priority_brief(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Build the priority/timeframe brief from a snapshot or layer stack."""
    first = args[0] if args else None
    snapshot = _as_snapshot(first, **kwargs) if first is not None else _as_snapshot(None, **kwargs)

    focus = _focus_rows(snapshot)
    short_term = _short_term(snapshot)
    medium_term = _medium_term(snapshot)
    long_term = _long_term(snapshot)

    brief = {
        "focus_priority": focus,
        "short_term": short_term,
        "medium_term": medium_term,
        "long_term": long_term,
        "horizons": {
            "short_term": short_term,
            "medium_term": medium_term,
            "long_term": long_term,
        },
        "session_label": snapshot.get("session_label"),
        "regime": _regime(snapshot).get("label"),
    }

    # Common aliases used by callers/tests.
    brief["focus"] = focus
    brief["priorities"] = focus
    brief["top_instruments"] = focus
    brief["short_term_summary"] = short_term
    brief["medium_term_summary"] = medium_term
    brief["long_term_summary"] = long_term
    brief["short"] = short_term
    brief["medium"] = medium_term
    brief["long"] = long_term

    return brief


# Aliases for callers/tests that use a different name.
build_priority_summary = build_priority_brief
build_horizon_summary = build_priority_brief
build_priority_and_timeframe_brief = build_priority_brief
build_brief = build_priority_brief
generate_priority_brief = build_priority_brief
priority_brief = build_priority_brief
