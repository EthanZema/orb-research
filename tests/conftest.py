"""Test fixtures. All prices here are SYNTHETIC test data, hand-built so the
expected answers can be worked out by hand. They're not market data and
never feed a research result."""

import pandas as pd
import pytest

from orb.config import StrategyConfig


@pytest.fixture
def cfg():
    return StrategyConfig(slippage_bps=0.0, commission_per_share=0.0)


def minute_bars(day: str, ohlc: list[tuple[float, float, float, float]], start="14:35") -> pd.DataFrame:
    """SYNTHETIC 1-min bars starting at `start` UTC (09:35 ET in winter)."""
    t0 = pd.Timestamp(f"{day} {start}", tz="UTC")
    return pd.DataFrame([
        dict(symbol="TEST", ts=t0 + pd.Timedelta(minutes=i), o=o, h=h, l=l, c=c, v=1000)
        for i, (o, h, l, c) in enumerate(ohlc)
    ])


@pytest.fixture
def mb():
    return minute_bars
