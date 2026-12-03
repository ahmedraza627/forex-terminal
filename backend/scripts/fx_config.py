"""Central configuration for the FX Macro & Prop Execution Terminal.

Everything tunable lives here so the sync scripts, the desk engine and the
prop ledger all read a single source of truth.
"""

from __future__ import annotations

from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent

DB_PATH = BACKEND_DIR / "fx_history.db"
FRONTEND_DATA_DIR = PROJECT_ROOT / "frontend" / "public" / "data"
LATEST_JSON = FRONTEND_DATA_DIR / "latest.json"
HISTORY_JSON = FRONTEND_DATA_DIR / "history.json"

TIMEZONE = "Asia/Karachi"
TIMEZONE_LABEL = "PKT"

# ---------------------------------------------------------------------------
# Instruments (Layers 1-4 are USD-centric; these are the tradeable expressions)
# ---------------------------------------------------------------------------
INSTRUMENTS = [
    {
        "symbol": "EURUSD",
        "name": "Euro / US Dollar",
        "class": "FX MAJOR",
        "pip_size": 0.0001,
        "pip_value_per_lot": 10.0,
        "default_sl_pips": 20,
    },
    {
        "symbol": "GBPUSD",
        "name": "British Pound / US Dollar",
        "class": "FX MAJOR",
        "pip_size": 0.0001,
        "pip_value_per_lot": 10.0,
        "default_sl_pips": 25,
    },
    {
        "symbol": "USDJPY",
        "name": "US Dollar / Japanese Yen",
        "class": "FX MAJOR",
        "pip_size": 0.01,
        "pip_value_per_lot": 10.0,
        "default_sl_pips": 25,
    },
    {
        "symbol": "AUDUSD",
        "name": "Australian Dollar / US Dollar",
        "class": "FX MAJOR",
        "pip_size": 0.0001,
        "pip_value_per_lot": 10.0,
        "default_sl_pips": 20,
    },
    {
        "symbol": "USDCAD",
        "name": "US Dollar / Canadian Dollar",
        "class": "FX MAJOR",
        "pip_size": 0.0001,
        "pip_value_per_lot": 10.0,
        "default_sl_pips": 20,
    },
    {
        "symbol": "USDCHF",
        "name": "US Dollar / Swiss Franc",
        "class": "FX MAJOR",
        "pip_size": 0.0001,
        "pip_value_per_lot": 10.0,
        "default_sl_pips": 20,
    },
    {
        "symbol": "XAUUSD",
        "name": "Gold Spot / US Dollar",
        "class": "METAL",
        "pip_size": 0.10,
        "pip_value_per_lot": 10.0,
        "default_sl_pips": 150,
    },
]

INSTRUMENT_MAP = {item["symbol"]: item for item in INSTRUMENTS}

# Pair sign relative to a stronger US dollar. USD-quoted pairs fall when the
# dollar firms; USD-base pairs and USD index rise.
PAIR_SIGN = {
    "EURUSD": -1.0,
    "GBPUSD": -1.0,
    "AUDUSD": -1.0,
    "XAUUSD": -1.0,
    "USDJPY": 1.0,
    "USDCAD": 1.0,
    "USDCHF": 1.0,
}

# ---------------------------------------------------------------------------
# Instrument behaviour profiles
# ---------------------------------------------------------------------------
# Each tradeable expression reads the same four USD-centric layers, but with a
# different sensitivity, because the transmission channel is not identical:
#
#   EURUSD  - rate differential led (macro dominant), tight DXY correlation
#   GBPUSD  - positioning / flow led (speculative COT + momentum heavy)
#   XAUUSD  - real-yield & intermarket led, least COT-driven, highest beta
#
# `layer_weights` must sum to 1.0. `momentum_scale_pct` is the 20-day price move
# that counts as full price conviction, and `divergence_penalty` is how much a
# price path that fights the flow discounts the score (gold diverges more
# often, so it is penalised harder).
INSTRUMENT_PROFILES = {
    "EURUSD": {
        "correlation_group": "USD-FX",
        "layer_weights": {1: 0.32, 2: 0.24, 3: 0.30, 4: 0.14},
        "momentum_scale_pct": 1.6,
        "divergence_penalty": 0.22,
    },
    "GBPUSD": {
        "correlation_group": "USD-FX",
        "layer_weights": {1: 0.26, 2: 0.32, 3: 0.28, 4: 0.14},
        "momentum_scale_pct": 2.0,
        "divergence_penalty": 0.24,
    },
    "XAUUSD": {
        "correlation_group": "METALS",
        "layer_weights": {1: 0.22, 2: 0.20, 3: 0.42, 4: 0.16},
        "momentum_scale_pct": 4.0,
        "divergence_penalty": 0.38,
    },
}

DEFAULT_PROFILE = {
    "correlation_group": "USD-FX",
    "layer_weights": {1: 0.30, 2: 0.25, 3: 0.30, 4: 0.15},
    "momentum_scale_pct": 2.0,
    "divergence_penalty": 0.22,
}

