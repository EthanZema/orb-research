"""End-to-end smoke test with a fake Alpaca client serving SYNTHETIC random-walk bars.

It checks that the pipeline runs and that its outputs stay consistent with
each other. It says nothing about whether the strategy works.
"""

import zlib

import numpy as np
import pandas as pd

from orb.backtest import run, write_report
from orb.config import GENERIC_CASH_ACCOUNT, RunConfig, StrategyConfig
from orb.data import DataStore, sessions, session_open_close

SYMS = [f"S{c}" for c in "ABCDEFGHIJ"]


class FakeClient:
    """Deterministic SYNTHETIC market: each symbol/day gets seeded 1-min bars."""

    def assets(self, status="all"):
        return pd.DataFrame({"symbol": SYMS, "exchange": "NASDAQ", "name": [f"{s} Corp" for s in SYMS]})

    def _minutes(self, sym, day):
        rng = np.random.default_rng(zlib.crc32(f"{sym}{day.date()}".encode()))
        o, c = session_open_close(day)
        ts = pd.date_range(o, c - pd.Timedelta(minutes=1), freq="1min")
        px = 20 * np.exp(np.cumsum(rng.normal(0, 0.002, len(ts))))
        vol = rng.integers(1_000, 20_000, len(ts)) * (5 if rng.random() < 0.2 else 1)
        return pd.DataFrame(dict(symbol=sym, ts=ts, o=px, h=px * 1.001, l=px * 0.999, c=px, v=vol))

    def bars(self, symbols, timeframe, start, end):
        start, end = pd.Timestamp(start), pd.Timestamp(end)
        start = start.tz_localize("UTC") if start.tzinfo is None else start
        end = end.tz_localize("UTC") if end.tzinfo is None else end
        days = sessions(start.tz_convert(None).date().isoformat(), end.tz_convert(None).date().isoformat())
        out = []
        for d in days:
            d = pd.Timestamp(d).tz_localize(None) if pd.Timestamp(d).tzinfo else pd.Timestamp(d)
            for s in symbols:
                m = self._minutes(s, d)
                if timeframe == "1Day":
                    out.append(dict(symbol=s, ts=session_open_close(d)[0], o=m.o.iloc[0], h=m.h.max(),
                                    l=m.l.min(), c=m.c.iloc[-1], v=m.v.sum()))
                elif timeframe.endswith("Min") and timeframe != "1Min":
                    k = int(timeframe[:-3])
                    g = m[(m.ts >= start) & (m.ts <= end)].head(k)
                    if len(g):
                        out.append(dict(symbol=s, ts=g.ts.iloc[0], o=g.o.iloc[0], h=g.h.max(),
                                        l=g.l.min(), c=g.c.iloc[-1], v=g.v.sum()))
                else:
                    out.extend(m[(m.ts >= start) & (m.ts <= end)].to_dict("records"))
        return pd.DataFrame(out)


def test_pipeline_runs_and_is_consistent(tmp_path):
    cfg = RunConfig(strategy=StrategyConfig(min_atr=0.05, min_adv=100_000, top_n=3),
                    account=GENERIC_CASH_ACCOUNT, start="2024-03-01", end="2024-03-29")
    out = run(cfg, DataStore(tmp_path / "data", FakeClient()))
    assert len(out.selections) > 0
    assert (out.selections.groupby("date").size() <= 3).all()
    # Stops are never better than planned: a stop-out loses at least 1R, net of slippage.
    for (v, m), ts in out.trades.items():
        for t in ts:
            if t.exit_reason.startswith("stop"):
                assert t.r <= -1 + 1e-9
    s = out.summaries["orb_slip1x_long_cash"]
    assert s.get("gfv_count", 0) == 0
    tt = out.tables["orb_slip1x_long_cash"]
    if len(tt):
        assert (tt.side == "long").all()
        assert tt.groupby("date").size().max() <= 3
    p = write_report(out, tmp_path / "reports")
    assert p.exists() and "Caveats" in p.read_text()

    # Re-running uses the cache and gives identical selections.
    out2 = run(cfg, DataStore(tmp_path / "data", FakeClient()))
    pd.testing.assert_frame_equal(out.selections, out2.selections)
