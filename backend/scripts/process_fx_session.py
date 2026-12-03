"""Session orchestrator: build the 5-box snapshot and the audited archive.

Writes:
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

import five_box  # noqa: E402
import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402
import sync_cftc_cot  # noqa: E402
import sync_futures_flow  # noqa: E402
import sync_intermarket  # noqa: E402
import sync_macro_yields  # noqa: E402

PKT = ZoneInfo(cfg.TIMEZONE)
UTC = timezone.utc


# ---------------------------------------------------------------------------
# session helpers
# ---------------------------------------------------------------------------
def session_label(now_pkt: datetime) -> str:
    minutes = now_pkt.hour * 60 + now_pkt.minute
    for start, end, label in cfg.SESSION_WINDOWS:
        if start <= minutes < end:
            return label
    return "OFF-HOURS"


def pkt_stamp(moment: datetime) -> str:
    return moment.astimezone(PKT).strftime("%Y-%m-%d %H:%M:%S PKT")


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _age_days(value: str | None, today: date) -> int | None:
    parsed = _parse_date(value)
    if parsed is None:
        return None
    return (today - parsed).days


def _freshness(label: str, as_of: str | None, budget: int, today: date) -> dict:
    age = _age_days(as_of, today)
    if age is None:
        status = "MISSING"
    elif age > budget:
        status = "STALE"
    else:
        status = "OK"
    return {"name": label, "as_of": as_of, "status": status, "age_days": age, "budget_days": budget}


# ---------------------------------------------------------------------------
# market rows
# ---------------------------------------------------------------------------
def price_block(rows: list[dict], decimals: int) -> dict:
    if not rows:
        return {"price": None, "change_pct_1d": None, "change_pct_20d": None, "as_of": None}
    last = rows[-1]
    prior = rows[-2] if len(rows) > 1 else None
    change = None
    if prior and prior.get("close"):
        change = round((last["close"] - prior["close"]) / prior["close"] * 100.0, 2)

    closes = [row["close"] for row in rows if row.get("close") is not None]
    change_20d = None
    if len(closes) >= 21 and closes[-21]:
        change_20d = round((closes[-1] - closes[-21]) / closes[-21] * 100.0, 2)

    return {
        "price": round(last["close"], decimals) if last.get("close") is not None else None,
        "change_pct_1d": change,
        "change_pct_20d": change_20d,
        "as_of": last.get("obs_date"),
    }


def build_market_rows(prices: dict[str, list[dict]]) -> list[dict]:
    markets = []
    for pair in cfg.PAIRS:
        block = price_block(prices.get(pair["symbol"], []), pair["decimals"])
        markets.append(
            {
                "symbol": pair["symbol"],
                "name": pair["name"],
                "class": pair["class"],
                "price": block["price"],
                "change_pct_1d": block["change_pct_1d"],
                "change_pct_20d": block["change_pct_20d"],
                "price_as_of": block["as_of"],
            }
        )
    return markets


# ---------------------------------------------------------------------------
# snapshot assembly
# ---------------------------------------------------------------------------
def build_snapshot(conn, now_utc: datetime) -> dict:
    now_pkt = now_utc.astimezone(PKT)
    today = now_pkt.date()

    prices = {
        pair["symbol"]: fx_db.fetch_prices(conn, pair["symbol"], limit=40) for pair in cfg.PAIRS
    }
    markets = build_market_rows(prices)
    spots = {row["symbol"]: row["price"] for row in markets}

    macro_rows = fx_db.fetch_macro_rows(conn, limit=60)
    us_row = next(
        (row for row in reversed(macro_rows) if row.get("dgs2") is not None),
        {},
    )
    us_2y = us_row.get("dgs2")

    cot_by_market = fx_db.fetch_all_cot(conn)
    futures = fx_db.fetch_all_futures_flow(conn)
    manual = five_box.load_manual_inputs()

    report = five_box.build_report(
        us_2y=us_2y,
        manual=manual,
        spots=spots,
        cot_by_market=cot_by_market,
        futures=futures,
        price_history=prices,
        macro_rows=macro_rows,
        now=now_utc,
    )
    boxes = report["boxes"]

    cot_as_of = boxes["positioning"].get("as_of")
    price_as_of = next((row["price_as_of"] for row in markets if row["price_as_of"]), None)
    flow_as_of = boxes["money_flow"].get("as_of")
    sources = [
        _freshness("2Y yield", us_row.get("obs_date"), cfg.MACRO_STALE_DAYS, today),
        _freshness("COT", cot_as_of, cfg.COT_STALE_DAYS, today),
        _freshness("Spot", price_as_of, cfg.PRICE_STALE_DAYS, today),
        _freshness("Futures", flow_as_of, cfg.FUTURES_STALE_DAYS, today),
        _freshness("Manual", manual.get("as_of"), cfg.MANUAL_STALE_DAYS, today),
    ]
    worst = "OK"
    for source in sources:
        if source["status"] in ("MISSING", "STALE"):
            worst = "STALE"

    return {
        "schema_version": 3,
        "generated_at_utc": now_utc.replace(microsecond=0).isoformat(),
        "generated_at_pkt": pkt_stamp(now_utc),
        "session_date": today.isoformat(),
        "session_label": session_label(now_pkt),
        "server_clock_pkt": now_pkt.strftime("%H:%M:%S"),
        "freshness": {"status": worst, "as_of": now_pkt.isoformat(), "sources": sources},
        "pairs": [pair["symbol"] for pair in cfg.PAIRS],
        "markets": markets,
        "boxes": boxes,
        "verdicts": report["verdicts"],
        "mood": report["mood"],
        "option_cut": report["option_cut"],
        "data_status": {source["name"]: source["status"] for source in sources},
    }


def history_entry(snapshot: dict) -> dict:
    return {
        "session_date": snapshot["session_date"],
        "session_label": snapshot["session_label"],
        "generated_at_utc": snapshot["generated_at_utc"],
        "generated_at_pkt": snapshot["generated_at_pkt"],
        "freshness": snapshot["freshness"],
        "markets": snapshot["markets"],
        "boxes": snapshot["boxes"],
        "verdicts": snapshot.get("verdicts", []),
        "mood": snapshot.get("mood"),
    }


def annotate_history(history: list[dict]) -> list[dict]:
    """Add post-snapshot follow-through using the next recorded snapshot."""
    ordered = sorted(
        history,
        key=lambda item: (item.get("session_date", ""), item.get("generated_at_utc", "")),
    )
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
        ("spot", sync_intermarket),
        ("futures", sync_futures_flow),
    ):
        try:
            reports[name] = module.run(allow_network=allow_network)
        except Exception as exc:  # noqa: BLE001 - never let one feed kill the session
            reports[name] = {"status": "ERROR", "message": f"{type(exc).__name__}: {exc}"}
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Process the 5-box FX session")
    parser.add_argument("--offline", action="store_true", help="use SQLite data only")
    parser.add_argument("--no-sync", action="store_true", help="skip sync layers, still rebuild")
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

    print(
        f"[session] {snapshot['session_date']} {snapshot['session_label']} "
        f"({snapshot['generated_at_pkt']})"
    )
    for name, report in reports.items():
        print(f"[session] {name:<8} {report.get('status')}: {str(report.get('message', ''))[:120]}")
    for key, box in snapshot["boxes"].items():
        print(f"[session] {box['title']:<24} {len(box['rows'])} rows | {box['subtitle']}")
    print(f"[session] mood {snapshot['mood']['label']} (USD {snapshot['mood']['usd_score']:+.2f})")
    for item in snapshot["verdicts"]:
        print(f"[session] {item['pair']:<8} {item['score']:>+3} | {item['verdict']:<15} | {item['reason'][:90]}")
    print(f"[session] option cut {snapshot['option_cut']['status']} at {snapshot['option_cut']['at_utc']}")
    print(f"[session] freshness {snapshot['freshness']['status']} · {snapshot['data_status']}")
    print(f"[session] wrote {cfg.LATEST_JSON} and {cfg.HISTORY_JSON} ({persisted['count']} sessions)")

    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