CORRELATION_GROUPS = {
    "USD-FX": "USD-beta FX majors",
    "METALS": "USD-quoted metals",
}

# Price up/down this much of the momentum scale already fights the flow enough
# to be called out in the desk note; beyond the second level the posture is
# demoted to low conviction instead of being published as a trade.
DIVERGENCE_NOTE_RATIO = 0.35
DIVERGENCE_BLOCK_RATIO = 0.75

# ---------------------------------------------------------------------------
# Confluence engine
# ---------------------------------------------------------------------------
LAYER_TITLES = {
    1: "Macro / Rate Differential",
    2: "CFTC Positioning",
    3: "Intermarket Regime",
    4: "Event Risk",
}

LAYER_WEIGHTS = {1: 0.30, 2: 0.25, 3: 0.30, 4: 0.15}

# Price-action divergence budget: how far an instrument's own 20-day move can
# disagree with the USD flow before the edge is discounted.

# A layer only counts as "supporting" above this absolute pair bias.
SUPPORT_MIN_ABS_BIAS = 0.10
# Opposing layers beyond this magnitude are a hard contradiction.
CONTRADICTION_ABS_BIAS = 0.15
# Minimum number of supporting layers before a directional posture is allowed.
MIN_SUPPORTING_LAYERS = 2

LONG_THRESHOLD = 62.0
SHORT_THRESHOLD = 38.0

# Hard floor: no directional posture may be published below this score. A pair
# that clears the confluence gates but scores lower is a low-conviction stand
# aside, never a trade.
MIN_CONVICTION_SCORE = 45.0

MACRO_LOOKBACK_ROWS = 21          # ~1 month of business days
MACRO_STALE_DAYS = 5
COT_STALE_DAYS = 10
INTERMARKET_STALE_DAYS = 4
NEWS_STALE_DAYS = 8

COT_INDEX_WINDOW = 52
COT_CROWDED_HIGH = 85.0
COT_CROWDED_LOW = 15.0

# ---------------------------------------------------------------------------
# CFTC markets
# ---------------------------------------------------------------------------
COT_MARKETS = {
    "EUR": "EURO FX",
    "GBP": "BRITISH POUND",
    "JPY": "JAPANESE YEN",
    "AUD": "AUSTRALIAN DOLLAR",
    "CAD": "CANADIAN DOLLAR",
    "CHF": "SWISS FRANC",
    "GOLD": "GOLD",
    "DXY": "U.S. DOLLAR INDEX",
}

# Display metadata for cross-asset symbols that are not tradeable FX instruments.
MARKET_METADATA = {
    "DXY": ("US Dollar Index", "INDEX"),
    "VIX": ("CBOE Volatility Index", "VOLATILITY"),
    "SPX": ("S&P 500", "INDEX"),
    "CL": ("WTI Crude Oil (CL)", "ENERGY"),
}

# ---------------------------------------------------------------------------
# Intermarket symbols (Yahoo Finance)
# ---------------------------------------------------------------------------
INTERMARKET_SYMBOLS = {
    "DXY": "DX-Y.NYB",
    "XAUUSD": "GC=F",
    "VIX": "^VIX",
    "SPX": "^GSPC",
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "JPY=X",
    "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X",
    "USDCHF": "USDCHF=X",
    "CL": "CL=F",
}

ATR_PERIOD = 14
ATR_LOW_RATIO = 0.75
ATR_HIGH_RATIO = 1.25

# ---------------------------------------------------------------------------
# News lock
# ---------------------------------------------------------------------------
NEWS_CURRENCIES = ("USD", "EUR", "GBP")
NEWS_IMPACTS = ("High",)
NEWS_LOCK_MINUTES = 30  # 30 min before -> 30 min after a high-impact release

# ---------------------------------------------------------------------------
# Sessions (Asia/Karachi)
# ---------------------------------------------------------------------------
# (start_minute_of_day, end_minute_of_day, label), evaluated in order.
SESSION_WINDOWS = [
    (5 * 60, 12 * 60, "ASIAN"),
    (12 * 60, 17 * 60, "LONDON KILLZONE"),
    (17 * 60, 20 * 60, "NY KILLZONE"),
    (20 * 60, 24 * 60, "OFF-HOURS"),
    (0 * 60, 5 * 60, "OFF-HOURS"),
]

# ---------------------------------------------------------------------------
# Prop firm guardrails (defaults, overridable in SQLite)
# ---------------------------------------------------------------------------
PROP_DEFAULTS = {
    "account_size": 10000.0,
    "max_daily_loss_pct": 5.0,
    "max_overall_dd_pct": 10.0,
    "risk_per_trade_pct": 0.5,
    "max_trades_per_session": 2,
    "max_consecutive_losses": 2,
    "current_equity": 10000.0,
    "peak_equity": 10000.0,
    "start_of_day_balance": 10000.0,
    "firm_name": "Funded Challenge",
    "phase": "PHASE 1",
}

MIN_LOT = 0.01
LOT_STEP = 0.01

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

HTTP_TIMEOUT = 25
HTTP_RETRIES = 3
