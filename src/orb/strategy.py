"""Opening-range breakout trade simulation on 1-minute bars.

Fill model (conservative by design):
- Entry is a stop order at the opening-range high (long) or low (short).
  Fill = trigger, or the bar's open if price gapped through it, then
  slippage against you.
- Stop loss: if a bar opens beyond the stop, fill at that open (gap through).
  Otherwise fill at the stop. Slippage against you either way.
- The entry bar: 1-minute bars don't show whether the low came before or
  after the high. If the entry bar also touches the stop, we assume the
  stop was hit.
- Otherwise the position closes at the last regular-session bar's close.
- One trade per symbol per day. If the trigger never trades, there is no trade.

Long and short share this code path because the paper's rules are
symmetric. The short side is research only (see AccountConfig.shorts_paper_only).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .config import StrategyConfig


@dataclass
class TradeResult:
    symbol: str
    date: pd.Timestamp
    direction: int
    variant: str
    trigger: float
    stop: float
    entry_ts: pd.Timestamp
    entry_px: float
    exit_ts: pd.Timestamp
    exit_px: float
    exit_reason: str
    planned_risk_ps: float

    @property
    def pnl_ps(self) -> float:
        return self.direction * (self.exit_px - self.entry_px)

    @property
    def r(self) -> float:
        return self.pnl_ps / self.planned_risk_ps


def _adverse(px: float, direction: int, slip: float, entering: bool) -> float:
    """Apply slippage against the trader. Buying costs more, selling gets less."""
    buying = (direction > 0) == entering
    return px * (1 + slip) if buying else px * (1 - slip)


def simulate_trade(row: pd.Series, bars: pd.DataFrame, cfg: StrategyConfig,
                   or_end_utc: pd.Timestamp, slippage_mult: float = 1.0,
                   variant: str = "orb") -> TradeResult | None:
    """Simulate one (symbol, day).

    row: needs direction, or_high, or_low, atr, symbol, date.
    bars: that symbol's 1-min regular-session bars for the day (ts UTC, o/h/l/c).
    variant: "orb" = breakout stop entry; "null" = enter at the first bar's
             open after the opening range in the same direction (baseline).
    """
    d = int(row["direction"])
    slip = cfg.slippage_bps / 1e4 * slippage_mult
    b = bars[bars["ts"] >= or_end_utc].sort_values("ts")
    if b.empty:
        return None
    risk_ps = cfg.stop_atr_frac * float(row["atr"])
    if not risk_ps > 0:
        return None

    entry_i = None
    if variant == "orb":
        trigger = float(row["or_high"] if d > 0 else row["or_low"])
        for i, bar in enumerate(b.itertuples(index=False)):
            if (d > 0 and bar.h >= trigger) or (d < 0 and bar.l <= trigger):
                raw = max(trigger, bar.o) if d > 0 else min(trigger, bar.o)
                entry_i, entry_raw = i, raw
                break
        if entry_i is None:
            return None
    elif variant == "null":
        first = b.iloc[0]
        trigger = float(first["o"])
        entry_i, entry_raw = 0, trigger
    else:
        raise ValueError(variant)

    stop = trigger - d * risk_ps
    entry_px = _adverse(entry_raw, d, slip, entering=True)
    rows = list(b.itertuples(index=False))

    for j in range(entry_i, len(rows)):
        bar = rows[j]
        if j > entry_i:
            gapped = (d > 0 and bar.o <= stop) or (d < 0 and bar.o >= stop)
            if gapped:
                return TradeResult(row["symbol"], row["date"], d, variant, trigger, stop,
                                   rows[entry_i].ts, entry_px, bar.ts,
                                   _adverse(bar.o, d, slip, entering=False), "stop_gap", risk_ps)
        hit = (d > 0 and bar.l <= stop) or (d < 0 and bar.h >= stop)
        if hit:
            return TradeResult(row["symbol"], row["date"], d, variant, trigger, stop,
                               rows[entry_i].ts, entry_px, bar.ts,
                               _adverse(stop, d, slip, entering=False),
                               "stop_entry_bar" if j == entry_i else "stop", risk_ps)
    last = rows[-1]
    return TradeResult(row["symbol"], row["date"], d, variant, trigger, stop,
                       rows[entry_i].ts, entry_px, last.ts,
                       _adverse(last.c, d, slip, entering=False), "close", risk_ps)
