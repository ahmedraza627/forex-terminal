"""Single source of truth for the 5-Box Institutional Forex Terminal.

The main view is the seven FX majors plus gold. Silver, WTI crude, Bitcoin and
Ether are configured as secondary assets: they already carry official CFTC
codes, futures tickers and spot feeds, so promoting one is a one-line change
(false -> true) and no engine work.

Every tunable - universe mapping, official COT codes, FRED series, thresholds,
staleness budgets - lives here so the sync scripts and the box engine cannot
drift apart.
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
NY_TIMEZONE = "America/New_York"

# ---------------------------------------------------------------------------
# Asset universe
# ---------------------------------------------------------------------------
# yield_base / yield_quote drive the 2Y spread: always base minus quote, so
# EUR/USD = DE02Y - US02Y and USD/JPY = US02Y - JP02Y.
MAIN_ASSETS = [
    {
        "symbol": "EURUSD",
        "name": "Euro / US Dollar",
        "class": "FX MAJOR",
        "base": "EUR",
        "quote": "USD",
        "cot": "EUR",
        "cot_code": "099741",
        "cot_report": "TFF",
        "futures": "6E=F",
        "bond_currency": "EUR",
        "pip_size": 0.0001,
        "decimals": 4,
        "unit": "pips",
        "secondary": False,
    },
    {
        "symbol": "GBPUSD",
        "name": "British Pound / US Dollar",
        "class": "FX MAJOR",
        "base": "GBP",
        "quote": "USD",
        "cot": "GBP",
        "cot_code": "096742",
        "cot_report": "TFF",
        "futures": "6B=F",
        "bond_currency": "GBP",
        "pip_size": 0.0001,
        "decimals": 4,
        "unit": "pips",
        "secondary": False,
    },
    {
        "symbol": "USDJPY",
        "name": "US Dollar / Japanese Yen",
        "class": "FX MAJOR",
        "base": "USD",
        "quote": "JPY",
        "cot": "JPY",
        "cot_code": "097741",
        "cot_report": "TFF",
        "futures": "6J=F",
        "inverse_futures": True,
        "bond_currency": "JPY",
        "pip_size": 0.01,
        "decimals": 3,
        "unit": "pips",
        "secondary": False,
    },
    {
        "symbol": "AUDUSD",
        "name": "Australian Dollar / US Dollar",
        "class": "FX MAJOR",
        "base": "AUD",
        "quote": "USD",
        "cot": "AUD",
        "cot_code": "232741",
        "cot_report": "TFF",
        "futures": "6A=F",
        "bond_currency": "AUD",
        "pip_size": 0.0001,
        "decimals": 4,
        "unit": "pips",
        "secondary": False,
    },
    {
        "symbol": "USDCAD",
        "name": "US Dollar / Canadian Dollar",
        "class": "FX MAJOR",
        "base": "USD",
        "quote": "CAD",
        "cot": "CAD",
        "cot_code": "090741",
        "cot_report": "TFF",
        "futures": "6C=F",
        "inverse_futures": True,
        "bond_currency": "CAD",
        "pip_size": 0.0001,
        "decimals": 4,
        "unit": "pips",
        "secondary": False,
    },
    {
        "symbol": "USDCHF",
        "name": "US Dollar / Swiss Franc",
        "class": "FX MAJOR",
        "base": "USD",
        "quote": "CHF",
        "cot": "CHF",
        "cot_code": "092741",
        "cot_report": "TFF",
        "futures": "6S=F",
        "inverse_futures": True,
        "bond_currency": "CHF",
        "pip_size": 0.0001,
        "decimals": 4,
        "unit": "pips",
        "secondary": False,
    },
    {
        "symbol": "NZDUSD",
        "name": "New Zealand Dollar / US Dollar",
        "class": "FX MAJOR",
        "base": "NZD",
        "quote": "USD",
        "cot": "NZD",
        "cot_code": "112741",
        "cot_report": "TFF",
        "futures": "6N=F",
        "bond_currency": "NZD",
        "pip_size": 0.0001,
        "decimals": 4,
        "unit": "pips",
        "secondary": False,
    },
    {
        "symbol": "XAUUSD",
        "name": "Gold Spot / US Dollar",
        "class": "METAL",
        "base": "XAU",
        "quote": "USD",
        "cot": "GOLD",
        "cot_code": "088691",
        "cot_report": "DISAGG",
        "futures": "GC=F",
        "bond_currency": None,
        "macro_driver": "real_yield",
        "pip_size": 0.1,
        "decimals": 2,
        "unit": "pts",
        "secondary": False,
    },
    {
        "symbol": "NG",
        "name": "Natural Gas",
        "class": "ENERGY",
        "base": "NG",
        "quote": "USD",
        "cot": "NG",
        "cot_code": "023651",
        "cot_report": "DISAGG",
        "futures": "NG=F",
        "bond_currency": None,
        "macro_driver": "term_structure",
        "pip_size": 0.001,
        "decimals": 3,
        "unit": "pts",
        "secondary": False,
    },
    {
        "symbol": "HG",
        "name": "Copper",
        "class": "METAL",
        "base": "HG",
        "quote": "USD",
        "cot": "HG",
        "cot_code": "085692",
        "cot_report": "DISAGG",
        "futures": "HG=F",
        "bond_currency": None,
        "macro_driver": "term_structure",
        "pip_size": 0.0005,
        "decimals": 4,
        "unit": "pts",
        "secondary": False,
    },
    {
        "symbol": "NAS100",
        "name": "Nasdaq 100",
        "class": "INDEX",
        "base": "NAS100",
        "quote": "USD",
        "cot": None,
        "cot_code": None,
        "cot_report": None,
        "futures": "NQ=F",
        "bond_currency": None,
        "macro_driver": "index",
        "pip_size": 1.0,
        "decimals": 2,
        "unit": "pts",
        "secondary": False,
    },
    {
        "symbol": "SP500",
        "name": "S&P 500",
        "class": "INDEX",
        "base": "SP500",
        "quote": "USD",
        "cot": None,
        "cot_code": None,
        "cot_report": None,
        "futures": "ES=F",
        "bond_currency": None,
        "macro_driver": "index",
        "pip_size": 1.0,
        "decimals": 2,
        "unit": "pts",
        "secondary": False,
    },
    {
        "symbol": "UK100",
        "name": "FTSE 100",
        "class": "INDEX",
        "base": "UK100",
        "quote": "USD",
        "cot": None,
        "cot_code": None,
        "cot_report": None,
        "futures": "Z=F",
        "bond_currency": None,
        "macro_driver": "index",
        "pip_size": 1.0,
        "decimals": 2,
        "unit": "pts",
        "secondary": False,
    },
]

SECONDARY_ASSETS = [
    {
        "symbol": "XAGUSD",
        "name": "Silver Spot / US Dollar",
        "class": "METAL",
        "base": "XAG",
        "quote": "USD",
        "cot": "SILVER",
        "cot_code": "084691",
        "cot_report": "DISAGG",
        "futures": "SI=F",
        "bond_currency": None,
        "macro_driver": "real_yield",
        "pip_size": 0.01,
        "decimals": 3,
        "unit": "pts",
        "secondary": False,
    },
    {
        "symbol": "CL",
        "name": "WTI Crude Oil",
        "class": "ENERGY",
        "base": "CL",
        "quote": "USD",
        "cot": "OIL",
        "cot_code": "067651",
        "cot_report": "DISAGG",
        "futures": "CL=F",
        "bond_currency": None,
        "macro_driver": "oil_curve",
        "pip_size": 0.01,
        "decimals": 2,
        "unit": "pts",
        "secondary": False,
    },
    {
        "symbol": "BTCUSD",
        "name": "Bitcoin / US Dollar",
        "class": "CRYPTO",
        "base": "BTC",
        "quote": "USD",
        "cot": "BTC",
        "cot_code": "133741",
        "cot_report": "TFF",
        "futures": "BTC=F",
        "bond_currency": None,
        "pip_size": 1.0,
        "decimals": 0,
        "unit": "pts",
        "secondary": False,
    },
    {
        "symbol": "ETHUSD",
        "name": "Ether / US Dollar",
        "class": "CRYPTO",
        "base": "ETH",
        "quote": "USD",
        "cot": "ETH",
        "cot_code": "146021",
        "cot_report": "TFF",
        "futures": "ETH=F",
        "bond_currency": None,
        "pip_size": 0.1,
        "decimals": 1,
        "unit": "pts",
        "secondary": False,
    },
]

# The dashboard shows MAIN_ASSETS; secondary assets are configured and synced
# only when promoted by setting secondary=False above.
ALL_ASSETS = MAIN_ASSETS + SECONDARY_ASSETS
PAIRS = ALL_ASSETS
ASSET_MAP = {asset["symbol"]: asset for asset in ALL_ASSETS}
PAIR_MAP = ASSET_MAP
FX_PAIRS = [asset for asset in MAIN_ASSETS if asset.get("bond_currency")]
GOLD = ASSET_MAP["XAUUSD"]

# 2Y yield series keys used in backend/data/manual_daily_inputs.json.
YIELD_SERIES = {
    "USD": "DGS2",
    "EUR": "DE02Y",
    "GBP": "GB02Y",
    "JPY": "JP02Y",
    "AUD": "AU02Y",
    "CAD": "CA02Y",
    "CHF": "CH02Y",
    "NZD": "NZ02Y",
}
LIVE_YIELD_SERIES = {"USD"}

CURRENCY_LABELS = {
    "USD": "US Dollar",
    "EUR": "Euro",
    "GBP": "British Pound",
    "JPY": "Japanese Yen",
    "AUD": "Australian Dollar",
    "CAD": "Canadian Dollar",
    "CHF": "Swiss Franc",
    "NZD": "New Zealand Dollar",
    "XAU": "Gold",
    "XAG": "Silver",
    "CL": "WTI Crude",
    "BTC": "Bitcoin",
    "ETH": "Ether",
}

# ---------------------------------------------------------------------------
# Official CFTC COT mapping
# ---------------------------------------------------------------------------
# report: TFF = Traders in Financial Futures (Leveraged Funds + Asset Managers)
#         DISAGG = Disaggregated (Managed Money)
COT_MARKETS = {
    "EUR": "EURO FX",
    "GBP": "BRITISH POUND",
    "JPY": "JAPANESE YEN",
    "AUD": "AUSTRALIAN DOLLAR",
    "CAD": "CANADIAN DOLLAR",
    "CHF": "SWISS FRANC",
    "NZD": "NEW ZEALAND DOLLAR",
    "DXY": "US DOLLAR INDEX",
    "GOLD": "GOLD",
    "SILVER": "SILVER",
    "OIL": "WTI CRUDE OIL",
    "BTC": "BITCOIN",
    "ETH": "ETHER",
}

COT_CODES = {
    "EUR": {"code": "099741", "report": "TFF", "name": "EURO FX"},
    "GBP": {"code": "096742", "report": "TFF", "name": "BRITISH POUND"},
    "JPY": {"code": "097741", "report": "TFF", "name": "JAPANESE YEN"},
    "AUD": {"code": "232741", "report": "TFF", "name": "AUSTRALIAN DOLLAR"},
    "CAD": {"code": "090741", "report": "TFF", "name": "CANADIAN DOLLAR"},
    "CHF": {"code": "092741", "report": "TFF", "name": "SWISS FRANC"},
    "NZD": {"code": "112741", "report": "TFF", "name": "NEW ZEALAND DOLLAR"},
    "DXY": {"code": "098662", "report": "TFF", "name": "U.S. DOLLAR INDEX"},
    "GOLD": {"code": "088691", "report": "DISAGG", "name": "GOLD"},
    "SILVER": {"code": "084691", "report": "DISAGG", "name": "SILVER"},
    "OIL": {"code": "067651", "report": "DISAGG", "name": "WTI CRUDE OIL"},
    "BTC": {"code": "133741", "report": "TFF", "name": "BITCOIN"},
    "ETH": {"code": "146021", "report": "TFF", "name": "ETHER"},
}

CODE_TO_MARKET = {spec["code"]: market for market, spec in COT_CODES.items()}

# ---------------------------------------------------------------------------
# Macro feeds (FRED series ids)
# ---------------------------------------------------------------------------
FRED_SERIES = {
    "DGS2": "dgs2",          # US 2Y nominal
    "DGS10": "dgs10",        # US 10Y nominal (indices driver)
    "DFII10": "dfii10",      # US 10Y real yield (gold / silver driver)
    "DCOILWTICO": "dcoilwtico",
    "CBBTCUSD": "cbbtcusd",
    "CBETHUSD": "cbethusd",
    "RRPONTSYD": "rrpontsyd",  # Fed overnight reverse repo (liquidity)
    "WALCL": "walcl",          # Fed balance sheet
    "WTREGEN": "wtregen",      # Treasury General Account (liquidity)
    "VIXCLS": "vixcls",        # CBOE VIX (indices driver)
}
FRED_COLUMNS = tuple(FRED_SERIES.values())
DGS10_SERIES = "DGS10"

# ---------------------------------------------------------------------------
# Price feeds (Yahoo Finance)
# ---------------------------------------------------------------------------
INTERMARKET_SYMBOLS = {
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "JPY=X",
    "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X",
    "USDCHF": "USDCHF=X",
    "NZDUSD": "NZDUSD=X",
    "XAUUSD": "GC=F",
    "XAGUSD": "SI=F",
    "CL": "CL=F",
    "BTCUSD": "BTC-USD",
    "ETHUSD": "ETH-USD",
}

FUTURES_SYMBOLS = {asset["symbol"]: asset["futures"] for asset in ALL_ASSETS}

# ---------------------------------------------------------------------------
# Box 1 - rate gap rules
# ---------------------------------------------------------------------------
SPREAD_NEUTRAL_BPS = 10.0     # spread inside +/-10 bps = neutral
SPREAD_CHANGE_BPS = 5.0       # 5-day shift that counts as widening/narrowing

# ---------------------------------------------------------------------------
# Box 2 - 52-week COT index bands
# ---------------------------------------------------------------------------
COT_INDEX_WINDOW = 52
COT_EXTREME_HIGH = 80.0
COT_EXTREME_LOW = 20.0
COT_BULLISH_MIN = 55.0
COT_BEARISH_MAX = 45.0
# Legacy helpers still used by fx_math.cot_flag / older reports.
COT_CROWDED_HIGH = 85.0
COT_CROWDED_LOW = 15.0

# ---------------------------------------------------------------------------
# Box 3 - futures Price / OI / Volume matrix
# ---------------------------------------------------------------------------
VOLUME_LOOKBACK_DAYS = 20
HIGH_VOLUME_RATIO = 1.2

# ---------------------------------------------------------------------------
# Box 4 - option magnets
# ---------------------------------------------------------------------------
MAGNET_MIN_NOTIONAL_B = 1.0
MAGNET_MIN_CONTRACTS = 2500
MAGNET_MAX_DISTANCE_PIPS = 80
MAGNET_ACTIVE_MIN_PIPS = 15
MAGNET_ACTIVE_MAX_PIPS = 40
MAGNET_WALL_NOTIONAL_B = 2.0
MAGNET_SCORE_PIPS = 50
OPTION_CUT_NY = (10, 0)  # 10:00 AM New York
OPTIONS_EXPIRY_LABEL = "10:00 AM NY / 8:00 PM PKT"

# ---------------------------------------------------------------------------
# Box 5 - expected range + composite verdict
# ---------------------------------------------------------------------------
TRADING_DAYS = 252
EXPECTED_RANGE_DIVISOR = 15.8745  # sqrt(252), annualised vol -> daily move
RANGE_LOOKBACK_DAYS = 21
RANGE_EXHAUSTED_PCT = 0.85
RANGE_ROOM_PCT = 0.35

SCORE_WEIGHTS = {"rate_gap": 3, "positioning": 2, "money_flow": 3, "magnets": 2}
SCORE_MIN = -10
SCORE_MAX = 10
SCORE_EXHAUSTION_CAP = 3

VERDICT_BANDS = (
    (7, "STRONG BUY"),
    (4, "MILD BUY"),
    (-3, "NO TRADE / WAIT"),
    (-6, "MILD SELL"),
    (-10, "STRONG SELL"),
)
MOOD_STRONG_USD = 1.5
MOOD_WEAK_USD = -1.5

# ---------------------------------------------------------------------------
# Staleness budgets (calendar days)
# ---------------------------------------------------------------------------
MACRO_STALE_DAYS = 5
COT_STALE_DAYS = 10
PRICE_STALE_DAYS = 4
FUTURES_STALE_DAYS = 4
MANUAL_STALE_DAYS = 3

MACRO_LOOKBACK_ROWS = 30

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

_GROUP_MAP = {
    "EURUSD": "FX", "GBPUSD": "FX", "USDJPY": "FX", "AUDUSD": "FX",
    "USDCAD": "FX", "USDCHF": "FX", "NZDUSD": "FX",
    "XAUUSD": "COMMODITY", "XAGUSD": "COMMODITY", "CL": "COMMODITY",
    "NG": "COMMODITY", "HG": "COMMODITY",
    "NAS100": "INDEX", "SP500": "INDEX", "UK100": "INDEX",
    "BTCUSD": "CRYPTO", "ETHUSD": "CRYPTO",
}
_MACRO_DRIVER_MAP = {
    "XAUUSD": "real_yield", "XAGUSD": "real_yield",
    "CL": "term_structure", "NG": "term_structure", "HG": "term_structure",
    "NAS100": "index", "SP500": "index", "UK100": "index",
    "BTCUSD": "crypto", "ETHUSD": "crypto",
}
for _asset in ALL_ASSETS:
    _asset.setdefault("group", _GROUP_MAP.get(_asset["symbol"], "FX"))
    _asset.setdefault("macro_driver", _MACRO_DRIVER_MAP.get(_asset["symbol"]))

# Spot price symbols for all 17 assets.
INTERMARKET_SYMBOLS.update({
    "NG": "NG=F",
    "HG": "HG=F",
    "NAS100": "^NDX",
    "SP500": "^GSPC",
    "UK100": "^FTSE",
})
# Futures symbols already derived from assets.
# COT codes for new commodities.
COT_CODES.setdefault("NG", {"code": "023651", "report": "DISAGG", "name": "NATURAL GAS"})
COT_CODES.setdefault("HG", {"code": "085692", "report": "DISAGG", "name": "COPPER"})
COT_MARKETS.setdefault("NG", "NATURAL GAS")
COT_MARKETS.setdefault("HG", "COPPER")
CODE_TO_MARKET = {spec["code"]: market for market, spec in COT_CODES.items()}
