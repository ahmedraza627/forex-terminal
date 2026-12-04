"""Layer 1 - Macro / rate sync.

Pulls the FRED series used by the terminal:

    DGS2      US 2Y nominal yield (Box 1 USD leg)
    DFII10    US 10Y real yield (gold / silver driver)
    DCOILWTICO / CBBTCUSD / CBETHUSD   secondary asset reference
    RRPONTSYD / WALCL                  Fed liquidity backdrop

FRED is fetched one series at a time with a plain client User-Agent: FRED's edge
rejects browser User-Agents, so this is deliberate.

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
from fx_math import safe_float  # noqa: E402

SOURCE = "macro_yields"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
FRED_UA = "fx-terminal/1.0"
YAHOO_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?range=2y&interval=1d"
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
    for series, key in cfg.FRED_SERIES.items():
        try:
            text = fx_http.get_text(
                FRED_URL.format(series=series),
                session,
                timeout=45,
                headers={"User-Agent": FRED_UA},
            )
        except Exception as exc:  # noqa: BLE001 - optional series may not exist
            missing.append(f"{series} ({type(exc).__name__})")
            continue
        values = parse_fred_series(text)
        if not values:
            missing.append(series)
            continue
        for obs, value in values.items():
            merged.setdefault(obs, {"date": obs})[key] = value

    usable = [
        merged[obs]
        for obs in sorted(merged)
        if (
            merged[obs].get("dgs2") is not None
            or merged[obs].get("dgs10") is not None
            or merged[obs].get("vixcls") is not None
            or merged[obs].get("walcl") is not None
        )
    ]
    if len(usable) < cfg.MACRO_LOOKBACK_ROWS:
        raise fx_http.FetchError(f"FRED returned too little data (missing: {missing})")
    return usable[-MAX_ROWS:], "FRED"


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

    rows = []
    for obs in dates:
        if obs not in tnx:
            continue
        rows.append(
            {
                "date": obs,
                "dgs10": round(tnx[obs], 3),
                "dgs2": round(irx[obs], 3) if obs in irx else None,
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
        merged = {"obs_date": obs}
        for column in cfg.FRED_COLUMNS + ("fedfunds",):
            value = row.get(column)
            merged[column] = value if value is not None else base.get(column)
        merged["tnx"] = base.get("tnx")
        merged["irx"] = base.get("irx")
        if merged.get("dgs10") is not None and merged.get("dgs2") is not None:
            merged["spread_10y2y"] = round(merged["dgs10"] - merged["dgs2"], 4)
        else:
            merged["spread_10y2y"] = base.get("spread_10y2y")
        existing[obs] = {**base, **merged, "source": source}

    columns = (
        "obs_date, dgs2, fedfunds, tnx, irx, spread_10y2y, "
        + ", ".join(cfg.FRED_COLUMNS)
        + ", source, updated_at"
    )
    placeholders = ", ".join("?" for _ in range(8 + len(cfg.FRED_COLUMNS)))
    updates = ", ".join(
        [f"{column}=excluded.{column}" for column in ("dgs2", "fedfunds", "tnx", "irx", "spread_10y2y")]
        + [f"{column}=excluded.{column}" for column in cfg.FRED_COLUMNS]
        + ["source=excluded.source", "updated_at=excluded.updated_at"]
    )

    payload = []
    for obs in sorted(existing)[-MAX_ROWS:]:
        row = existing[obs]
        values = [
            obs,
            row.get("dgs2"),
            row.get("fedfunds"),
            row.get("tnx"),
            row.get("irx"),
            row.get("spread_10y2y"),
        ]
        values.extend(row.get(column) for column in cfg.FRED_COLUMNS)
        values.extend([row.get("source") or source, fx_db.utc_now_iso()])
        payload.append(tuple(values))

    conn.executemany(
        f"""INSERT INTO macro_yields ({columns})
            VALUES ({placeholders})
            ON CONFLICT(obs_date) DO UPDATE SET {updates}""",
        payload,
    )
    conn.commit()
    return len(payload)


def summarize(conn) -> dict:
    """Latest US 2Y / 10Y / real yield levels from whatever is in SQLite."""
    rows = fx_db.fetch_macro_rows(conn)
    latest = next((row for row in reversed(rows) if row.get("dgs2") is not None), {})
    return {
        "rows": len(rows),
        "as_of": latest.get("obs_date"),
        "detail": {
            "dgs2": latest.get("dgs2"),
            "dgs10": latest.get("dgs10"),
            "dfii10": latest.get("dfii10"),
            "dcoilwtico": latest.get("dcoilwtico"),
            "spread_10y2y": latest.get("spread_10y2y"),
            "source": latest.get("source"),
        },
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
    parser = argparse.ArgumentParser(description="Sync FRED macro series")
    parser.add_argument("--offline", action="store_true", help="skip network fetch")
    args = parser.parse_args()

    result = run(allow_network=not args.offline)
    detail = result["detail"]
    print(f"[macro] {result['status']} - {result['message']}")
    print(
        f"[macro] US 2Y={detail.get('dgs2')} 10Y={detail.get('dgs10')} "
        f"real10={detail.get('dfii10')} 2s10s={detail.get('spread_10y2y')} "
        f"source={detail.get('source')}"
    )
    return 0 if result["status"] in ("OK", "SKIPPED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
