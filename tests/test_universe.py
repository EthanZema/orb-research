import numpy as np
import pandas as pd
import pytest

from orb.config import StrategyConfig
from orb.universe import add_rvol, daily_features, select

CFG = StrategyConfig(adv_lookback=3, atr_lookback=2, rvol_lookback=3, min_adv=100,
                     min_atr=0.1, min_open_price=1, min_rvol=1.0, top_n=2)


def daily(sym="A", n=5, vol=None, start="2024-01-02"):
    """SYNTHETIC daily bars."""
    dates = pd.bdate_range(start, periods=n)
    vol = vol or [100 * (i + 1) for i in range(n)]
    return pd.DataFrame(dict(symbol=sym, date=dates, open=10.0, high=11.0, low=9.0,
                             close=10.0, volume=vol))


def test_adv_uses_only_prior_sessions():
    f = daily_features(daily(), CFG)
    # day index 3: mean of volumes on days 0..2 = (100+200+300)/3
    assert f.iloc[3]["adv"] == pytest.approx(200)
    assert np.isnan(f.iloc[2]["adv"])


def test_today_bar_does_not_change_today_features():
    d1 = daily()
    d2 = d1.copy()
    d2.loc[4, ["high", "low", "volume"]] = [50.0, 1.0, 10**9]
    f1, f2 = daily_features(d1, CFG), daily_features(d2, CFG)
    for col in ("adv", "atr", "prev_close"):
        assert f1.iloc[4][col] == f2.iloc[4][col]


def test_atr_true_range_with_prev_close():
    d = daily(n=4)
    d.loc[2, ["high", "low", "close"]] = [20.0, 19.0, 19.5]  # gap up: TR = 20 - 10 = 10
    f = daily_features(d, CFG)
    # ATR on day 3 = mean(TR day1, TR day2) = mean(2, 10)
    assert f.iloc[3]["atr"] == pytest.approx(6.0)


def or_rows(sym, vols, opens_closes):
    dates = pd.bdate_range("2024-01-02", periods=len(vols))
    return pd.DataFrame(dict(symbol=sym, date=dates, or_open=[o for o, _ in opens_closes],
                             or_close=[c for _, c in opens_closes], or_high=11.0, or_low=9.0,
                             or_volume=vols))


def test_rvol_vs_prior_window():
    r = add_rvol(or_rows("A", [10, 20, 30, 120], [(10, 11)] * 4), CFG)
    assert r.iloc[3]["rvol"] == pytest.approx(120 / 20)


def test_select_ranks_then_filters_direction_and_doji():
    feats = pd.concat([daily_features(daily(s), CFG) for s in "ABC"])
    ors = pd.concat([
        or_rows("A", [10, 10, 10, 10, 90], [(10, 11)] * 5),   # rvol 9, long
        or_rows("B", [10, 10, 10, 10, 80], [(10, 9)] * 5),    # rvol 8, short
        or_rows("C", [10, 10, 10, 10, 70], [(10, 11)] * 5),   # rvol 7, long but rank 3
    ])
    rv = add_rvol(ors, CFG)
    last = rv["date"].max()
    sel = select(feats, rv[rv.date == last], CFG)
    assert list(sel.symbol) == ["A", "B"] and list(sel.direction) == [1, -1]
    long_only = select(feats, rv[rv.date == last], CFG.with_(allow_short=False))
    assert list(long_only.symbol) == ["A"]  # C is not promoted into the top 2

    doji = ors.copy()
    doji.loc[(doji.symbol == "A"), "or_close"] = 10
    sel2 = select(feats, add_rvol(doji, CFG).query("date == @last"), CFG)
    assert list(sel2.symbol) == ["B"]
