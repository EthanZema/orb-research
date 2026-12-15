"""Download pipeline with an on-disk Parquet cache (idempotent, resumable).

Stages:
 1. Daily bars for every US equity Alpaca lists (active and inactive).
 2. Opening-range bars (the 09:30 ET N-minute bar) for a loose liquidity
    pre-screen of symbols, every session. These are needed for RVOL history.
 3. 1-minute regular-session bars, only for the symbols selected each day.
"""

from __future__ import annotations

import logging
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd

from .alpaca import AlpacaClient

log = logging.getLogger(__name__)
ET = "America/New_York"
CAL = xcals.get_calendar("XNYS")

US_EXCHANGES = {"NYSE", "NASDAQ", "AMEX", "ARCA", "BATS"}
ETF_NAME_PATTERN = (r"\bETF\b|\bETN\b|\bFund\b|\bTrust\b.*\bShares\b|iShares|SPDR|ProShares|Direxion|"
                    r"Invesco QQQ|VanEck|WisdomTree|GraniteShares|\bLeveraged\b|\b[0-9]x\b")


def sessions(start: str, end: str) -> pd.DatetimeIndex:
    return CAL.sessions_in_range(pd.Timestamp(start), pd.Timestamp(end))


def session_open_close(day: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Regular-session open/close in UTC (handles DST and early closes)."""
    return CAL.session_open(day), CAL.session_close(day)


def to_daily(raw: pd.DataFrame) -> pd.DataFrame:
    """Normalize raw daily bars to: symbol, date, open, high, low, close, volume."""
    df = raw.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
    df["date"] = df["ts"].dt.tz_convert(ET).dt.normalize().dt.tz_localize(None)
    return df[["symbol", "date", "open", "high", "low", "close", "volume"]].sort_values(["symbol", "date"])


def _chunks(xs: list[str], n: int):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


class DataStore:
    def __init__(self, root: str | Path, client: AlpacaClient | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._client = client

    @property
    def client(self) -> AlpacaClient:
        if self._client is None:
            self._client = AlpacaClient()
        return self._client

    # ---- stage 0: symbols
    def universe_symbols(self) -> list[str]:
        p = self.root / "assets.parquet"
        if not p.exists():
            a = self.client.assets("all")
            a.to_parquet(p)
        a = pd.read_parquet(p)
        a = a[a["exchange"].isin(US_EXCHANGES)]
        # Plain tickers only: drops warrants, units, preferreds and other share classes with punctuation.
        a = a[a["symbol"].str.fullmatch(r"[A-Z]{1,5}")]
        # Heuristic ETF/fund exclusion by name (Alpaca has no ETF flag). Imperfect: logged as a caveat.
        fund = a["name"].fillna("").str.contains(ETF_NAME_PATTERN, case=False, regex=True)
        a = a[~fund]
        return sorted(a["symbol"].unique())

    # ---- stage 1: daily bars
    def daily(self, start: str, end: str, symbols: list[str] | None = None) -> pd.DataFrame:
        p = self.root / f"daily_{start}_{end}.parquet"
        if p.exists():
            return pd.read_parquet(p)
        symbols = symbols or self.universe_symbols()
        # Pad the start so lookback windows are full on the first test day.
        pad_start = (pd.Timestamp(start) - pd.Timedelta(days=60)).date().isoformat()
        parts = []
        for i, chunk in enumerate(_chunks(symbols, 200)):
            log.info("daily bars chunk %d (%d symbols)", i, len(chunk))
            raw = self.client.bars(chunk, "1Day", pad_start, end + "T23:59:59Z")
            if len(raw):
                parts.append(to_daily(raw))
        df = pd.concat(parts, ignore_index=True)
        df.to_parquet(p)
        return df

    # ---- stage 2: opening-range bars
    def or_bars(self, day: pd.Timestamp, symbols: list[str], or_minutes: int) -> pd.DataFrame:
        d = self.root / f"or{or_minutes}"
        d.mkdir(exist_ok=True)
        p = d / f"{day.date()}.parquet"
        if p.exists():
            return pd.read_parquet(p)
        open_utc, _ = session_open_close(day)
        end = open_utc + pd.Timedelta(minutes=or_minutes) - pd.Timedelta(seconds=1)
        parts = []
        for chunk in _chunks(symbols, 400):
            raw = self.client.bars(chunk, f"{or_minutes}Min", open_utc, end)
            if len(raw):
                parts.append(raw)
        if parts:
            raw = pd.concat(parts, ignore_index=True)
            raw = raw[raw["ts"] == open_utc]  # only the bar that starts at the open
            df = raw.rename(columns={"o": "or_open", "h": "or_high", "l": "or_low",
                                     "c": "or_close", "v": "or_volume"})
            df = df[["symbol", "or_open", "or_high", "or_low", "or_close", "or_volume"]].copy()
        else:
            df = pd.DataFrame(columns=["symbol", "or_open", "or_high", "or_low", "or_close", "or_volume"])
        df["date"] = day.tz_localize(None) if day.tzinfo else day
        df.to_parquet(p)
        return df

    # ---- stage 3: minute bars for selected symbols
    def minute_bars(self, day: pd.Timestamp, symbols: list[str]) -> pd.DataFrame:
        d = self.root / "minute"
        d.mkdir(exist_ok=True)
        p = d / f"{day.date()}.parquet"
        cached = pd.read_parquet(p) if p.exists() else None
        have = set(cached["symbol"].unique()) if cached is not None and len(cached) else set()
        need = sorted(set(symbols) - have)
        if need:
            open_utc, close_utc = session_open_close(day)
            raw = self.client.bars(need, "1Min", open_utc, close_utc - pd.Timedelta(seconds=1))
            if cached is not None:
                raw = pd.concat([cached, raw], ignore_index=True)
            raw.to_parquet(p)
            cached = raw
        if cached is None or not len(cached):
            return pd.DataFrame(columns=["symbol", "ts", "o", "h", "l", "c", "v"])
        return cached[cached["symbol"].isin(symbols)]
