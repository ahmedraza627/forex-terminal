"""Prop ledger: drawdown limits, cooldown locks and lot sizing maths."""

from __future__ import annotations

import pytest

from prop_ledger import (
    LOCK_COOLDOWN,
    LOCK_DAILY,
    LOCK_DRAWDOWN,
    LOCK_TRADE_CAP,
    PropConfig,
    correlated_exposure,
    evaluate_prop_state,
    position_size,
)


@pytest.fixture
def config() -> PropConfig:
    return PropConfig()


def _trade(pnl: float, result: str = None, risk: float = 50.0) -> dict:
    if result is None:
        result = "OPEN" if pnl == 0 else ("WIN" if pnl > 0 else "LOSS")
    return {"pnl": pnl, "result": result, "risk_amount": risk}


def test_defaults_match_the_configured_challenge(config):
    assert config.account_size == 10_000
    assert config.max_daily_loss_pct == 5.0
    assert config.max_overall_dd_pct == 10.0
    assert config.risk_per_trade_pct == 0.5
    assert config.max_trades_per_session == 2
    assert config.max_consecutive_losses == 2


def test_open_account_has_full_first_trade_budget(config):
    state = evaluate_prop_state(config, equity=10_000, start_of_day_balance=10_000, peak_equity=10_000, trades=[])
    assert state["status"] == "OPEN"
    assert state["locks"] == []
    assert state["daily_limit"] == 500.0
    assert state["overall_limit"] == 1000.0
    assert state["available_risk"] == 50.0  # 0.5% of equity
    assert state["trades_remaining"] == 2


def test_daily_loss_limit_locks_the_desk(config):
    state = evaluate_prop_state(
        config, equity=9_500, start_of_day_balance=10_000, peak_equity=10_000,
        trades=[_trade(-500)],
    )
    assert state["status"] == "LOCKED"
    assert state["primary_lock"] == LOCK_DAILY
    assert state["daily_buffer"] == 0.0
    assert state["available_risk"] == 0.0
    assert state["daily_used_pct"] == 100.0


def test_partial_daily_loss_caps_available_risk(config):
    state = evaluate_prop_state(
        config, equity=9_700, start_of_day_balance=10_000, peak_equity=10_000,
        trades=[_trade(-300)],
    )
    # Per-trade budget is 0.5% of *current* equity = 48.50, below the 200 buffer.
    assert state["daily_buffer"] == 200.0
    assert state["available_risk"] == pytest.approx(48.5)

    tight = evaluate_prop_state(
        config, equity=9_520, start_of_day_balance=10_000, peak_equity=10_000,
        trades=[_trade(-480)],
    )
    assert tight["daily_buffer"] == 20.0
    assert tight["available_risk"] == 20.0

    exhausted = evaluate_prop_state(
        config, equity=9_510, start_of_day_balance=10_000, peak_equity=10_000,
        trades=[_trade(-490)],
    )
    assert exhausted["daily_buffer"] == pytest.approx(10.0)
    assert exhausted["available_risk"] == pytest.approx(10.0)


def test_overall_drawdown_limit_locks(config):
    state = evaluate_prop_state(
        config, equity=8_900, start_of_day_balance=8_900, peak_equity=10_000,
        trades=[],
    )
    assert LOCK_DRAWDOWN in [lock["rule"] for lock in state["locks"]]
    assert state["available_risk"] == 0.0


def test_two_consecutive_losses_trigger_cooldown(config):
    state = evaluate_prop_state(
        config, equity=9_900, start_of_day_balance=10_000, peak_equity=10_000,
        trades=[_trade(-50), _trade(-50)],
    )
    assert state["consecutive_losses"] == 2
    assert LOCK_COOLDOWN in [lock["rule"] for lock in state["locks"]]
    assert state["cooldown_required"] is True
    assert state["available_risk"] == 0.0


def test_win_resets_consecutive_losses(config):
    state = evaluate_prop_state(
        config, equity=9_950, start_of_day_balance=10_000, peak_equity=10_000,
        trades=[_trade(-50), _trade(-50), _trade(80), _trade(-40)],
    )
    assert state["consecutive_losses"] == 1
    assert LOCK_COOLDOWN not in [lock["rule"] for lock in state["locks"]]


