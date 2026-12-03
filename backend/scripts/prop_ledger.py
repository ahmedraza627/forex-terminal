"""Prop firm drawdown, rule and position-size ledger.

Pure functions for rule evaluation plus a thin SQLite persistence layer. The
defaults model a common funded-challenge ruleset, overridable in `prop_config`.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import asdict, dataclass, fields
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402


@dataclass
class PropConfig:
    account_size: float = 10000.0
    max_daily_loss_pct: float = 5.0
    max_overall_dd_pct: float = 10.0
    risk_per_trade_pct: float = 0.5
    max_trades_per_session: int = 2
    max_consecutive_losses: int = 2
    current_equity: float = 10000.0
    peak_equity: float = 10000.0
    start_of_day_balance: float = 10000.0
    firm_name: str = "Funded Challenge"
    phase: str = "PHASE 1"

    @classmethod
    def from_row(cls, row: dict[str, Any] | None) -> "PropConfig":
        if not row:
            return cls()
        allowed = {f.name for f in fields(cls)}
        cleaned = {k: v for k, v in row.items() if k in allowed and v is not None}
        return cls(**cleaned)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# Rule identifiers surfaced in the UI and history log.
LOCK_DAILY = "DAILY_LOSS_LIMIT"
LOCK_DRAWDOWN = "MAX_DRAWDOWN"
LOCK_COOLDOWN = "CONSECUTIVE_LOSS_COOLDOWN"
LOCK_TRADE_CAP = "SESSION_TRADE_CAP"


def evaluate_prop_state(
    config: PropConfig,
    equity: float,
    start_of_day_balance: float,
    peak_equity: float,
    trades: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate every prop rule and return the remaining risk budget."""
    daily_limit = config.account_size * config.max_daily_loss_pct / 100.0
    daily_loss = max(0.0, start_of_day_balance - equity)
    daily_buffer = max(0.0, daily_limit - daily_loss)

    overall_limit = config.account_size * config.max_overall_dd_pct / 100.0
    overall_dd = max(0.0, peak_equity - equity)
    overall_buffer = max(0.0, overall_limit - overall_dd)

    closed = [t for t in trades if str(t.get("result", "CLOSED")).upper() != "OPEN"]
    open_risk = sum(
        float(t.get("risk_amount") or 0.0)
        for t in trades
        if str(t.get("result", "")).upper() == "OPEN"
    )

    consecutive_losses = 0
    for trade in reversed(closed):
        if float(trade.get("pnl") or 0.0) < 0:
            consecutive_losses += 1
        else:
            break

    locks: list[dict[str, str]] = []
    if daily_loss >= daily_limit - 1e-9:
        locks.append({"rule": LOCK_DAILY, "label": "Daily loss limit reached"})
    if overall_dd >= overall_limit - 1e-9:
        locks.append({"rule": LOCK_DRAWDOWN, "label": "Max overall drawdown breached"})
    if consecutive_losses >= config.max_consecutive_losses:
        locks.append({"rule": LOCK_COOLDOWN, "label": f"{consecutive_losses} consecutive losses"})
    if len(closed) >= config.max_trades_per_session:
        locks.append({"rule": LOCK_TRADE_CAP, "label": "Session trade cap reached"})

    per_trade_budget = equity * config.risk_per_trade_pct / 100.0
    available = min(daily_buffer, overall_buffer, per_trade_budget)
    available = max(0.0, available - open_risk)
    if locks:
        available = 0.0

    status = "OPEN" if not locks else "LOCKED"
    return {
        "status": status,
        "locks": locks,
        "primary_lock": locks[0]["rule"] if locks else None,
        "daily_limit": round(daily_limit, 2),
        "daily_loss": round(daily_loss, 2),
        "daily_buffer": round(daily_buffer, 2),
        "daily_used_pct": round(daily_loss / daily_limit * 100.0, 1) if daily_limit else 0.0,
        "overall_limit": round(overall_limit, 2),
        "overall_dd": round(overall_dd, 2),
        "overall_buffer": round(overall_buffer, 2),
        "overall_used_pct": round(overall_dd / overall_limit * 100.0, 1) if overall_limit else 0.0,
        "per_trade_budget": round(per_trade_budget, 2),
        "available_risk": round(available, 2),
        "open_risk": round(open_risk, 2),
        "trades_taken": len(closed),
        "trades_remaining": max(0, config.max_trades_per_session - len(closed)),
        "consecutive_losses": consecutive_losses,
        "cooldown_required": consecutive_losses >= config.max_consecutive_losses,
    }


