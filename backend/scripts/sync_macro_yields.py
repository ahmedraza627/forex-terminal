"""Layer 1 - Macro / rate differential sync.

Pulls free daily yield proxies (FRED CSV primary, Yahoo Finance fallback) and
derives the USD rate tailwind label consumed by the confluence engine.

FRED is fetched one series at a time with a plain client User-Agent: FRED's edge
rejects browser User-Agents, so this is deliberate, not an oversight.

Usage:
    python backend/scripts/sync_macro_yields.py [--offline]
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from datetime import date, datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402
import fx_http  # noqa: E402
from fx_math import safe_float, trend_label  # noqa: E402

SOURCE = "macro_yields"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
FRED_UA = "fx-terminal/1.0"
YAHOO_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?range=2y&interval=1d"
FRED_SERIES = {"DGS10": "dgs10", "DGS2": "dgs2", "FEDFUNDS": "fedfunds"}
MAX_ROWS = 500


def parse_fred_series(text: str) -> dict[str, float | None]:
    """Parse a single-series FRED CSV into {date: value}."""
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    out: dict[str, float | None] = {}
    header_seen = False
    for row in reader:
        if not row or len(row) < 2:
            continue
        if not header_seen:
            header_seen = True
            if not row[0].strip()[:4].isdigit():
                continue  # header row
        obs = row[0].strip()
        if not obs or not obs[:4].isdigit():
            continue
        out[obs] = safe_float(row[1])
    return out


def fetch_fred(session=None) -> tuple[list[dict], str]:
    merged: dict[str, dict] = {}
    missing: list[str] = []
    for series, key in FRED_SERIES.items():
        text = fx_http.get_text(
            FRED_URL.format(series=series),
            session,
            timeout=45,
            headers={"User-Agent": FRED_UA},
        )
        values = parse_fred_series(text)
        if not values:
            missing.append(series)
            continue
        for obs, value in values.items():
            merged.setdefault(obs, {"date": obs})[key] = value

    if not merged or not any(row.get("dgs10") is not None for row in merged.values()):
        raise fx_http.FetchError(f"FRED returned no usable data (missing: {missing})")

    rows = [
        merged[obs]
        for obs in sorted(merged)
        if merged[obs].get("dgs10") is not None
    ]
    if len(rows) < cfg.MACRO_LOOKBACK_ROWS:
        raise fx_http.FetchError("FRED history too short")
    return rows[-MAX_ROWS:], "FRED"


def _yahoo_chart(symbol: str, session=None) -> dict[str, float]:
    payload = fx_http.get_json(
        YAHOO_URL.format(symbol=symbol),
        session,
        headers={"Accept": "application/json"},
    )
    try:
        result = payload["chart"]["result"][0]
        stamps = result["timestamp"]
        closes = result["indicators"]["quote"][0]["close"]
    except (KeyError, IndexError, TypeError) as exc:
        raise fx_http.FetchError(f"unexpected Yahoo payload for {symbol}") from exc

    out: dict[str, float] = {}
    for stamp, close in zip(stamps, closes):
        value = safe_float(close)
        if value is None:
            continue
        # Yahoo daily bars are stamped at the session open in UTC.
        out[datetime.fromtimestamp(stamp, tz=timezone.utc).date().isoformat()] = value
    return out


def fetch_yahoo_fallback(session=None) -> tuple[list[dict], str]:
    """Proxy 10Y / 2Y / policy rate from ^TNX and ^IRX (both quoted in percent)."""
    tnx = _yahoo_chart("%5ETNX", session)
    irx = _yahoo_chart("%5EIRX", session)
    if not tnx:
        raise fx_http.FetchError("no Yahoo yield data")

    dates = sorted(set(tnx) & set(irx))[-MAX_ROWS:]
    if len(dates) < cfg.MACRO_LOOKBACK_ROWS:
        dates = sorted(set(tnx))[-MAX_ROWS:]
        irx = irx or {}

    rows = []
    for obs in dates:
        if obs not in tnx:
            continue
        rows.append(
            {
                "date": obs,
                "dgs10": round(tnx[obs], 3),
                "dgs2": round(irx[obs], 3) if obs in irx else None,
                "fedfunds": round(irx[obs], 3) if obs in irx else None,
            }
        )
    if not rows:
        raise fx_http.FetchError("no aligned Yahoo yield dates")
    return rows, "YAHOO_FALLBACK"


def merge_rows(conn, fetched: list[dict], source: str) -> int:
    existing = {row["obs_date"]: row for row in fx_db.fetch_macro_rows(conn, limit=600)}
    for row in fetched:
        obs = row["date"]
        base = existing.get(obs, {})
        merged = {
            "obs_date": obs,
            "dgs10": row.get("dgs10") if row.get("dgs10") is not None else base.get("dgs10"),
            "dgs2": row.get("dgs2") if row.get("dgs2") is not None else base.get("dgs2"),
            "fedfunds": row.get("fedfunds") if row.get("fedfunds") is not None else base.get("fedfunds"),
            "tnx": base.get("tnx"),
            "irx": base.get("irx"),
        }
        if merged["dgs10"] is not None and merged["dgs2"] is not None:
            merged["spread_10y2y"] = round(merged["dgs10"] - merged["dgs2"], 4)
        else:
            merged["spread_10y2y"] = base.get("spread_10y2y")
        existing[obs] = {**base, **merged, "source": source}

    payload = []
    for obs in sorted(existing)[-MAX_ROWS:]:
        row = existing[obs]
        payload.append(
            (
                obs,
                row.get("dgs10"),
                row.get("dgs2"),
                row.get("fedfunds"),
                row.get("tnx"),
                row.get("irx"),
                row.get("spread_10y2y"),
                row.get("source") or source,
                fx_db.utc_now_iso(),
            )
        )
    conn.executemany(
        """INSERT INTO macro_yields
           (obs_date, dgs10, dgs2, fedfunds, tnx, irx, spread_10y2y, source, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(obs_date) DO UPDATE SET
             dgs10=excluded.dgs10, dgs2=excluded.dgs2, fedfunds=excluded.fedfunds,
             spread_10y2y=excluded.spread_10y2y, source=excluded.source,
             updated_at=excluded.updated_at""",
        payload,
    )
    conn.commit()
    return len(payload)


def summarize(conn) -> dict:
    """Yield trend + USD rate tailwind from whatever is in SQLite."""
    rows = fx_db.fetch_macro_rows(conn)
    from institutional_fx_desk import compute_macro_layer

    layer = compute_macro_layer(rows)
    return {
        "rows": len(rows),
        "as_of": rows[-1]["obs_date"] if rows else None,
        "bias": layer["label"],
        "usd_bias": layer["usd_bias"],
        "detail": layer["detail"],
    }


def run(allow_network: bool = True, db_path: str | None = None) -> dict:
    conn = fx_db.init_db(db_path=db_path)
    status, message = "SKIPPED", "network disabled"
    if allow_network:
        session = fx_http.build_session()
        try:
            try:
                fetched, source = fetch_fred(session)
            except Exception as primary_error:  # noqa: BLE001 - fallback is expected
                fetched, source = fetch_yahoo_fallback(session)
                message = f"FRED failed ({primary_error}); used {source}"
            count = merge_rows(conn, fetched, source)
            status = "OK"
            message = f"saved {count} macro observations via {source}"
        except Exception as exc:  # noqa: BLE001 - degrade gracefully
            status = "ERROR"
            message = f"{type(exc).__name__}: {exc}"

    fx_db.log_sync(conn, SOURCE, status, message)
    summary = summarize(conn)
    summary["status"] = status
    summary["message"] = message
    conn.close()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync macro yields / rate proxies")
    parser.add_argument("--offline", action="store_true", help="skip network fetch")
    args = parser.parse_args()

    result = run(allow_network=not args.offline)
    detail = result["detail"]
    print(f"[macro] {result['status']} - {result['message']}")
    print(
        f"[macro] 10Y={detail.get('dgs10')} 2Y={detail.get('dgs2')} "
        f"spread={detail.get('spread_10y2y')} trend={detail.get('ten_year_trend')} "
        f"source={detail.get('source')}"
    )
    print(f"[macro] USD rate tailwind: {result['bias']} (bias {result['usd_bias']:+.2f})")
    return 0 if result["status"] in ("OK", "SKIPPED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
