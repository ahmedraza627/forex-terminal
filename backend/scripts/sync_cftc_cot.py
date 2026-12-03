"""Layer 2 - CFTC Commitments of Traders sync (Legacy futures report).

Downloads the current-year Legacy futures zip from cftc.gov, extracts the
EUR / GBP / GOLD / USD Index contracts and stores Commercial + Non-Commercial
net positioning with week-over-week deltas.

Usage:
    python backend/scripts/sync_cftc_cot.py [--offline] [--year 2026]
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402
import fx_http  # noqa: E402
from fx_math import cot_flag, cot_index, safe_float  # noqa: E402

SOURCE = "cftc_cot"
ZIP_URL = "https://www.cftc.gov/files/dea/history/deacot{year}.zip"

# Canonical contract names first, then conservative prefixes. Cross-rates
# (EURO FX/JPY XRATE), micro contracts and Coinbase gold must never match.
EXACT_CONTRACTS = {
    "EURO FX - CHICAGO MERCANTILE EXCHANGE": "EUR",
    "BRITISH POUND - CHICAGO MERCANTILE EXCHANGE": "GBP",
    "JAPANESE YEN - CHICAGO MERCANTILE EXCHANGE": "JPY",
    "AUSTRALIAN DOLLAR - CHICAGO MERCANTILE EXCHANGE": "AUD",
    "CANADIAN DOLLAR - CHICAGO MERCANTILE EXCHANGE": "CAD",
    "SWISS FRANC - CHICAGO MERCANTILE EXCHANGE": "CHF",
    "NEW ZEALAND DOLLAR - CHICAGO MERCANTILE EXCHANGE": "NZD",
    "GOLD - COMMODITY EXCHANGE INC.": "GOLD",
    "U.S. DOLLAR INDEX - ICE FUTURES U.S.": "DXY",
}

PREFIX_MATCHERS = [
    ("EUR", ("EURO FX - CHICAGO",)),
    ("GBP", ("BRITISH POUND - CHICAGO", "BRITISH POUND STERLING")),
    ("JPY", ("JAPANESE YEN - CHICAGO",)),
    ("AUD", ("AUSTRALIAN DOLLAR - CHICAGO",)),
    ("CAD", ("CANADIAN DOLLAR - CHICAGO",)),
    ("CHF", ("SWISS FRANC - CHICAGO",)),
    ("NZD", ("NEW ZEALAND DOLLAR - CHICAGO",)),
    ("GOLD", ("GOLD - COMMODITY EXCHANGE",)),
    ("DXY", ("U.S. DOLLAR INDEX - ICE", "U.S. DOLLAR INDEX - ")),
]

EXCLUDED_FRAGMENTS = ("XRATE", "MICRO", "COINBASE", "TROY OUNCE", "E-MINI")

NUMERIC_COLUMNS = (
    "Open Interest (All)",
    "Noncommercial Positions-Long (All)",
    "Noncommercial Positions-Short (All)",
    "Commercial Positions-Long (All)",
    "Commercial Positions-Short (All)",
)


def match_market(contract_name: str) -> str | None:
    name = " ".join((contract_name or "").split()).upper()
    if not name:
        return None
    exact = EXACT_CONTRACTS.get(name)
    if exact:
        return exact
    if any(fragment in name for fragment in EXCLUDED_FRAGMENTS):
        return None
    for market, prefixes in PREFIX_MATCHERS:
        for prefix in prefixes:
            if name.startswith(prefix.upper()):
                return market
    return None


def parse_legacy_text(text: str) -> list[dict]:
    """Parse a Legacy COT text/CSV payload into normalised weekly rows."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if not reader.fieldnames:
        return []
    fieldnames = [(name or "").strip() for name in reader.fieldnames]
    reader.fieldnames = fieldnames

    rows: dict[tuple[str, str], dict] = {}
    for raw in reader:
        name = (raw.get("Market and Exchange Names") or "").strip()
        market = match_market(name)
        if not market:
            continue
        report_date = (raw.get("As of Date in Form YYYY-MM-DD") or "").strip()
        if not report_date:
            continue

        values = {col: safe_float(raw.get(col)) for col in NUMERIC_COLUMNS}
        noncomm_long = values["Noncommercial Positions-Long (All)"] or 0.0
        noncomm_short = values["Noncommercial Positions-Short (All)"] or 0.0
        comm_long = values["Commercial Positions-Long (All)"] or 0.0
        comm_short = values["Commercial Positions-Short (All)"] or 0.0

        rows[(report_date, market)] = {
            "report_date": report_date,
            "market": market,
            "contract_name": name,
            "commercial_long": comm_long,
            "commercial_short": comm_short,
            "commercial_net": round(comm_long - comm_short, 2),
            "noncomm_long": noncomm_long,
            "noncomm_short": noncomm_short,
            "noncomm_net": round(noncomm_long - noncomm_short, 2),
            "open_interest": values["Open Interest (All)"] or 0.0,
            "source": SOURCE,
        }

    return [rows[key] for key in sorted(rows)]


def parse_legacy_zip(data: bytes) -> list[dict]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [m for m in archive.namelist() if m.lower().endswith((".txt", ".csv"))]
        if not members:
            raise ValueError("COT archive contained no text/csv member")
        text = archive.read(members[0]).decode("utf-8", errors="replace")
    return parse_legacy_text(text)


