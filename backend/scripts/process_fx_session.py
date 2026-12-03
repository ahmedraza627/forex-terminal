"""Session orchestrator: institutional data snapshot -> static JSON.

Runs the sync layers (unless --offline), assembles the macro yield, CFTC COT
and intermarket/futures reference data and writes:

    frontend/public/data/latest.json
    frontend/public/data/history.json

Usage:
    python backend/scripts/process_fx_session.py [--offline] [--no-sync]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402
import sync_cftc_cot  # noqa: E402
import sync_intermarket  # noqa: E402
import sync_macro_yields  # noqa: E402
import sync_news_calendar  # noqa: E402
import priority_brief  # noqa: E402
from institutional_fx_desk import (  # noqa: E402
    compute_cot_layer,
    compute_intermarket_layer,
    compute_macro_layer,
)

PKT = ZoneInfo(cfg.TIMEZONE)
UTC = timezone.utc

# Re-export priority brief helpers under the names callers/tests may use.
build_priority_brief = priority_brief.build_priority_brief
build_priority_summary = priority_brief.build_priority_summary
build_horizon_summary = priority_brief.build_horizon_summary
build_priority_and_timeframe_brief = priority_brief.build_priority_and_timeframe_brief
build_brief = priority_brief.build_brief
generate_priority_brief = priority_brief.generate_priority_brief
priority_brief_fn = priority_brief.priority_brief


# ---------------------------------------------------------------------------
# session helpers
# ---------------------------------------------------------------------------
def session_label(now_pkt: datetime) -> str:
    minutes = now_pkt.hour * 60 + now_pkt.minute
    for start, end, label in cfg.SESSION_WINDOWS:
        if start <= minutes < end:
            return label
    return "OFF-HOURS"


def layer_status(layer: dict) -> str:
    if not layer.get("available"):
        return "MISSING"
    if layer.get("stale"):
        return "STALE"
    return "OK"


def pkt_stamp(moment: datetime) -> str:
    return moment.astimezone(PKT).strftime("%Y-%m-%d %H:%M:%S PKT")


# ---------------------------------------------------------------------------
# data assembly
# ---------------------------------------------------------------------------
def price_block(conn, symbol: str) -> dict:
    """Latest mark plus 1-day and 20-day percentage moves for a market."""
    rows = fx_db.fetch_prices(conn, symbol, limit=30)
    if not rows:
        return {"price": None, "change_pct_1d": None, "change_pct_20d": None, "as_of": None}
    last = rows[-1]
    prior = rows[-2] if len(rows) > 1 else None
    change = None
    if prior and prior.get("close"):
        change = round((last["close"] - prior["close"]) / prior["close"] * 100.0, 3)

    closes = [row["close"] for row in rows if row.get("close") is not None]
    change_20d = None
    if len(closes) >= 21 and closes[-21]:
        change_20d = round((closes[-1] - closes[-21]) / closes[-21] * 100.0, 3)

    return {
        "price": round(last["close"], 4) if last.get("close") is not None else None,
        "change_pct_1d": change,
        "change_pct_20d": change_20d,
        "as_of": last.get("obs_date"),
    }


def build_snapshot(conn, now_utc: datetime) -> dict:
    now_pkt = now_utc.astimezone(PKT)
    session_date = now_pkt.date().isoformat()

    macro_layer = compute_macro_layer(fx_db.fetch_macro_rows(conn), as_of=now_pkt.date())
    cot_layer = compute_cot_layer(fx_db.fetch_all_cot(conn), as_of=now_pkt.date())
    intermarket_layer = compute_intermarket_layer(fx_db.fetch_all_prices(conn), as_of=now_pkt.date())

    layers = {1: macro_layer, 2: cot_layer, 3: intermarket_layer}
    regime = intermarket_layer["detail"].get("regime")
    atr_state = intermarket_layer["detail"].get("atr_state")

    market_symbols = [spec["symbol"] for spec in cfg.INSTRUMENTS] + [
        symbol for symbol in cfg.INTERMARKET_SYMBOLS if symbol not in cfg.INSTRUMENT_MAP
    ]
    prices = {symbol: price_block(conn, symbol) for symbol in market_symbols}

    markets = []
    for symbol in market_symbols:
        spec = cfg.INSTRUMENT_MAP.get(symbol)
        if spec:
            name = spec["name"]
            asset_class = spec["class"]
        else:
            name, asset_class = cfg.MARKET_METADATA.get(symbol, (symbol, "CROSS-ASSET"))
        px = prices[symbol]
        markets.append(
            {
                "symbol": symbol,
                "name": name,
                "class": asset_class,
                "price": px["price"],
                "change_pct_1d": px["change_pct_1d"],
                "change_pct_20d": px["change_pct_20d"],
                "price_as_of": px["as_of"],
            }
        )

    data_status = {
        "macro": layer_status(macro_layer),
        "cot": layer_status(cot_layer),
        "intermarket": layer_status(intermarket_layer),
    }

    snapshot = {
        "schema_version": 1,
        "generated_at_utc": now_utc.replace(microsecond=0).isoformat(),
        "generated_at_pkt": pkt_stamp(now_utc),
        "session_date": session_date,
        "session_label": session_label(now_pkt),
        "server_clock_pkt": now_pkt.strftime("%H:%M:%S"),
        "data_status": data_status,
        "regime": {
            "label": regime,
            "dxy_alignment": intermarket_layer["detail"].get("dxy_alignment"),
            "atr_state": atr_state,
            "atr14": intermarket_layer["detail"].get("atr14"),
            "vix": intermarket_layer["detail"].get("vix"),
            "dxy_close": intermarket_layer["detail"].get("dxy_close"),
            "dxy_change_1d_pct": intermarket_layer["detail"].get("dxy_change_1d_pct"),
            "dxy_change_20d_pct": intermarket_layer["detail"].get("dxy_change_20d_pct"),
            "spx_change_20d_pct": intermarket_layer["detail"].get("spx_change_20d_pct"),
            "gold_change_20d_pct": intermarket_layer["detail"].get("gold_change_20d_pct"),
            "vix_change_1d_pct": intermarket_layer["detail"].get("vix_change_1d_pct"),
            "vix_change_20d_pct": intermarket_layer["detail"].get("vix_change_20d_pct"),
        },
        "macro": {
            "label": macro_layer["label"],
            "usd_bias": macro_layer["usd_bias"],
            **macro_layer["detail"],
        },
        "cot": {
            "label": cot_layer["label"],
            "usd_bias": cot_layer["usd_bias"],
            "as_of": cot_layer["detail"].get("as_of"),
            "markets": cot_layer["detail"].get("markets", {}),
        },
        "intermarket": {
            "regime": regime,
            "dxy_close": intermarket_layer["detail"].get("dxy_close"),
            "dxy_change_1d_pct": intermarket_layer["detail"].get("dxy_change_1d_pct"),
            "dxy_change_20d_pct": intermarket_layer["detail"].get("dxy_change_20d_pct"),
            "vix": intermarket_layer["detail"].get("vix"),
            "vix_change_1d_pct": intermarket_layer["detail"].get("vix_change_1d_pct"),
            "vix_change_20d_pct": intermarket_layer["detail"].get("vix_change_20d_pct"),
            "atr_state": atr_state,
            "atr14": intermarket_layer["detail"].get("atr14"),
            "spx_change_20d_pct": intermarket_layer["detail"].get("spx_change_20d_pct"),
            "gold_change_20d_pct": intermarket_layer["detail"].get("gold_change_20d_pct"),
        },
        "markets": markets,
        "layers": {
            str(n): {
                "title": layer["title"],
                "label": layer["label"],
                "usd_bias": layer["usd_bias"],
                "weight": layer["weight"],
                "status": layer_status(layer),
                "summary": layer["summary"],
            }
            for n, layer in layers.items()
        },
    }
    _brief = priority_brief.build_priority_brief(snapshot)
    snapshot["priority_brief"] = _brief
    for _alias in (
        "priority_summary",
        "brief",
        "horizon_brief",
        "priority_and_timeframe_brief",
        "summary",
    ):
        snapshot[_alias] = _brief
    return snapshot


def history_entry(snapshot: dict) -> dict:
    return {
        "session_date": snapshot["session_date"],
        "session_label": snapshot["session_label"],
        "generated_at_utc": snapshot["generated_at_utc"],
        "generated_at_pkt": snapshot["generated_at_pkt"],
        "regime": snapshot["regime"]["label"],
        "macro_bias": snapshot["macro"]["label"],
        "cot_bias": snapshot["cot"]["label"],
        "data_status": snapshot["data_status"],
        "macro": {
            "dgs10": snapshot["macro"].get("dgs10"),
            "dgs2": snapshot["macro"].get("dgs2"),
            "spread_10y2y": snapshot["macro"].get("spread_10y2y"),
            "ten_year_chg_bp": snapshot["macro"].get("ten_year_chg_bp"),
            "spread_chg_bp": snapshot["macro"].get("spread_chg_bp"),
            "fed_chg_bp": snapshot["macro"].get("fed_chg_bp"),
            "usd_bias": snapshot["macro"].get("usd_bias"),
        },
        "cot": {
            "usd_bias": snapshot["cot"].get("usd_bias"),
            "as_of": snapshot["cot"].get("as_of"),
            "markets": snapshot["cot"].get("markets", {}),
        },
        "intermarket": snapshot["intermarket"],
        "markets": snapshot["markets"],
        "priority_brief": snapshot.get("priority_brief"),
    }


def annotate_history(history: list[dict]) -> list[dict]:
    """Add post-snapshot follow-through using the next recorded snapshot."""
    ordered = sorted(history, key=lambda item: (item.get("session_date", ""), item.get("generated_at_utc", "")))
    for index, entry in enumerate(ordered):
        nxt = ordered[index + 1] if index + 1 < len(ordered) else None
        if not nxt:
            entry["follow_through"] = None
            continue
        snap_by_symbol = {row["symbol"]: row for row in entry.get("markets", [])}
        next_by_symbol = {row["symbol"]: row for row in nxt.get("markets", [])}
        rows = []
        for symbol, snap in snap_by_symbol.items():
            later = next_by_symbol.get(symbol)
            if not later:
                continue
            snap_price = snap.get("price")
            later_price = later.get("price")
            change = None
            if snap_price and later_price:
                change = round((later_price - snap_price) / snap_price * 100.0, 3)
            rows.append(
                {
                    "symbol": symbol,
                    "snapshot_price": snap_price,
                    "later_price": later_price,
                    "change_pct": change,
                    "later_session_date": nxt.get("session_date"),
                }
            )
        entry["follow_through"] = {
            "next_session_date": nxt.get("session_date"),
            "next_generated_at_pkt": nxt.get("generated_at_pkt"),
            "markets": rows,
        }
    return history


def persist(conn, snapshot: dict) -> dict:
    session_date = snapshot["session_date"]
    conn.execute(
        """INSERT INTO session_snapshots (session_date, payload_json, created_at)
           VALUES (?, ?, ?)
           ON CONFLICT(session_date) DO UPDATE SET
             payload_json=excluded.payload_json, created_at=excluded.created_at""",
        (session_date, json.dumps(history_entry(snapshot)), fx_db.utc_now_iso()),
    )
    conn.commit()

    rows = conn.execute(
        "SELECT payload_json FROM session_snapshots ORDER BY session_date DESC LIMIT 120"
    ).fetchall()
    history = [json.loads(row["payload_json"]) for row in rows]
    history = annotate_history(history)
    return {"count": len(history), "history": history}


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def run_syncs(allow_network: bool) -> dict:
    reports = {}
    for name, module in (
        ("macro", sync_macro_yields),
        ("cot", sync_cftc_cot),
        ("intermarket", sync_intermarket),
        ("news", sync_news_calendar),
    ):
        try:
            reports[name] = module.run(allow_network=allow_network)
        except Exception as exc:  # noqa: BLE001 - never let one layer kill the session
            reports[name] = {"status": "ERROR", "message": f"{type(exc).__name__}: {exc}"}
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Process the FX macro session")
    parser.add_argument("--offline", action="store_true", help="use SQLite data only")
    parser.add_argument("--no-sync", action="store_true", help="skip sync layers, still re-score")
    parser.add_argument("--now", default=None, help="ISO datetime override (testing)")
    args = parser.parse_args(argv)

    conn = fx_db.init_db()

    reports = {}
    if not args.offline and not args.no_sync:
        reports = run_syncs(allow_network=True)

    if args.now:
        now_utc = datetime.fromisoformat(args.now)
        if now_utc.tzinfo is None:
            now_utc = now_utc.replace(tzinfo=UTC)
        now_utc = now_utc.astimezone(UTC)
    else:
        now_utc = datetime.now(UTC)

    snapshot = build_snapshot(conn, now_utc)
    persisted = persist(conn, snapshot)

    write_json(cfg.LATEST_JSON, snapshot)
    write_json(cfg.HISTORY_JSON, persisted["history"])

    print(f"[session] {snapshot['session_date']} {snapshot['session_label']} ({snapshot['generated_at_pkt']})")
    for name, report in reports.items():
        print(f"[session] {name:<11} {report.get('status')}: {report.get('message', '')[:120]}")
    print(
        f"[session] data: {snapshot['data_status']} | regime {snapshot['regime']['label']} "
        f"| ATR {snapshot['regime']['atr_state']} | VIX {snapshot['regime']['vix']}"
    )
    for item in snapshot["markets"]:
        print(
            f"[session] {item['symbol']:<7} price {item['price']}  "
            f"1d {item['change_pct_1d']}%  20d {item['change_pct_20d']}%"
        )
    print(f"[session] wrote {cfg.LATEST_JSON} and {cfg.HISTORY_JSON} ({persisted['count']} sessions)")

    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
