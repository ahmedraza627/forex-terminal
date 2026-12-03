"""Single source of truth for the 5-Box Pure Forex Institutional Terminal.

The terminal is intentionally narrow: six FX majors plus gold as a
cross-reference. Everything tunable (universe mapping, display metadata,
staleness budgets, thresholds) lives here so the sync scripts and the box
engine cannot drift apart.
"""

from __future__ import annotations

from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent

DB_PATH = BACKEND_DIR / "fx_history.db"
MANUAL_INPUTS = BACKEND_DIR / "data" / "manual_daily_inputs.json"
FRONTEND_DATA_DIR = PROJECT_ROOT / "frontend" / "public" / "data"
LATEST_JSON = FRONTEND_DATA_DIR / "latest.json"
HISTORY_JSON = FRONTEND_DATA_DIR / "history.json"

TIMEZONE = "Asia/Karachi"
TIMEZONE_LABEL = "PKT"

# ---------------------------------------------------------------------------
# Universe: the only tradeable expressions the terminal tracks
# ---------------------------------------------------------------------------
# bond_currency is the foreign leg of the 2Y government yield spread. Gold has
# no foreign leg, so it appears in positioning / flow / range but not in the
# rate-gap box.
PAIRS = [
    {
        "symbol": "EURUSD",
        "name": "Euro / US Dollar",
        "base": "EUR",
        "quote": "USD",
        "class": "FX MAJOR",
        "cot": "EUR",
        "futures": "6E=F",
        "bond_currency": "EUR",
        "pip_size": 0.0001,
        "decimals": 4,
    },
    {
        "symbol": "GBPUSD",
        "name": "British Pound / US Dollar",
        "base": "GBP",
        "quote": "USD",
        "class": "FX MAJOR",
        "cot": "GBP",
        "futures": "6B=F",
        "bond_currency": "GBP",
        "pip_size": 0.0001,
        "decimals": 4,
    },
    {
        "symbol": "USDJPY",
        "name": "US Dollar / Japanese Yen",
        "base": "USD",
        "quote": "JPY",
        "class": "FX MAJOR",
        "cot": "JPY",
        "futures": "6J=F",
        "inverse_futures": True,
        "bond_currency": "JPY",
        "pip_size": 0.01,
        "decimals": 3,
    },
    {
        "symbol": "AUDUSD",
        "name": "Australian Dollar / US Dollar",
        "base": "AUD",
        "quote": "USD",
        "class": "FX MAJOR",
        "cot": "AUD",
        "futures": "6A=F",
        "bond_currency": "AUD",
        "pip_size": 0.0001,
        "decimals": 4,
    },
    {
        "symbol": "USDCAD",
        "name": "US Dollar / Canadian Dollar",
        "base": "USD",
        "quote": "CAD",
        "class": "FX MAJOR",
        "cot": "CAD",
        "futures": "6C=F",
        "inverse_futures": True,
        "bond_currency": "CAD",
        "pip_size": 0.0001,
        "decimals": 4,
    },
    {
        "symbol": "USDCHF",
        "name": "US Dollar / Swiss Franc",
        "base": "USD",
        "quote": "CHF",
        "class": "FX MAJOR",
        "cot": "CHF",
        "futures": "6S=F",
        "inverse_futures": True,
        "bond_currency": "CHF",
        "pip_size": 0.0001,
        "decimals": 4,
    },
    {
        "symbol": "XAUUSD",
        "name": "Gold Spot / US Dollar",
        "base": "XAU",
        "quote": "USD",
        "class": "METAL",
        "cot": "GOLD",
        "futures": "GC=F",
        "bond_currency": None,
        "pip_size": 0.1,
        "decimals": 2,
    },
]

PAIR_MAP = {pair["symbol"]: pair for pair in PAIRS}
FX_PAIRS = [pair for pair in PAIRS if pair["bond_currency"]]
GOLD = PAIR_MAP["XAUUSD"]

CURRENCY_LABELS = {
    "USD": "US Dollar",
    "EUR": "Euro",
    "GBP": "British Pound",
    "JPY": "Japanese Yen",
    "AUD": "Australian Dollar",
    "CAD": "Canadian Dollar",
    "CHF": "Swiss Franc",
    "GOLD": "Gold",
}

# Display names for the COT contract universe.
COT_MARKETS = {
    "EUR": "EURO FX",
    "GBP": "BRITISH POUND",
    "JPY": "JAPANESE YEN",
    "AUD": "AUSTRALIAN DOLLAR",
    "CAD": "CANADIAN DOLLAR",
    "CHF": "SWISS FRANC",
    "GOLD": "GOLD",
}

# ---------------------------------------------------------------------------
# Price feeds (Yahoo Finance)
# ---------------------------------------------------------------------------
# Spot FX and gold for the dashboard rows. Gold uses the front futures contract
# because Yahoo has no free XAU spot feed.
INTERMARKET_SYMBOLS = {
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "JPY=X",
    "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X",
    "USDCHF": "USDCHF=X",
    "XAUUSD": "GC=F",
}

FUTURES_SYMBOLS = {pair["symbol"]: pair["futures"] for pair in PAIRS}

# ---------------------------------------------------------------------------
# Box thresholds
# ---------------------------------------------------------------------------
# Box 1 - a spread inside +/- this many percentage points is "Neutral".
RATE_FAVOR_THRESHOLD = 0.10

# Box 2 - one-sided positioning bands (percent of open speculative interest).
EXTREME_POSITIONING_PCT = 80.0
BULLISH_POSITIONING_PCT = 55.0
BEARISH_POSITIONING_PCT = 45.0

# Box 5 - annualised implied vol is converted to a one-day move with sqrt(252).
TRADING_DAYS = 252
RANGE_LOOKBACK_DAYS = 21
OPTIONS_EXPIRY_LABEL = "10:00 AM NY / Evening PKT"

# ---------------------------------------------------------------------------
# Staleness budgets (calendar days)
# ---------------------------------------------------------------------------
MACRO_STALE_DAYS = 5
COT_STALE_DAYS = 10
PRICE_STALE_DAYS = 4
FUTURES_STALE_DAYS = 4
MANUAL_STALE_DAYS = 3

MACRO_LOOKBACK_ROWS = 21
COT_INDEX_WINDOW = 52
COT_CROWDED_HIGH = 85.0
COT_CROWDED_LOW = 15.0

# ---------------------------------------------------------------------------
# Sessions (Asia/Karachi)
# ---------------------------------------------------------------------------
# (start_minute_of_day, end_minute_of_day, label), evaluated in order.
SESSION_WINDOWS = [
    (5 * 60, 12 * 60, "ASIAN"),
    (12 * 60, 17 * 60, "LONDON"),
    (17 * 60, 20 * 60, "NEW YORK"),
    (20 * 60, 24 * 60, "OFF-HOURS"),
    (0 * 60, 5 * 60, "OFF-HOURS"),
]

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

HTTP_TIMEOUT = 25
HTTP_RETRIES = 3
