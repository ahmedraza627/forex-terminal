"""Box 3 data source - daily futures price, volume and open interest.

Yahoo's quote endpoint exposes `openInterest` and `regularMarketVolume` for the
front currency futures contract, which the chart endpoint does not. The crumb
handshake below is the standard cookie/crumb flow Yahoo requires.

Usage:
    python backend/scripts/sync_futures_flow.py [--offline]
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402
import fx_http  # noqa: E402
from fx_math import safe_float  # noqa: E402

SOURCE = "futures_flow"
CRUMB_URL = "https://query1.finance.yahoo.com/v1/test/getcrumb"
QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote?symbols={symbols}&crumb={crumb}"


def _crumb(session) -> str:
    # A cookie from the finance host is required before the crumb is issued.
    try:
        session.get("https://fc.yahoo.com", timeout=cfg.HTTP_TIMEOUT)
    except Exception:  # noqa: BLE001 - the cookie jar may still be usable
        pass
    response = fx_http.get(CRUMB_URL, session, timeout=cfg.HTTP_TIMEOUT)
    crumb = response.text.strip()
    if not crumb:
        raise fx_http.FetchError("Yahoo returned an empty crumb")
    return crumb


def parse_quotes(payload: dict, obs_date: str) -> list[dict]:
    """Map a Yahoo quote response onto the pair symbols we track."""
    by_ticker = {ticker: symbol for symbol, ticker in cfg.FUTURES_SYMBOLS.items()}
    results = (payload.get("quoteResponse") or {}).get("result") or []
    rows: list[dict] = []
    for item in results:
        ticker = item.get("symbol")
        symbol = by_ticker.get(ticker)
        if not symbol:
            continue
        price = safe_float(item.get("regularMarketPrice"))
        previous = safe_float(item.get("regularMarketPreviousClose"))
        change_pct = None
        if price is not None and previous:
            change_pct = round((price - previous) / previous * 100.0, 4)
        rows.append(
            {
                "obs_date": obs_date,
                "symbol": symbol,
                "price": price,
                "prev_close": previous,
                "price_chg_pct": change_pct,
                "volume": safe_float(item.get("regularMarketVolume")),
                "open_interest": safe_float(item.get("openInterest")),
                "source": "YAHOO",
            }
        )
    rows.sort(key=lambda row: row["symbol"])
    return rows


def fetch_rows(session, obs_date: str) -> list[dict]:
    crumb = _crumb(session)
    tickers = ",".join(quote(ticker, safe="") for ticker in cfg.FUTURES_SYMBOLS.values())
    payload = fx_http.get_json(
        QUOTE_URL.format(symbols=tickers, crumb=quote(crumb, safe="")), session
    )
    rows = parse_quotes(payload, obs_date)
    if not rows:
        raise fx_http.FetchError("Yahoo quote payload contained no tracked futures")
    return rows


def summarize(conn) -> dict:
    flow = fx_db.fetch_all_futures_flow(conn)
    latest = {}
    for symbol, rows in flow.items():
        if rows:
            row = rows[-1]
            latest[symbol] = {
                "as_of": row.get("obs_date"),
                "price": row.get("price"),
                "open_interest": row.get("open_interest"),
                "volume": row.get("volume"),
            }
    return {"symbols": latest, "count": sum(len(rows) for rows in flow.values())}


def run(
    allow_network: bool = True,
    db_path: str | None = None,
    obs_date: str | None = None,
) -> dict:
    conn = fx_db.init_db(db_path=db_path)
    status, message = "SKIPPED", "network disabled"

    if allow_network:
        session = fx_http.build_session()
        obs_date = obs_date or datetime.now(timezone.utc).date().isoformat()
        try:
            rows = fetch_rows(session, obs_date)
            count = fx_db.upsert_futures_flow(conn, rows)
            status = "OK"
            message = f"saved {count} futures quotes for {obs_date}"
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
    parser = argparse.ArgumentParser(description="Sync futures price / volume / open interest")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--date", default=None, help="observation date override (YYYY-MM-DD)")
    args = parser.parse_args()

    result = run(allow_network=not args.offline, obs_date=args.date)
    print(f"[flow] {result['status']} - {result['message']}")
    for symbol, row in sorted(result["symbols"].items()):
        print(
            f"[flow] {symbol:<7} {row['as_of']} price={row['price']} "
            f"vol={row['volume']} oi={row['open_interest']}"
        )
    return 0 if result["status"] in ("OK", "SKIPPED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
