"""Layer 3 - Intermarket / volatility regime sync (Yahoo Finance daily OHLCV).

Stores DXY, XAUUSD, VIX, S&P 500, EURUSD and GBPUSD daily bars, then derives
the regime classification and 14-day ATR volatility state.

Usage:
    python backend/scripts/sync_intermarket.py [--offline]
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402
import fx_http  # noqa: E402
from fx_math import safe_float  # noqa: E402

SOURCE = "intermarket"
CHART_URL = (
    "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?range=2y&interval=1d&includePrePost=false"
)
FALLBACK_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?range=2y&interval=1d&includePrePost=false"
)


def parse_chart(payload: dict) -> list[dict]:
    """Convert a Yahoo chart payload into date-sorted OHLCV bars."""
    try:
        result = payload["chart"]["result"][0]
        timestamps = result.get("timestamp") or []
        quote = result["indicators"]["quote"][0]
        offset = int(result.get("meta", {}).get("gmtoffset") or 0)
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError(f"unexpected Yahoo chart payload: {exc}") from exc

    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    bars: list[dict] = []
    for i, stamp in enumerate(timestamps):
        close = safe_float(closes[i]) if i < len(closes) else None
        if close is None:
            continue
        day = datetime.fromtimestamp(stamp + offset, tz=timezone.utc).date().isoformat()
        bars.append(
            {
                "date": day,
                "open": safe_float(opens[i]) if i < len(opens) else None,
                "high": safe_float(highs[i]) if i < len(highs) else None,
                "low": safe_float(lows[i]) if i < len(lows) else None,
                "close": close,
                "volume": safe_float(volumes[i]) if i < len(volumes) else None,
            }
        )
    bars.sort(key=lambda bar: bar["date"])
    return bars


def fetch_symbol(symbol: str, session=None) -> list[dict]:
    encoded = symbol.replace("^", "%5E").replace("=", "%3D").replace("&", "%26")
    try:
        payload = fx_http.get_json(CHART_URL.format(symbol=encoded), session)
    except fx_http.FetchError:
        payload = fx_http.get_json(FALLBACK_URL.format(symbol=encoded), session)
    return parse_chart(payload)


def run(allow_network: bool = True, db_path: str | None = None) -> dict:
    conn = fx_db.init_db(db_path=db_path)
    status, message = "SKIPPED", "network disabled"
    failures: list[str] = []

    if allow_network:
        session = fx_http.build_session()
        for key, ticker in cfg.INTERMARKET_SYMBOLS.items():
            try:
                bars = fetch_symbol(ticker, session)
                count = fx_db.upsert_prices(conn, key, bars)
                if count == 0:
                    failures.append(f"{key}: empty series")
            except Exception as exc:  # noqa: BLE001 - one symbol must not kill the run
                failures.append(f"{key}: {type(exc).__name__}: {exc}")
        status = "OK" if not failures else ("PARTIAL" if len(failures) < len(cfg.INTERMARKET_SYMBOLS) else "ERROR")
        message = "all symbols synced" if not failures else "; ".join(failures)[:1500]

    fx_db.log_sync(conn, SOURCE, status, message)
    summary = summarize(conn)
    summary["status"] = status
    summary["message"] = message
    conn.close()
    return summary


def summarize(conn) -> dict:
    from institutional_fx_desk import compute_intermarket_layer

    prices = fx_db.fetch_all_prices(conn)
    layer = compute_intermarket_layer(prices)
    return {
        "regime": layer["detail"].get("regime"),
        "dxy_alignment": layer["detail"].get("dxy_alignment"),
        "atr_state": layer["detail"].get("atr_state"),
        "vix": layer["detail"].get("vix"),
        "atr14": layer["detail"].get("atr14"),
        "usd_bias": layer["usd_bias"],
        "label": layer["label"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync intermarket cross-asset data")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()

    result = run(allow_network=not args.offline)
    print(f"[intermarket] {result['status']} - {result['message']}")
    print(
        f"[intermarket] regime={result['regime']} dxy={result['dxy_alignment']} "
        f"vix={result['vix']} atr14={result['atr14']} atr_state={result['atr_state']}"
    )
    print(f"[intermarket] USD bias {result['usd_bias']:+.2f} ({result['label']})")
    return 0 if result["status"] in ("OK", "PARTIAL", "SKIPPED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
