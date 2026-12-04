"""SQLite access layer for the terminal's reference data."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

import fx_config as cfg

SCHEMA = """
CREATE TABLE IF NOT EXISTS macro_yields (
    obs_date       TEXT PRIMARY KEY,
    dgs10          REAL,
    dgs2           REAL,
    fedfunds       REAL,
    tnx            REAL,
    irx            REAL,
    spread_10y2y   REAL,
    dfii10         REAL,
    dcoilwtico     REAL,
    cbbtcusd       REAL,
    cbethusd       REAL,
    rrpontsyd      REAL,
    walcl          REAL,
    wtregen        REAL,
    vixcls         REAL,
    source         TEXT,
    updated_at     TEXT
);

CREATE TABLE IF NOT EXISTS cot_reports (
    report_date       TEXT NOT NULL,
    market            TEXT NOT NULL,
    contract_name     TEXT,
    commercial_long   REAL,
    commercial_short  REAL,
    commercial_net    REAL,
    noncomm_long      REAL,
    noncomm_short     REAL,
    noncomm_net       REAL,
    open_interest     REAL,
    source            TEXT,
    updated_at        TEXT,
    PRIMARY KEY (report_date, market)
);

CREATE TABLE IF NOT EXISTS market_prices (
    obs_date  TEXT NOT NULL,
    symbol    TEXT NOT NULL,
    open      REAL,
    high      REAL,
    low       REAL,
    close     REAL,
    volume    REAL,
    PRIMARY KEY (obs_date, symbol)
);

CREATE TABLE IF NOT EXISTS futures_flow (
    obs_date      TEXT NOT NULL,
    symbol        TEXT NOT NULL,
    price         REAL,
    prev_close    REAL,
    price_chg_pct REAL,
    volume        REAL,
    open_interest REAL,
    source        TEXT,
    updated_at    TEXT,
    PRIMARY KEY (obs_date, symbol)
);

CREATE TABLE IF NOT EXISTS session_snapshots (
    session_date TEXT PRIMARY KEY,
    payload_json TEXT,
    created_at   TEXT
);

CREATE TABLE IF NOT EXISTS sync_runs (
    source     TEXT,
    run_at     TEXT,
    status     TEXT,
    message    TEXT
);

