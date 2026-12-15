import pandas as pd
import pytest

from orb.config import GENERIC_CASH_ACCOUNT, PAPER_REPLICATION, StrategyConfig
from orb.data import sessions
from orb.portfolio import run_account
from orb.strategy import TradeResult

S = StrategyConfig(commission_per_share=0.0)
SESS = sessions("2024-01-02", "2024-01-05")


def trade(day, entry_min, exit_min, entry=10.0, exit=10.5, risk=0.1, direction=1, sym="T"):
    """SYNTHETIC trade outcome."""
    d = pd.Timestamp(day)
    t0 = pd.Timestamp(f"{day} 14:30", tz="UTC")
    return TradeResult(sym, d, direction, "orb", entry, entry - direction * risk,
                       t0 + pd.Timedelta(minutes=entry_min), entry,
                       t0 + pd.Timedelta(minutes=exit_min), exit, "close", risk)


def test_risk_sizing_floor():
    acct = PAPER_REPLICATION.with_(starting_equity=10_000, risk_pct=0.01, max_leverage=100)
    res = run_account([trade("2024-01-02", 5, 300, risk=0.3)], S, acct, SESS)
    assert res.fills[0].shares == 333  # floor(100 / 0.3)


def test_leverage_caps_size():
    acct = PAPER_REPLICATION.with_(starting_equity=10_000, risk_pct=0.01, max_leverage=1.0)
    res = run_account([trade("2024-01-02", 5, 300, risk=0.01)], S, acct, SESS)
    f = res.fills[0]
    assert f.shares == 1000 and f.limit == "buying_power"  # risk wants 10,000 shares


def test_cash_account_t_plus_1():
    acct = GENERIC_CASH_ACCOUNT.with_(starting_equity=2000, risk_pct=1.0, max_trades_per_day=None,
                                      max_daily_loss_pct=None)
    # Day 1: trade A uses all $2000. Trade B enters after A exits, but A's proceeds are unsettled.
    ts = [trade("2024-01-02", 5, 10, sym="A"), trade("2024-01-02", 20, 30, sym="B"),
          trade("2024-01-03", 5, 10, sym="C")]
    res = run_account(ts, S, acct, SESS)
    assert [f.trade.symbol for f in res.fills] == ["A", "C"]
    assert res.skipped[0][1] == "no_buying_power"
    assert res.fills[0].shares == 200 and res.fills[1].shares == 210  # 2100 settled on day 2
    assert res.gfv_count == 0


def test_cash_account_skips_shorts():
    res = run_account([trade("2024-01-02", 5, 10, direction=-1)], S, GENERIC_CASH_ACCOUNT, SESS)
    assert not res.fills and res.skipped[0][1] == "short_not_allowed_in_cash_account"


def test_daily_loss_limit_and_trade_cap():
    acct = PAPER_REPLICATION.with_(starting_equity=10_000, risk_pct=0.01, max_leverage=10,
                                   max_daily_loss_pct=0.01, max_trades_per_day=2)
    loser = trade("2024-01-02", 5, 10, exit=9.85, sym="L")        # -1.5R = -$150 = -1.5%
    later = trade("2024-01-02", 20, 30, sym="X")
    res = run_account([loser, later], S, acct, SESS)
    assert [f.trade.symbol for f in res.fills] == ["L"]
    assert res.skipped[0][1] == "daily_loss_limit"

    three = [trade("2024-01-03", i, 300, sym=f"S{i}") for i in (1, 2, 3)]
    res = run_account(three, S, acct.with_(max_daily_loss_pct=None), SESS)
    assert len(res.fills) == 2 and res.skipped[0][1] == "max_trades_per_day"


def test_commission_reduces_pnl():
    s = StrategyConfig(commission_per_share=0.01)
    acct = PAPER_REPLICATION.with_(starting_equity=10_000, risk_pct=0.01, max_leverage=100)
    f = run_account([trade("2024-01-02", 5, 300)], s, acct, SESS).fills[0]
    assert f.cost == pytest.approx(2 * 1000 * 0.01)
    assert f.pnl == pytest.approx(1000 * 0.5 - 20)


def test_same_bar_entry_and_stop_is_closed():
    """A trade stopped in its own entry bar has exit_ts == entry_ts. It must still close
    and return its cash. Regression test for a bug found on the first real-data run."""
    acct = GENERIC_CASH_ACCOUNT.with_(starting_equity=2000, risk_pct=0.005)
    t = trade("2024-01-02", 5, 5, exit=9.9)
    res = run_account([t, trade("2024-01-03", 5, 10, sym="B")], S, acct, SESS)
    assert [f.trade.symbol for f in res.fills] == ["T", "B"]
    assert res.equity.iloc[-1] > 1900
