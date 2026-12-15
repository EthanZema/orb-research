"""Performance metrics. All deterministic, except the bootstrap, which uses a fixed seed."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .portfolio import AccountResult


def trade_table(res: AccountResult) -> pd.DataFrame:
    rows = []
    for f in res.fills:
        t = f.trade
        rows.append(dict(
            date=t.date, symbol=t.symbol, side="long" if t.direction > 0 else "short",
            variant=t.variant, entry_ts=t.entry_ts, entry_px=t.entry_px, stop=t.stop,
            exit_ts=t.exit_ts, exit_px=t.exit_px, exit_reason=t.exit_reason,
            shares=f.shares, notional=f.shares * t.entry_px, cost=f.cost,
            pnl=f.pnl, r_gross=t.r, r_net=f.pnl / (f.shares * t.planned_risk_ps),
            size_limit=f.limit,
        ))
    return pd.DataFrame(rows)


def bootstrap_ci(x: np.ndarray, n: int = 5000, seed: int = 7, alpha: float = 0.05) -> tuple[float, float]:
    if len(x) < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))


def summarize(tt: pd.DataFrame, equity: pd.Series | None = None) -> dict:
    if tt.empty:
        return {"trades": 0}
    r = tt["r_net"].to_numpy()
    wins, losses = tt.loc[tt.pnl > 0, "pnl"], tt.loc[tt.pnl <= 0, "pnl"]
    lo, hi = bootstrap_ci(r)
    out = {
        "trades": int(len(tt)),
        "win_rate": float((tt.pnl > 0).mean()),
        "avg_win_$": float(wins.mean()) if len(wins) else 0.0,
        "avg_loss_$": float(losses.mean()) if len(losses) else 0.0,
        "profit_factor": float(wins.sum() / -losses.sum()) if losses.sum() < 0 else float("inf"),
        "expectancy_R_net": float(r.mean()),
        "expectancy_R_95ci": (lo, hi),
        "total_pnl_$": float(tt.pnl.sum()),
        "total_costs_$": float(tt.cost.sum()),
        "pct_size_limited_by_buying_power": float((tt.size_limit == "buying_power").mean()),
    }
    if equity is not None and len(equity) > 1:
        ret = equity.pct_change().dropna()
        dd = equity / equity.cummax() - 1
        years = len(equity) / 252
        out.update({
            "start_equity_$": float(equity.iloc[0]),
            "end_equity_$": float(equity.iloc[-1]),
            "cagr": float((equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1) if years > 0 and equity.iloc[-1] > 0 else float("nan"),
            "sharpe": float(ret.mean() / ret.std() * np.sqrt(252)) if ret.std() > 0 else float("nan"),
            "max_drawdown": float(dd.min()),
        })
    return out


def breakdown(tt: pd.DataFrame, by: str) -> pd.DataFrame:
    if tt.empty:
        return pd.DataFrame()
    g = tt.groupby(by)
    return pd.DataFrame({
        "trades": g.size(),
        "win_rate": g.apply(lambda d: (d.pnl > 0).mean()),
        "expectancy_R_net": g["r_net"].mean(),
        "pnl_$": g["pnl"].sum(),
    })
