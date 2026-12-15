"""Daily features and "stock in play" selection.

Look-ahead rule: on day D the decision is made at the end of the opening
range. It may use daily bars up to D-1, D's open, and D's opening-range bar.
Nothing else from D.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import StrategyConfig


def daily_features(daily: pd.DataFrame, cfg: StrategyConfig) -> pd.DataFrame:
    """Add prior-day ADV and ATR (both use only completed sessions before D)."""
    df = daily.sort_values(["symbol", "date"]).copy()
    g = df.groupby("symbol", sort=False)
    prev_close = g["close"].shift(1)
    tr = np.maximum.reduce([
        (df["high"] - df["low"]).to_numpy(),
        (df["high"] - prev_close).abs().to_numpy(),
        (df["low"] - prev_close).abs().to_numpy(),
    ])
    df["tr"] = tr
    # shift(1): today's volume / range are not known at 09:35
    df["adv"] = g["volume"].transform(
        lambda s: s.shift(1).rolling(cfg.adv_lookback, min_periods=cfg.adv_lookback).mean())
    df["atr"] = df.groupby("symbol", sort=False)["tr"].transform(
        lambda s: s.shift(1).rolling(cfg.atr_lookback, min_periods=cfg.atr_lookback).mean())
    df["prev_close"] = prev_close
    return df


def prescreen(feat: pd.DataFrame, cfg: StrategyConfig, loosen: float = 0.5) -> pd.DataFrame:
    """Loose liquidity screen (prior-day info only) used to limit OR-bar downloads.

    Deliberately looser than the real filters, so it cannot drop a stock the
    real filters would keep, apart from stocks whose open is far above the prior close.
    """
    m = (
        (feat["adv"] >= cfg.min_adv * loosen)
        & (feat["prev_close"] >= cfg.min_open_price * loosen)
        & (feat["atr"] >= cfg.min_atr * loosen)
    )
    return feat.loc[m, ["symbol", "date"]]


def add_rvol(or_bars: pd.DataFrame, cfg: StrategyConfig) -> pd.DataFrame:
    """RVOL = today's opening-range volume / mean of the same window over prior sessions.

    Prior sessions are the symbol's own previous rows. A session where the
    symbol had no opening-range bar is missing, not zero. We require at
    least 2/3 of the lookback to be present.
    """
    df = or_bars.sort_values(["symbol", "date"]).copy()
    minp = max(1, int(np.ceil(cfg.rvol_lookback * 2 / 3)))
    df["or_vol_avg"] = df.groupby("symbol", sort=False)["or_volume"].transform(
        lambda s: s.shift(1).rolling(cfg.rvol_lookback, min_periods=minp).mean())
    df["rvol"] = df["or_volume"] / df["or_vol_avg"]
    return df


def select(feat: pd.DataFrame, or_rv: pd.DataFrame, cfg: StrategyConfig) -> pd.DataFrame:
    """Apply the real filters and take the top-N by RVOL each day.

    Returns one row per (date, symbol) with direction +1 (long) / -1 (short).
    """
    x = or_rv.merge(feat[["symbol", "date", "open", "adv", "atr", "prev_close"]],
                    on=["symbol", "date"], how="inner")
    x = x[
        (x["open"] > cfg.min_open_price)
        & (x["adv"] >= cfg.min_adv)
        & (x["atr"] >= cfg.min_atr)
        & (x["rvol"] >= cfg.min_rvol)
        & x["rvol"].notna()
    ].copy()
    # Rank first, then drop by direction, so a long-only run trades the long
    # half of the same top-N rather than reaching further down the list.
    x = x.sort_values(["date", "rvol", "symbol"], ascending=[True, False, True])
    x["rank"] = x.groupby("date").cumcount() + 1
    x = x[x["rank"] <= cfg.top_n].copy()
    x["direction"] = np.sign(x["or_close"] - x["or_open"]).astype(int)
    x = x[x["direction"] != 0]  # doji opening range: no trade
    if not cfg.allow_long:
        x = x[x["direction"] < 0]
    if not cfg.allow_short:
        x = x[x["direction"] > 0]
    return x.reset_index(drop=True)
