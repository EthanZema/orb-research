"""Minimal Alpaca market-data client (historical bars and assets only).

Credentials: read from APCA_API_KEY_ID / APCA_API_SECRET_KEY if set.
Otherwise requests go out without auth headers, so a network proxy that
injects them can supply them. Keys are never logged.

This module never places orders. It only calls read-only data and asset
endpoints.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Iterable, Iterator

import pandas as pd
import requests

log = logging.getLogger(__name__)

DATA_URL = "https://data.alpaca.markets/v2"
ASSETS_URL = "https://paper-api.alpaca.markets/v2/assets"


class AlpacaError(RuntimeError):
    pass


def _rfc3339(x) -> str:
    """Alpaca requires explicit offsets. Naive input is treated as UTC."""
    t = pd.Timestamp(x)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class AlpacaClient:
    def __init__(self, feed: str = "sip", adjustment: str = "split",
                 session: requests.Session | None = None,
                 max_retries: int = 5, min_interval_s: float = 0.31):
        self.feed = feed
        self.adjustment = adjustment
        self.s = session or requests.Session()
        key, secret = os.getenv("APCA_API_KEY_ID"), os.getenv("APCA_API_SECRET_KEY")
        if key and secret:
            self.s.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        self.max_retries = max_retries
        self.min_interval_s = min_interval_s  # ~190 req/min, under the free-tier limit
        self._last = 0.0

    def _get(self, url: str, params: dict) -> dict | list:
        for attempt in range(self.max_retries):
            wait = self.min_interval_s - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                r = self.s.get(url, params=params, timeout=30)
            except requests.RequestException as e:
                log.warning("request error %s (attempt %d)", type(e).__name__, attempt + 1)
                time.sleep(min(2 ** attempt, 30))
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(min(2 ** attempt, 30))
                continue
            if r.status_code != 200:
                raise AlpacaError(f"HTTP {r.status_code} from {url.split('?')[0]}: {r.text[:300]}")
            return r.json()
        raise AlpacaError(f"gave up after {self.max_retries} attempts: {url}")

    def assets(self, status: str = "all") -> pd.DataFrame:
        """US equity assets, including inactive ones where Alpaca lists them."""
        data = self._get(ASSETS_URL, {"status": status, "asset_class": "us_equity"})
        df = pd.DataFrame(data)
        return df

    def bars(self, symbols: Iterable[str], timeframe: str, start: str | pd.Timestamp,
             end: str | pd.Timestamp) -> pd.DataFrame:
        """Bars for many symbols, all pages. Columns: symbol, ts (UTC), o,h,l,c,v,n,vw."""
        rows = list(self._iter_bars(list(symbols), timeframe, start, end))
        if not rows:
            return pd.DataFrame(columns=["symbol", "ts", "o", "h", "l", "c", "v"])
        df = pd.DataFrame(rows)
        df["ts"] = pd.to_datetime(df["t"], utc=True)
        df = df.drop(columns=["t"])
        for col in ("o", "h", "l", "c", "v"):
            if col not in df:
                raise AlpacaError(f"bar payload missing field {col!r}")
        return df

    def _iter_bars(self, symbols: list[str], timeframe: str, start, end) -> Iterator[dict]:
        params = {
            "symbols": ",".join(symbols),
            "timeframe": timeframe,
            "start": _rfc3339(start),
            "end": _rfc3339(end),
            "limit": 10000,
            "adjustment": self.adjustment,
            "feed": self.feed,
            "sort": "asc",
        }
        while True:
            payload = self._get(f"{DATA_URL}/stocks/bars", params)
            if not isinstance(payload, dict) or "bars" not in payload:
                raise AlpacaError("unexpected bars payload shape")
            for sym, bars in (payload.get("bars") or {}).items():
                for b in bars:
                    b = dict(b)
                    b["symbol"] = sym
                    yield b
            token = payload.get("next_page_token")
            if not token:
                return
            params["page_token"] = token
