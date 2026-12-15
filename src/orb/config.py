"""Strategy and account configuration.

Every run stores the full config (and its hash) next to its results, so a
result can always be traced back to the exact rules that produced it.

Values tagged UNVERIFIED come from secondary summaries of, or memory of,
Zarattini, Barbon & Aziz (2024), "A Profitable Day Trading Strategy For The
U.S. Equity Market" (SSRN 4729284). The paper itself could not be fetched
from this environment. Check them against the paper before trusting a
"replication" label.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path


@dataclass(frozen=True)
class StrategyConfig:
    name: str = "orb5_stocks_in_play"
    # Opening range
    or_minutes: int = 5
    # Universe filters (decision time = end of opening range)
    min_open_price: float = 5.0          # secondary summaries: open > $5
    min_adv: float = 1_000_000           # secondary summaries: ADV(14) >= 1M
    adv_lookback: int = 14
    min_atr: float = 0.50                # UNVERIFIED
    atr_lookback: int = 14
    # "Stock in play": opening-range volume vs. the same window on prior days
    rvol_lookback: int = 14
    min_rvol: float = 1.0                # secondary summaries: RVOL >= 100%
    top_n: int = 20                      # secondary summaries: top 20 by RVOL
    # Trade rules
    stop_atr_frac: float = 0.10          # UNVERIFIED: stop = 10% of ATR(14)
    allow_long: bool = True
    allow_short: bool = True
    # Costs. Slippage is applied against you on every fill.
    slippage_bps: float = 5.0
    commission_per_share: float = 0.0035  # UNVERIFIED
    sec_fee_rate: float = 0.0             # set from the SEC's current published rate
    taf_per_share: float = 0.0            # set from FINRA's current published rate
    # Data
    feed: str = "sip"
    adjustment: str = "split"

    def with_(self, **kw) -> "StrategyConfig":
        return replace(self, **kw)


@dataclass(frozen=True)
class AccountConfig:
    name: str = "paper_replication"
    starting_equity: float = 25_000.0
    risk_pct: float = 0.01               # UNVERIFIED: 1% of equity per trade
    max_leverage: float = 4.0            # UNVERIFIED
    cash_account: bool = False
    # In a cash account, short trades are tracked in a separate paper-only book.
    shorts_paper_only: bool = False
    settlement_days: int = 1             # T+1
    max_trades_per_day: int | None = None
    max_daily_loss_pct: float | None = None

    def with_(self, **kw) -> "AccountConfig":
        return replace(self, **kw)


PAPER_REPLICATION = AccountConfig()

# Provisional assumption A2 (spec §7.1): broker not selected, cash, < $2,000,
# long only with settled cash, shorts paper-only.
GENERIC_CASH_ACCOUNT = AccountConfig(
    name="generic_cash_account",
    starting_equity=2_000.0,
    risk_pct=0.005,
    max_leverage=1.0,
    cash_account=True,
    shorts_paper_only=True,
    max_trades_per_day=3,
    max_daily_loss_pct=0.02,
)


@dataclass(frozen=True)
class RunConfig:
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    account: AccountConfig = field(default_factory=lambda: PAPER_REPLICATION)
    start: str = "2023-01-01"
    end: str = "2024-12-31"

    def to_dict(self) -> dict:
        return asdict(self)

    def hash(self) -> str:
        blob = json.dumps(self.to_dict(), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:12]

    @classmethod
    def from_file(cls, path: str | Path) -> "RunConfig":
        d = json.loads(Path(path).read_text())
        return cls(
            strategy=StrategyConfig(**d.get("strategy", {})),
            account=AccountConfig(**d.get("account", {})),
            start=d.get("start", cls.start),
            end=d.get("end", cls.end),
        )
