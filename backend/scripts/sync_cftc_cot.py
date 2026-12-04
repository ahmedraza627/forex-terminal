"""Layer 2 - CFTC Commitments of Traders sync.

Downloads three free CFTC history archives per year:

    deacot{year}.zip        Legacy futures (non-commercial, 52-week history)
    fut_fin_txt_{year}.zip  Traders in Financial Futures (leveraged funds +
                            asset managers) for FX, DXY, BTC and ETH
    fut_disagg_txt_{year}.zip  Disaggregated (managed money) for gold, silver, oil

Rows are matched on the official CFTC contract market code from
``fx_config.COT_CODES`` first and contract name second, then stored side by
side so the box engine can prefer group positioning and fall back to legacy.

Usage:
    python backend/scripts/sync_cftc_cot.py [--offline] [--year 2026]
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import zipfile
from datetime import date
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402
import fx_http  # noqa: E402
from fx_math import cot_flag, cot_index, safe_float  # noqa: E402

SOURCE = "cftc_cot"
REPORT_URLS = {
    "LEGACY": "https://www.cftc.gov/files/dea/history/deacot{year}.zip",
    "TFF": "https://www.cftc.gov/files/dea/history/fut_fin_txt_{year}.zip",
    "DISAGG": "https://www.cftc.gov/files/dea/history/fut_disagg_txt_{year}.zip",
}
REPORT_ORDER = ("LEGACY", "TFF", "DISAGG")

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
    "SILVER - COMMODITY EXCHANGE INC.": "SILVER",
    "WTI-PHYSICAL - NEW YORK MERCANTILE EXCHANGE": "OIL",
    "NATURAL GAS - NEW YORK MERCANTILE EXCHANGE": "NG",
    "COPPER - COMMODITY EXCHANGE INC.": "HG",
    "U.S. DOLLAR INDEX - ICE FUTURES U.S.": "DXY",
    "BITCOIN - CHICAGO MERCANTILE EXCHANGE": "BTC",
    "ETHER - CHICAGO MERCANTILE EXCHANGE": "ETH",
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
    ("SILVER", ("SILVER - COMMODITY EXCHANGE",)),
    ("OIL", ("WTI-PHYSICAL - NEW YORK", "WTI FINANCIAL - NEW YORK")),
    ("NG", ("NATURAL GAS - NEW YORK",)),
    ("HG", ("COPPER - COMMODITY EXCHANGE", "COPPER - COMEX")),
    ("DXY", ("U.S. DOLLAR INDEX - ICE", "U.S. DOLLAR INDEX - ")),
    ("BTC", ("BITCOIN - CHICAGO",)),
    ("ETH", ("ETHER - CHICAGO",)),
]

EXCLUDED_FRAGMENTS = ("XRATE", "MICRO", "COINBASE", "TROY OUNCE", "E-MINI")


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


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


def _pick_column(columns: dict[str, str], *needles: str, exclude: tuple[str, ...] = ()) -> str | None:
    for norm, actual in columns.items():
        if all(needle in norm for needle in needles) and not any(bad in norm for bad in exclude):
            return actual
    return None


def _column_map(fieldnames: list[str]) -> dict[str, str]:
    return {_norm(name): name for name in fieldnames if name}


def _parse_date(value: str) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    if re.fullmatch(r"\d{8}", text):
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    if re.fullmatch(r"\d{6}", text):
        return f"20{text[:2]}-{text[2:4]}-{text[4:]}"
    match = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", text)
    if match:
        return f"{match.group(3)}-{match.group(1)}-{match.group(2)}"
    return None


def _row_date(raw: dict, date_column: str | None) -> str | None:
    if date_column:
        parsed = _parse_date(raw.get(date_column, ""))
        if parsed:
            return parsed
    for key, value in raw.items():
        if "date" in _norm(key) or "asof" in _norm(key):
            parsed = _parse_date(value)
            if parsed:
                return parsed
    return None


def _num(raw: dict, column: str | None) -> float | None:
    return safe_float(raw.get(column)) if column else None


def _market_for(raw: dict, columns: dict[str, str], code_column: str | None) -> str | None:
    code = (raw.get(code_column) or "").strip() if code_column else ""
    if code:
        try:
            normalized = str(int(float(code))).zfill(6)
        except ValueError:
            normalized = code.zfill(6)
        market = cfg.CODE_TO_MARKET.get(normalized)
        if market:
            return market
    name_column = _pick_column(columns, "marketandexchangenames") or _pick_column(
        columns, "marketandexchange"
    )
    return match_market(raw.get(name_column, "") if name_column else "")


def parse_report_text(text: str, report_type: str) -> list[dict]:
    """Parse a CFTC history CSV for one report type into normalised rows."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if not reader.fieldnames:
        return []
    fieldnames = [(name or "").strip() for name in reader.fieldnames]
    reader.fieldnames = fieldnames
    columns = _column_map(fieldnames)

    code_column = _pick_column(columns, "contractmarketcode")
    name_column = _pick_column(columns, "marketandexchangenames") or _pick_column(
        columns, "marketandexchange"
    )
    date_column = (
        _pick_column(columns, "reportdate", "yyyymmdd")
        or _pick_column(columns, "asofdate", "yyyymmdd")
        or _pick_column(columns, "reportdate")
    )
    oi_column = _pick_column(columns, "openinterest", "all") or _pick_column(columns, "openinterestall")

    lev_long = _pick_column(columns, "levmoney", "long", exclude=("spread",))
    lev_short = _pick_column(columns, "levmoney", "short", exclude=("spread",))
    am_long = _pick_column(columns, "assetmgr", "long", exclude=("spread",))
    am_short = _pick_column(columns, "assetmgr", "short", exclude=("spread",))
    mm_long = _pick_column(columns, "mmoney", "long", exclude=("spread",))
    mm_short = _pick_column(columns, "mmoney", "short", exclude=("spread",))
    noncomm_long = _pick_column(columns, "noncommercialpositions", "long")
    noncomm_short = _pick_column(columns, "noncommercialpositions", "short")
    comm_long = _pick_column(columns, "commercialpositions", "long", exclude=("noncommercial",))
    comm_short = _pick_column(columns, "commercialpositions", "short", exclude=("noncommercial",))

    rows: dict[tuple[str, str], dict] = {}
    for raw in reader:
        market = _market_for(raw, columns, code_column)
        if not market:
            continue
        report_date = _row_date(raw, date_column)
        if not report_date:
            continue

        lev_l, lev_s = _num(raw, lev_long), _num(raw, lev_short)
        am_l, am_s = _num(raw, am_long), _num(raw, am_short)
        mm_l, mm_s = _num(raw, mm_long), _num(raw, mm_short)
        nc_l, nc_s = _num(raw, noncomm_long), _num(raw, noncomm_short)

        lev_net = round(lev_l - lev_s, 2) if lev_l is not None and lev_s is not None else None
        am_net = round(am_l - am_s, 2) if am_l is not None and am_s is not None else None
        mm_net = round(mm_l - mm_s, 2) if mm_l is not None and mm_s is not None else None
        nc_net = round(nc_l - nc_s, 2) if nc_l is not None and nc_s is not None else None

        if report_type == "TFF" and (lev_net is not None or am_net is not None):
            group_long = (lev_l or 0.0) + (am_l or 0.0)
            group_short = (lev_s or 0.0) + (am_s or 0.0)
            group_net = (lev_net or 0.0) + (am_net or 0.0)
        elif report_type == "DISAGG" and mm_net is not None:
            group_long, group_short, group_net = mm_l, mm_s, mm_net
        elif nc_net is not None:
            group_long, group_short, group_net = nc_l, nc_s, nc_net
        else:
            group_long = group_short = group_net = None

        rows[(report_date, market)] = {
            "report_date": report_date,
            "market": market,
            "contract_name": (raw.get(name_column) or "").strip() if name_column else None,
            "report_type": report_type,
            "commercial_long": _num(raw, comm_long),
            "commercial_short": _num(raw, comm_short),
            "commercial_net": (
                round((_num(raw, comm_long) or 0.0) - (_num(raw, comm_short) or 0.0), 2)
                if comm_long and comm_short
                else None
            ),
            "noncomm_long": nc_l,
            "noncomm_short": nc_s,
            "noncomm_net": nc_net,
            "lev_long": lev_l,
            "lev_short": lev_s,
            "lev_net": lev_net,
            "am_long": am_l,
            "am_short": am_s,
            "am_net": am_net,
            "mm_long": mm_l,
            "mm_short": mm_s,
            "mm_net": mm_net,
            "group_long": group_long,
            "group_short": group_short,
            "group_net": group_net,
            "open_interest": _num(raw, oi_column),
            "source": SOURCE,
        }

    return [rows[key] for key in sorted(rows)]