def fetch_year(year: int, session=None) -> list[dict]:
    data = fx_http.get_bytes(ZIP_URL.format(year=year), session, timeout=120)
    return parse_legacy_zip(data)


def enrich(rows: list[dict]) -> list[dict]:
    """Attach week-over-week change and the 52-week COT index per market."""
    by_market: dict[str, list[dict]] = {}
    for row in rows:
        by_market.setdefault(row["market"], []).append(row)

    enriched: list[dict] = []
    for market_rows in by_market.values():
        market_rows.sort(key=lambda r: r["report_date"])
        history = [r["noncomm_net"] for r in market_rows]
        prev_net = None
        for position, raw_row in enumerate(market_rows):
            row = dict(raw_row)
            # COT index for this week uses only the trailing observations.
            index = cot_index(history[: position + 1], row["noncomm_net"])
            row["net_change_wow"] = (
                round(row["noncomm_net"] - prev_net, 2) if prev_net is not None else 0.0
            )
            row["cot_index"] = index
            row["extreme"] = cot_flag(index, row["noncomm_net"])
            prev_net = row["noncomm_net"]
            enriched.append(row)
    enriched.sort(key=lambda r: (r["report_date"], r["market"]))
    return enriched


def store(conn, rows: list[dict]) -> int:
    if not rows:
        return 0
    payload = [
        (
            row["report_date"],
            row["market"],
            row["contract_name"],
            row["commercial_long"],
            row["commercial_short"],
            row["commercial_net"],
            row["noncomm_long"],
            row["noncomm_short"],
            row["noncomm_net"],
            row["open_interest"],
            row["source"],
            fx_db.utc_now_iso(),
        )
        for row in rows
    ]
    conn.executemany(
        """INSERT INTO cot_reports
           (report_date, market, contract_name, commercial_long, commercial_short,
            commercial_net, noncomm_long, noncomm_short, noncomm_net, open_interest,
            source, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(report_date, market) DO UPDATE SET
             contract_name=excluded.contract_name,
             commercial_long=excluded.commercial_long,
             commercial_short=excluded.commercial_short,
             commercial_net=excluded.commercial_net,
             noncomm_long=excluded.noncomm_long,
             noncomm_short=excluded.noncomm_short,
             noncomm_net=excluded.noncomm_net,
             open_interest=excluded.open_interest,
             updated_at=excluded.updated_at""",
        payload,
    )
    conn.commit()
    return len(payload)


def summarize(conn) -> dict:
    cot_by_market = fx_db.fetch_all_cot(conn)
    markets: dict[str, dict] = {}
    latest_report = None
    for market, rows in cot_by_market.items():
        usable = [row for row in rows if row.get("noncomm_net") is not None]
        if not usable:
            continue
        last = usable[-1]
        longs = last.get("noncomm_long") or 0.0
        shorts = last.get("noncomm_short") or 0.0
        total = longs + shorts
        markets[market] = {
            "report_date": last.get("report_date"),
            "noncomm_net": last.get("noncomm_net"),
            "net_change_wow": last.get("net_change_wow"),
            "cot_index": last.get("cot_index"),
            "extreme": last.get("extreme"),
            "long_pct": round(longs / total * 100.0, 1) if total else None,
        }
        if last.get("report_date") and (
            latest_report is None or last["report_date"] > latest_report
        ):
            latest_report = last["report_date"]
    return {"latest_report": latest_report, "markets": markets}


def run(allow_network: bool = True, db_path: str | None = None, year: int | None = None) -> dict:
    conn = fx_db.init_db(db_path=db_path)
    status, message = "SKIPPED", "network disabled"
    if allow_network:
        session = fx_http.build_session()
        year = year or __import__("datetime").date.today().year
        rows: dict[tuple[str, str], dict] = {}
        errors: list[str] = []
        loaded_years: list[int] = []
        # Current + previous year so the 52-week COT index always has a full window.
        for candidate in (year, year - 1):
            try:
                fetched = fetch_year(candidate, session)
                if fetched:
                    loaded_years.append(candidate)
                    for row in fetched:
                        rows[(row["report_date"], row["market"])] = row
            except Exception as exc:  # noqa: BLE001 - one year failing is tolerable
                errors.append(f"{candidate}: {type(exc).__name__}: {exc}")

        if rows:
            enriched = enrich(list(rows.values()))
            count = store(conn, enriched)
            status = "OK"
            message = f"saved {count} legacy COT rows from {sorted(loaded_years)}"
        else:
            status = "ERROR"
            message = "; ".join(errors) or "no COT rows parsed"

    fx_db.log_sync(conn, SOURCE, status, message)
    summary = summarize(conn)
    summary["status"] = status
    summary["message"] = message
    conn.close()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync CFTC Commitments of Traders")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--year", type=int, default=None)
    args = parser.parse_args()

    result = run(allow_network=not args.offline, year=args.year)
    print(f"[cot] {result['status']} - {result['message']}")
    for market, row in sorted(result.get("markets", {}).items()):
        print(
            f"[cot] {market:<5} net={row['noncomm_net']:>10,.0f} "
            f"wow={row['net_change_wow']:>+9,.0f} index={row['cot_index']:>5.1f}% "
            f"({row['extreme']})"
        )
    return 0 if result["status"] in ("OK", "SKIPPED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