def test_session_trade_cap_locks(config):
    state = evaluate_prop_state(
        config, equity=10_050, start_of_day_balance=10_000, peak_equity=10_050,
        trades=[_trade(25), _trade(25)],
    )
    assert LOCK_TRADE_CAP in [lock["rule"] for lock in state["locks"]]
    assert state["trades_remaining"] == 0
    assert state["available_risk"] == 0.0


def test_open_risk_is_subtracted_from_available_budget(config):
    state = evaluate_prop_state(
        config, equity=10_000, start_of_day_balance=10_000, peak_equity=10_000,
        trades=[_trade(0, result="OPEN", risk=30)],
    )
    assert state["open_risk"] == 30.0
    assert state["available_risk"] == 20.0
    assert state["trades_taken"] == 0  # open trades are not counted as closed


# ---------------------------------------------------------------------------
# position sizing
# ---------------------------------------------------------------------------
def test_position_size_matches_risk_budget():
    sized = position_size(50.0, 20, 10.0)
    assert sized["lots"] == 0.25
    assert sized["risk"] == 50.0
    assert sized["per_pip"] == 2.5
    assert sized["within_min_lot"] is True


def test_position_size_respects_small_buffer():
    sized = position_size(20.0, 20, 10.0)
    assert sized["lots"] == 0.10
    assert sized["risk"] == 20.0


def test_position_size_rounds_down_never_up():
    sized = position_size(50.0, 27, 10.0)  # 0.1851... -> 0.18
    assert sized["lots"] == 0.18
    assert sized["risk"] <= 50.0


def test_position_size_gold_contract():
    sized = position_size(50.0, 150, 10.0)  # SL 15.00 in gold = 150 pipettes
    assert sized["lots"] == 0.03
    assert sized["risk"] == 45.0


def test_position_size_zero_when_locked_or_invalid():
    assert position_size(0.0, 20, 10.0)["lots"] == 0.0
    assert position_size(50.0, 0, 10.0)["lots"] == 0.0
    assert position_size(50.0, 20, 0)["lots"] == 0.0


def test_position_size_below_min_lot_is_flagged():
    sized = position_size(0.5, 200, 10.0)
    assert sized["lots"] == 0.0
    assert sized["within_min_lot"] is False


# ---------------------------------------------------------------------------
# correlated exposure

def _leg(symbol: str, direction: str, group: str, tradeable: bool = True) -> dict:
    return {
        "symbol": symbol,
        "direction": direction,
        "tradeable": tradeable,
        "correlation_group": group,
    }


def test_correlated_exposure_splits_a_same_direction_cluster():
    exposure = correlated_exposure(
        [
            _leg("EURUSD", "SHORT", "USD-FX"),
            _leg("GBPUSD", "SHORT", "USD-FX"),
            _leg("XAUUSD", "LONG", "METALS"),
        ]
    )
    assert exposure["conflict"] is True
    assert exposure["max_same_group"] == 2
    assert exposure["split_pct"] == 50.0
    cluster = exposure["exposures"][0]
    assert cluster["group"] == "USD-FX"
    assert cluster["symbols"] == ["EURUSD", "GBPUSD"]
    assert cluster["split_pct"] == 50.0
    assert "split" in cluster["guidance"].lower()


def test_correlated_exposure_ignores_opposing_and_untradeable_legs():
    exposure = correlated_exposure(
        [
            _leg("EURUSD", "SHORT", "USD-FX"),
            _leg("GBPUSD", "LONG", "USD-FX"),
            _leg("XAUUSD", "SHORT", "METALS", tradeable=False),
        ]
    )
    assert exposure["conflict"] is False
    assert exposure["exposures"] == []
    assert exposure["split_pct"] == 100.0


def test_correlated_exposure_is_empty_without_a_desk():
    exposure = correlated_exposure()
    assert exposure["conflict"] is False
    assert "no overlapping" in exposure["guidance"].lower()