def parse_legacy_text(text: str) -> list[dict]:
    """Legacy-report parser kept as the public compatibility entry point."""
    return parse_report_text(text, "LEGACY")


def parse_legacy_zip(data: bytes) -> list[dict]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [m for m in archive.namelist() if m.lower().endswith((".txt", ".csv"))]
        if not members:
            raise ValueError("COT archive contained no text/csv member")
        text = archive.read(members[0]).decode("utf-8", errors="replace")
    return parse_legacy_text(text)


def parse_zip(data: bytes, report_type: str) -> list[dict]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [m for m in archive.namelist() if m.lower().endswith((".txt", ".csv"))]
        if not members:
            raise ValueError("COT archive contained no text/csv member")
        text = archive.read(members[0]).decode("utf-8", errors="replace")
    return parse_report_text(text, report_type)


def fetch_year(year: int, session=None, report_type: str = "LEGACY") -> list[dict]:
    url = REPORT_URLS[report_type].format(year=year)
    data = fx_http.get_bytes(url, session, timeout=120)
    return parse_zip(data, report_type)


def _group_net(row: dict) -> float | None:
    for key in ("group_net", "noncomm_net"):
        value = row.get(key)
        if value is not None:
            return value
    return None


def enrich(rows: list[dict]) -> list[dict]:
    """Attach week-over-week change and the 52-week COT index per market."""
    by_market: dict[str, list[dict]] = {}
    for row in rows:
        by_market.setdefault(row["market"], []).append(row)

    enriched: list[dict] = []
    for market_rows in by_market.values():
        market_rows.sort(key=lambda r: r["report_date"])
        history = [_group_net(r) for r in market_rows]
        prev_net = None
        for position, raw_row in enumerate(market_rows):
            row = dict(raw_row)
            current = _group_net(row)
            index = cot_index([v for v in history[: position + 1] if v is not None], current)
            row["net_change_wow"] = (
                round(current - prev_net, 2) if current is not None and prev_net is not None else 0.0
            )
            row["cot_index"] = index
            row["extreme"] = cot_flag(index, current)
            prev_net = current
            enriched.append(row)
    enriched.sort(key=lambda r: (r["report_date"], r["market"]))
    return enriched