CREATE INDEX IF NOT EXISTS idx_cot_market_date ON cot_reports (market, report_date);
CREATE INDEX IF NOT EXISTS idx_prices_symbol_date ON market_prices (symbol, obs_date);
CREATE INDEX IF NOT EXISTS idx_flow_symbol_date ON futures_flow (symbol, obs_date);
"""

# Columns added after the first schema version. init_db() applies them with
# ALTER TABLE so existing databases keep their history.
MIGRATION_COLUMNS = {
    "macro_yields": {
        "dfii10": "REAL",
        "dcoilwtico": "REAL",
        "cbbtcusd": "REAL",
        "cbethusd": "REAL",
        "rrpontsyd": "REAL",
        "walcl": "REAL",
        "wtregen": "REAL",
        "vixcls": "REAL",
    },
    "cot_reports": {
        "report_type": "TEXT",
        "lev_long": "REAL",
        "lev_short": "REAL",
        "lev_net": "REAL",
        "am_long": "REAL",
        "am_short": "REAL",
        "am_net": "REAL",
        "mm_long": "REAL",
        "mm_short": "REAL",
        "mm_net": "REAL",
        "group_long": "REAL",
        "group_short": "REAL",
        "group_net": "REAL",
    },
    "futures_flow": {
        "deferred_oi": "REAL",
    },
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else cfg.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def _apply_migrations(conn: sqlite3.Connection) -> None:
    for table, columns in MIGRATION_COLUMNS.items():
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, ddl in columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
    conn.commit()


def init_db(conn: sqlite3.Connection | None = None, db_path: str | Path | None = None) -> sqlite3.Connection:
    own = conn is None
    conn = conn or connect(db_path)
    conn.executescript(SCHEMA)
    _apply_migrations(conn)
    if own:
        conn.commit()
    return conn


def serialize_rows(rows: Iterable[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def log_sync(conn: sqlite3.Connection, source: str, status: str, message: str = "") -> None:
    conn.execute(
        "INSERT INTO sync_runs (source, run_at, status, message) VALUES (?, ?, ?, ?)",
        (source, utc_now_iso(), status, message[:2000]),
    )
    conn.commit()


def fetch_macro_rows(conn: sqlite3.Connection, limit: int = 400) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM macro_yields ORDER BY obs_date DESC LIMIT ?", (limit,)
    ).fetchall()
    return list(reversed(serialize_rows(rows)))


def fetch_cot_rows(conn: sqlite3.Connection, market: str, limit: int = 120) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM cot_reports WHERE market = ? ORDER BY report_date DESC LIMIT ?",
        (market, limit),
    ).fetchall()
    return list(reversed(serialize_rows(rows)))


def fetch_all_cot(conn: sqlite3.Connection, limit: int = 120) -> dict[str, list[dict[str, Any]]]:
    return {market: fetch_cot_rows(conn, market, limit) for market in cfg.COT_MARKETS}


def fetch_prices(conn: sqlite3.Connection, symbol: str, limit: int = 400) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM market_prices WHERE symbol = ? ORDER BY obs_date DESC LIMIT ?",
        (symbol, limit),
    ).fetchall()
    return list(reversed(serialize_rows(rows)))


def fetch_all_prices(conn: sqlite3.Connection, limit: int = 400) -> dict[str, list[dict[str, Any]]]:
    return {
        symbol: fetch_prices(conn, symbol, limit) for symbol in cfg.INTERMARKET_SYMBOLS
    }


def fetch_futures_flow(conn: sqlite3.Connection, symbol: str, limit: int = 60) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM futures_flow WHERE symbol = ? ORDER BY obs_date DESC LIMIT ?",
        (symbol, limit),
    ).fetchall()
    return list(reversed(serialize_rows(rows)))


def fetch_all_futures_flow(conn: sqlite3.Connection, limit: int = 60) -> dict[str, list[dict[str, Any]]]:
    return {
        symbol: fetch_futures_flow(conn, symbol, limit) for symbol in cfg.FUTURES_SYMBOLS
    }


def upsert_prices(conn: sqlite3.Connection, symbol: str, bars: Sequence[dict[str, Any]]) -> int:
    payload = [
        (
            bar["date"],
            symbol,
            bar.get("open"),
            bar.get("high"),
            bar.get("low"),
            bar.get("close"),
            bar.get("volume"),
        )
        for bar in bars
        if bar.get("close") is not None
    ]
    conn.executemany(
        """INSERT INTO market_prices (obs_date, symbol, open, high, low, close, volume)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(obs_date, symbol) DO UPDATE SET
             open=excluded.open, high=excluded.high, low=excluded.low,
             close=excluded.close, volume=excluded.volume""",
        payload,
    )
    conn.commit()
    return len(payload)


def upsert_futures_flow(conn: sqlite3.Connection, rows: Sequence[dict[str, Any]]) -> int:
    payload = [
        (
            row["obs_date"],
            row["symbol"],
            row.get("price"),
            row.get("prev_close"),
            row.get("price_chg_pct"),
            row.get("volume"),
            row.get("open_interest"),
            row.get("deferred_oi"),
            row.get("source", "YAHOO"),
            utc_now_iso(),
        )
        for row in rows
    ]
    conn.executemany(
        """INSERT INTO futures_flow
           (obs_date, symbol, price, prev_close, price_chg_pct, volume,
            open_interest, deferred_oi, source, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(obs_date, symbol) DO UPDATE SET
             price=excluded.price, prev_close=excluded.prev_close,
             price_chg_pct=excluded.price_chg_pct, volume=excluded.volume,
             open_interest=excluded.open_interest,
             deferred_oi=COALESCE(excluded.deferred_oi, futures_flow.deferred_oi),
             source=excluded.source, updated_at=excluded.updated_at""",
        payload,
    )
    conn.commit()
    return len(payload)


COT_UPSERT_COLUMNS = (
    "report_type",
    "lev_long",
    "lev_short",
    "lev_net",
    "am_long",
    "am_short",
    "am_net",
    "mm_long",
    "mm_short",
    "mm_net",
    "group_long",
    "group_short",
    "group_net",
)


def upsert_cot_rows(conn: sqlite3.Connection, rows: Sequence[dict[str, Any]]) -> int:
    """Upsert COT rows, keeping legacy / TFF / disaggregated data side by side."""
    if not rows:
        return 0
    payload = []
    for row in rows:
        values = [
            row["report_date"],
            row["market"],
            row.get("contract_name"),
            row.get("commercial_long"),
            row.get("commercial_short"),
            row.get("commercial_net"),
            row.get("noncomm_long"),
            row.get("noncomm_short"),
            row.get("noncomm_net"),
            row.get("open_interest"),
            row.get("source", "CFTC"),
            utc_now_iso(),
        ]
        values.extend(row.get(column) for column in COT_UPSERT_COLUMNS)
        payload.append(tuple(values))

    columns = (
        "report_date, market, contract_name, commercial_long, commercial_short, "
        "commercial_net, noncomm_long, noncomm_short, noncomm_net, open_interest, "
        "source, updated_at, " + ", ".join(COT_UPSERT_COLUMNS)
    )
    placeholders = ", ".join("?" for _ in range(12 + len(COT_UPSERT_COLUMNS)))
    updates = ",\n             ".join(
        [
            "contract_name=COALESCE(excluded.contract_name, cot_reports.contract_name)",
            "commercial_long=COALESCE(excluded.commercial_long, cot_reports.commercial_long)",
            "commercial_short=COALESCE(excluded.commercial_short, cot_reports.commercial_short)",
            "commercial_net=COALESCE(excluded.commercial_net, cot_reports.commercial_net)",
            "noncomm_long=COALESCE(excluded.noncomm_long, cot_reports.noncomm_long)",
            "noncomm_short=COALESCE(excluded.noncomm_short, cot_reports.noncomm_short)",
            "noncomm_net=COALESCE(excluded.noncomm_net, cot_reports.noncomm_net)",
            "open_interest=COALESCE(excluded.open_interest, cot_reports.open_interest)",
            "report_type=COALESCE(excluded.report_type, cot_reports.report_type)",
        ]
        + [
            f"{column}=COALESCE(excluded.{column}, cot_reports.{column})"
            for column in COT_UPSERT_COLUMNS
            if column != "report_type"
        ]
    )
    conn.executemany(
        f"""INSERT INTO cot_reports ({columns})
            VALUES ({placeholders})
            ON CONFLICT(report_date, market) DO UPDATE SET
             {updates}""",
        payload,
    )
    conn.commit()
    return len(payload)