def position_size(
    risk_budget: float,
    sl_pips: float,
    pip_value_per_lot: float = 10.0,
    min_lot: float = None,
    lot_step: float = None,
) -> dict[str, float]:
    """Exact lots for a risk budget and stop distance (never exceeds budget)."""
    min_lot = cfg.MIN_LOT if min_lot is None else min_lot
    lot_step = cfg.LOT_STEP if lot_step is None else lot_step
    if risk_budget <= 0 or sl_pips <= 0 or pip_value_per_lot <= 0:
        return {"lots": 0.0, "risk": 0.0, "per_pip": 0.0, "within_min_lot": False}

    raw = risk_budget / (sl_pips * pip_value_per_lot)
    steps = math.floor(raw / lot_step + 1e-9)
    lots = round(steps * lot_step, 2)
    per_pip = lots * pip_value_per_lot
    return {
        "lots": lots,
        "risk": round(lots * sl_pips * pip_value_per_lot, 2),
        "per_pip": round(per_pip, 2),
        "within_min_lot": lots >= min_lot,
    }


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------
def load_config(conn) -> PropConfig:
    conn = fx_db.init_db(conn)
    row = conn.execute("SELECT * FROM prop_config WHERE id = 1").fetchone()
    if row is None:
        config = PropConfig(**cfg.PROP_DEFAULTS)
        save_config(conn, config)
        return config
    return PropConfig.from_row(dict(row))


def save_config(conn, config: PropConfig) -> None:
    data = config.as_dict()
    conn.execute(
        """INSERT INTO prop_config
           (id, account_size, max_daily_loss_pct, max_overall_dd_pct, risk_per_trade_pct,
            max_trades_per_session, max_consecutive_losses, current_equity, peak_equity,
            start_of_day_balance, firm_name, phase, updated_at)
           VALUES (1, :account_size, :max_daily_loss_pct, :max_overall_dd_pct, :risk_per_trade_pct,
                   :max_trades_per_session, :max_consecutive_losses, :current_equity, :peak_equity,
                   :start_of_day_balance, :firm_name, :phase, :updated_at)
           ON CONFLICT(id) DO UPDATE SET
             account_size=excluded.account_size,
             max_daily_loss_pct=excluded.max_daily_loss_pct,
             max_overall_dd_pct=excluded.max_overall_dd_pct,
             risk_per_trade_pct=excluded.risk_per_trade_pct,
             max_trades_per_session=excluded.max_trades_per_session,
             max_consecutive_losses=excluded.max_consecutive_losses,
             current_equity=excluded.current_equity,
             peak_equity=excluded.peak_equity,
             start_of_day_balance=excluded.start_of_day_balance,
             firm_name=excluded.firm_name,
             phase=excluded.phase,
             updated_at=excluded.updated_at""",
        {**data, "updated_at": fx_db.utc_now_iso()},
    )
    conn.commit()


def fetch_trades(conn, session_date: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM prop_trades WHERE session_date = ? ORDER BY id ASC", (session_date,)
    ).fetchall()
    return fx_db.serialize_rows(rows)


