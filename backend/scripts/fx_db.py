"""SQLite access layer for the FX history database."""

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

CREATE TABLE IF NOT EXISTS regime_snapshots (
    obs_date        TEXT PRIMARY KEY,
    regime          TEXT,
    dxy_alignment   TEXT,
    atr_state       TEXT,
    vix             REAL,
    atr14           REAL,
    details_json    TEXT,
    updated_at      TEXT
);

CREATE TABLE IF NOT EXISTS news_events (
    event_id       TEXT PRIMARY KEY,
    event_time_utc TEXT,
    event_time_pkt TEXT,
    currency       TEXT,
    impact         TEXT,
    title          TEXT,
    forecast       TEXT,
    previous       TEXT,
    updated_at     TEXT
);

CREATE TABLE IF NOT EXISTS bias_calls (
    session_date TEXT NOT NULL,
    symbol       TEXT NOT NULL,
    score        REAL,
    posture      TEXT,
    net_bias     REAL,
    news_lock    INTEGER DEFAULT 0,
    layers_json  TEXT,
    created_at   TEXT,
    PRIMARY KEY (session_date, symbol)
);

CREATE TABLE IF NOT EXISTS session_snapshots (
    session_date TEXT PRIMARY KEY,
    payload_json TEXT,
    created_at   TEXT
);

CREATE TABLE IF NOT EXISTS prop_config (
    id                       INTEGER PRIMARY KEY CHECK (id = 1),
    account_size             REAL,
    max_daily_loss_pct       REAL,
    max_overall_dd_pct       REAL,
    risk_per_trade_pct       REAL,
    max_trades_per_session   INTEGER,
    max_consecutive_losses   INTEGER,
    current_equity           REAL,
    peak_equity              REAL,
    start_of_day_balance     REAL,
    firm_name                TEXT,
    phase                    TEXT,
    updated_at               TEXT
);

CREATE TABLE IF NOT EXISTS prop_trades (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_date TEXT NOT NULL,
    symbol       TEXT NOT NULL,
    direction    TEXT,
    lots         REAL,
    entry        REAL,
    stop         REAL,
    risk_amount  REAL,
    pnl          REAL DEFAULT 0,
    result       TEXT DEFAULT 'OPEN',
    notes        TEXT,
    created_at   TEXT
);

CREATE TABLE IF NOT EXISTS prop_compliance (
    session_date     TEXT PRIMARY KEY,
    status           TEXT,
    daily_loss       REAL,
    daily_buffer     REAL,
    overall_dd       REAL,
    overall_buffer   REAL,
    trades_taken     INTEGER,
    consecutive_loss REAL,
    payload_json     TEXT,
    updated_at       TEXT
);

CREATE TABLE IF NOT EXISTS sync_runs (
    source     TEXT,
    run_at     TEXT,
    status     TEXT,
    message    TEXT
);

CREATE INDEX IF NOT EXISTS idx_cot_market_date ON cot_reports (market, report_date);
CREATE INDEX IF NOT EXISTS idx_prices_symbol_date ON market_prices (symbol, obs_date);
CREATE INDEX IF NOT EXISTS idx_news_time ON news_events (event_time_utc);
CREATE INDEX IF NOT EXISTS idx_trades_session ON prop_trades (session_date);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else cfg.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection | None = None, db_path: str | Path | None = None) -> sqlite3.Connection:
    own = conn is None
    conn = conn or connect(db_path)
    conn.executescript(SCHEMA)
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
    symbols = list(cfg.INTERMARKET_SYMBOLS) + [
        item["symbol"] for item in cfg.INSTRUMENTS if item["symbol"] not in cfg.INTERMARKET_SYMBOLS
    ]
    return {symbol: fetch_prices(conn, symbol, limit) for symbol in symbols}


def fetch_news_events(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM news_events ORDER BY event_time_utc ASC"
    ).fetchall()
    return serialize_rows(rows)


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