def store(conn, rows: list[dict]) -> int:
    return fx_db.upsert_cot_rows(conn, rows)


def summarize(conn) -> dict:
    cot_by_market = fx_db.fetch_all_cot(conn)
    markets: dict[str, dict] = {}
    latest_report = None
    for market, rows in cot_by_market.items():
        usable = [row for row in rows if _group_net(row) is not None]
        if not usable:
            continue
        last = usable[-1]
        series = [net for net in (_group_net(row) for row in usable[-cfg.COT_INDEX_WINDOW:]) if net is not None]
        index = cot_index(series, _group_net(last))
        longs = last.get("group_long")
        shorts = last.get("group_short")
        if longs is None and shorts is None:
            longs, shorts = last.get("noncomm_long"), last.get("noncomm_short")
        total = (longs or 0.0) + (shorts or 0.0)
        markets[market] = {
            "report_date": last.get("report_date"),
            "report_type": last.get("report_type"),
            "net": _group_net(last),
            "cot_index": index,
            "extreme": cot_flag(index, _group_net(last)),
            "long_pct": round((longs or 0.0) / total * 100.0, 1) if total else None,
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
        year = year or date.today().year
        stored = 0
        errors: list[str] = []
        loaded: list[str] = []

        for report_type in REPORT_ORDER:
            report_rows: dict[tuple[str, str], dict] = {}
            for candidate in (year, year - 1):
                try:
                    fetched = fetch_year(candidate, session, report_type)
                    if fetched:
                        loaded.append(f"{report_type}:{candidate}")
                        for row in fetched:
                            report_rows[(row["report_date"], row["market"])] = row
                except Exception as exc:  # noqa: BLE001 - one archive failing is tolerable
                    errors.append(f"{report_type} {candidate}: {type(exc).__name__}: {exc}")
            if report_rows:
                stored += store(conn, list(report_rows.values()))

        if stored:
            status = "OK"
            message = f"saved {stored} COT rows from {len(loaded)} archives"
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
        net = row["net"] if row["net"] is not None else 0
        print(
            f"[cot] {market:<6} {row['report_type'] or 'LEGACY':<6} "
            f"net={net:>11,.0f} index={row['cot_index']:>5.1f}% ({row['extreme']})"
        )
    return 0 if result["status"] in ("OK", "SKIPPED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