def record_trade(
    conn,
    session_date: str,
    symbol: str,
    direction: str,
    lots: float,
    entry: float,
    stop: float,
    risk_amount: float,
    notes: str = "",
) -> int:
    cursor = conn.execute(
        """INSERT INTO prop_trades
           (session_date, symbol, direction, lots, entry, stop, risk_amount, pnl, result, notes, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'OPEN', ?, ?)""",
        (session_date, symbol, direction.upper(), lots, entry, stop, risk_amount, notes, fx_db.utc_now_iso()),
    )
    conn.commit()
    return int(cursor.lastrowid)


def close_trade(conn, trade_id: int, pnl: float) -> None:
    result = "WIN" if pnl > 0 else ("LOSS" if pnl < 0 else "BREAKEVEN")
    conn.execute(
        "UPDATE prop_trades SET pnl = ?, result = ? WHERE id = ?", (pnl, result, trade_id)
    )
    conn.commit()


def correlated_exposure(desk: Sequence[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Summarise same-direction exposure inside one correlation group.

    Two USD-beta FX majors both short is one dollar trade, not two: the desk
    should split the risk unit, not stack full size on each leg.
    """
    clusters: dict[tuple[str, str], list[str]] = {}
    for item in desk or []:
        if not item.get("tradeable"):
            continue
        direction = item.get("direction")
        if direction not in ("LONG", "SHORT"):
            continue
        group = str(item.get("correlation_group") or "USD-FX")
        clusters.setdefault((group, direction), []).append(str(item.get("symbol")))

    exposures: list[dict[str, Any]] = []
    for (group, direction), symbols in sorted(clusters.items()):
        if len(symbols) < 2:
            continue
        split = round(100.0 / len(symbols), 1)
        exposures.append(
            {
                "group": group,
                "group_label": cfg.CORRELATION_GROUPS.get(group, group),
                "direction": direction,
                "symbols": sorted(symbols),
                "split_pct": split,
                "guidance": (
                    f"{' + '.join(sorted(symbols))} are all {direction} inside "
                    f"{cfg.CORRELATION_GROUPS.get(group, group)} - split the risk "
                    f"unit to {split:.0f}% each or take the single cleanest setup."
                ),
            }
        )

    peak = max((len(item["symbols"]) for item in exposures), default=1)
    return {
        "exposures": exposures,
        "conflict": bool(exposures),
        "max_same_group": peak,
        "split_pct": round(100.0 / peak, 1),
        "guidance": (
            exposures[0]["guidance"]
            if exposures
            else "No overlapping same-direction exposure across correlated instruments."
        ),
    }


def sizing_table(config: PropConfig, state: dict, session_date: str) -> list[dict]:
    table = []
    for symbol, spec in cfg.INSTRUMENT_MAP.items():
        sl = float(spec["default_sl_pips"])
        sized = position_size(
            state["available_risk"],
            sl,
            float(spec["pip_value_per_lot"]),
        )
        table.append(
            {
                "symbol": symbol,
                "sl_pips": sl,
                "pip_value_per_lot": spec["pip_value_per_lot"],
                "lots": sized["lots"],
                "risk": sized["risk"],
                "per_pip": sized["per_pip"],
                "within_min_lot": sized["within_min_lot"],
            }
        )
    return table


def snapshot(
    conn,
    session_date: str | None = None,
    desk: Sequence[dict[str, Any]] | None = None,
) -> dict:
    conn = fx_db.init_db(conn)
    session_date = session_date or date.today().isoformat()
    config = load_config(conn)
    trades = fetch_trades(conn, session_date)
    state = evaluate_prop_state(
        config,
        equity=config.current_equity,
        start_of_day_balance=config.start_of_day_balance,
        peak_equity=config.peak_equity,
        trades=trades,
    )
    exposure = correlated_exposure(desk)
    payload = {
        "firm": config.firm_name,
        "phase": config.phase,
        "config": {
            "account_size": config.account_size,
            "max_daily_loss_pct": config.max_daily_loss_pct,
            "max_overall_dd_pct": config.max_overall_dd_pct,
            "risk_per_trade_pct": config.risk_per_trade_pct,
            "max_trades_per_session": config.max_trades_per_session,
            "max_consecutive_losses": config.max_consecutive_losses,
        },
        "equity": round(config.current_equity, 2),
        "peak_equity": round(config.peak_equity, 2),
        "start_of_day_balance": round(config.start_of_day_balance, 2),
        "state": state,
        "risk": {
            "equity": round(config.current_equity, 2),
            "peak_equity": round(config.peak_equity, 2),
            "daily_limit": state["daily_limit"],
            "daily_buffer": state["daily_buffer"],
            "daily_used_pct": state["daily_used_pct"],
            "overall_limit": state["overall_limit"],
            "overall_buffer": state["overall_buffer"],
            "overall_used_pct": state["overall_used_pct"],
            "available_risk": state["available_risk"],
            "correlated_exposure": exposure,
        },
        "sizing": sizing_table(config, state, session_date),
        "trades": trades,
        "session_date": session_date,
    }

    conn.execute(
        """INSERT INTO prop_compliance
           (session_date, status, daily_loss, daily_buffer, overall_dd, overall_buffer,
            trades_taken, consecutive_loss, payload_json, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(session_date) DO UPDATE SET
             status=excluded.status, daily_loss=excluded.daily_loss,
             daily_buffer=excluded.daily_buffer, overall_dd=excluded.overall_dd,
             overall_buffer=excluded.overall_buffer, trades_taken=excluded.trades_taken,
             consecutive_loss=excluded.consecutive_loss, payload_json=excluded.payload_json,
             updated_at=excluded.updated_at""",
        (
            session_date,
            state["status"],
            state["daily_loss"],
            state["daily_buffer"],
            state["overall_dd"],
            state["overall_buffer"],
            state["trades_taken"],
            state["consecutive_losses"],
            json.dumps(payload),
            fx_db.utc_now_iso(),
        ),
    )
    conn.commit()
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Prop account ledger")
    parser.add_argument("--date", default=None, help="session date (YYYY-MM-DD)")
    parser.add_argument("--show", action="store_true", help="print the current ledger")
    parser.add_argument("--log-trade", action="store_true", help="record a trade")
    parser.add_argument("--close-trade", type=int, default=None, help="trade id to close")
    parser.add_argument("--pnl", type=float, default=0.0)
    parser.add_argument("--symbol", default="EURUSD")
    parser.add_argument("--direction", default="LONG")
    parser.add_argument("--lots", type=float, default=0.0)
    parser.add_argument("--entry", type=float, default=0.0)
    parser.add_argument("--stop", type=float, default=0.0)
    parser.add_argument("--risk", type=float, default=0.0)
    parser.add_argument("--notes", default="")
    args = parser.parse_args()

    conn = fx_db.init_db()
    session_date = args.date or date.today().isoformat()

    if args.close_trade is not None:
        close_trade(conn, args.close_trade, args.pnl)
        print(f"[prop] closed trade {args.close_trade} with PnL {args.pnl:+.2f}")

    if args.log_trade:
        trade_id = record_trade(
            conn,
            session_date,
            args.symbol,
            args.direction,
            args.lots,
            args.entry,
            args.stop,
            args.risk,
            args.notes,
        )
        print(f"[prop] opened trade #{trade_id} {args.direction} {args.symbol} {args.lots} lots")

    payload = snapshot(conn, session_date)
    state = payload["state"]
    print(
        f"[prop] {payload['firm']} {payload['phase']} equity ${payload['equity']:,.2f} "
        f"status={state['status']} locks={[l['rule'] for l in state['locks']]}"
    )
    print(
        f"[prop] daily buffer ${state['daily_buffer']:,.2f} / overall buffer "
        f"${state['overall_buffer']:,.2f} / available risk ${state['available_risk']:,.2f}"
    )
    for row in payload["sizing"]:
        print(
            f"[prop] {row['symbol']:<7} SL {row['sl_pips']:>4.0f} pips -> "
            f"{row['lots']:.2f} lots (risk ${row['risk']:,.2f})"
        )
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
