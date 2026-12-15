# orb-research

Backtest of a 5-minute opening range breakout on "stocks in play", tested for a
small cash account. **Research only: this code can't place orders.**

See `RESEARCH.md` for why this strategy was chosen and the pass/fail gates.

## Setup

```bash
uv sync
uv run pytest            # unit + pipeline tests (synthetic data only)
```

Alpaca credentials (a free account works for historical data). Either set
environment variables `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY`, or save them as
network secrets for `data.alpaca.markets` and `paper-api.alpaca.markets`, using the
headers `APCA-API-KEY-ID` and `APCA-API-SECRET-KEY`.

```bash
uv run orb check                      # which data feed can this account read?
uv run orb check --feed iex           # fallback if SIP is refused
uv run orb backtest --start 2019-01-01 --end 2022-12-31 --account generic_cash_account
uv run orb backtest --start 2019-01-01 --end 2022-12-31 --account paper_replication
uv run orb backtest ... --set top_n=10 --set stop_atr_frac=0.2   # one change at a time
```

Each run writes `reports/<account>_<start>_<end>_<confighash>/` containing
`report.md`, `config.json` and per-book trade CSVs.

## Layout

- `src/orb/config.py`: strategy and account settings (UNVERIFIED tags = check against the paper)
- `src/orb/alpaca.py`: read-only historical data client with retries and rate limiting
- `src/orb/data.py`: cached downloads; exchange calendar (DST, holidays, half-days)
- `src/orb/universe.py`: ADV/ATR/RVOL from prior sessions only; top-N selection
- `src/orb/strategy.py`: trade simulation with a conservative fill model
- `src/orb/portfolio.py`: sizing, leverage cap, T+1 settled-cash ledger, daily limits
- `src/orb/metrics.py`, `backtest.py`, `cli.py`
