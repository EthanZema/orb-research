import pandas as pd
import pytest

from orb.strategy import simulate_trade

DAY = "2024-01-03"
OR_END = pd.Timestamp(f"{DAY} 14:35", tz="UTC")


def row(direction=1, or_high=10.0, or_low=9.5, atr=1.0):
    return pd.Series(dict(symbol="TEST", date=pd.Timestamp(DAY), direction=direction,
                          or_high=or_high, or_low=or_low, atr=atr))


def test_long_breakout_then_close_exit(cfg, mb):
    bars = mb(DAY, [(9.9, 9.95, 9.85, 9.9), (9.95, 10.2, 9.95, 10.1), (10.1, 10.6, 10.05, 10.5)])
    t = simulate_trade(row(), bars, cfg, OR_END)
    assert t.entry_px == 10.0 and t.stop == pytest.approx(9.9)
    assert t.exit_reason == "close" and t.exit_px == 10.5
    assert t.r == pytest.approx(5.0)  # +0.50 / 0.10 risk


def test_no_trigger_no_trade(cfg, mb):
    bars = mb(DAY, [(9.9, 9.95, 9.8, 9.9)] * 5)
    assert simulate_trade(row(), bars, cfg, OR_END) is None


def test_gap_through_entry_fills_at_open(cfg, mb):
    bars = mb(DAY, [(10.3, 10.4, 10.25, 10.35)])
    t = simulate_trade(row(), bars, cfg, OR_END)
    assert t.entry_px == 10.3  # not the 10.0 trigger


def test_entry_bar_touching_stop_counts_as_stopped(cfg, mb):
    # The bar trades through both 10.0 (entry) and 9.9 (stop): assume the worse order.
    bars = mb(DAY, [(9.95, 10.1, 9.85, 10.05), (10.05, 11, 10, 11)])
    t = simulate_trade(row(), bars, cfg, OR_END)
    assert t.exit_reason == "stop_entry_bar" and t.exit_px == pytest.approx(9.9)


def test_stop_gap_fills_at_open_not_stop(cfg, mb):
    bars = mb(DAY, [(9.95, 10.1, 9.95, 10.05), (9.7, 9.8, 9.6, 9.65)])
    t = simulate_trade(row(), bars, cfg, OR_END)
    assert t.exit_reason == "stop_gap" and t.exit_px == 9.7


def test_short_mirror(cfg, mb):
    bars = mb(DAY, [(9.55, 9.58, 9.45, 9.48), (9.48, 9.5, 9.0, 9.1)])
    t = simulate_trade(row(direction=-1), bars, cfg, OR_END)
    assert t.entry_px == 9.5 and t.stop == pytest.approx(9.6)
    assert t.exit_reason == "close" and t.pnl_ps == pytest.approx(0.4)


def test_slippage_is_always_adverse(cfg, mb):
    c = cfg.with_(slippage_bps=10)
    bars = mb(DAY, [(9.95, 10.2, 9.95, 10.1), (10.1, 10.6, 10.05, 10.5)])
    t = simulate_trade(row(), bars, c, OR_END)
    assert t.entry_px == pytest.approx(10.0 * 1.001)
    assert t.exit_px == pytest.approx(10.5 * 0.999)
    # Short with trigger 10.5: the first bar opens at 9.95, already below, so it fills at the open, minus slippage.
    ts = simulate_trade(row(direction=-1, or_low=10.5), bars, c, OR_END)
    assert ts.entry_px == pytest.approx(9.95 * 0.999)


def test_null_variant_enters_first_bar_open(cfg, mb):
    bars = mb(DAY, [(9.9, 9.95, 9.85, 9.9), (9.9, 10.0, 9.9, 10.0)])
    t = simulate_trade(row(), bars, cfg, OR_END, variant="null")
    assert t.entry_px == 9.9 and t.stop == pytest.approx(9.8) and t.exit_px == 10.0


def test_bars_before_or_end_are_ignored(cfg, mb):
    early = mb(DAY, [(9.0, 11.0, 9.0, 10.0)], start="14:30")
    bars = pd.concat([early, mb(DAY, [(9.9, 9.95, 9.85, 9.9)])])
    assert simulate_trade(row(), bars, cfg, OR_END) is None
