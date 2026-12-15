# Premarket Catalyst Trading Research Platform — Spec v2 (optimized)

**Status:** Revised specification. Supersedes v1 for sequencing, scope, and stack.
v1's principles, data-safety rules, and strategy baseline are kept.
**Execution policy:** No live brokerage orders. Live execution is out of scope
until separately approved, and only after the go/no-go gates in §8 are passed.

---

## 0. What changed from v1, and why

| v1 | v2 | Why |
|---|---|---|
| Build the platform (dashboard, scanner, signals, then backtesting in Phase 4) | **Research first**: test whether an edge exists, then build the platform around what works | Most retail intraday strategies show no edge after costs. Finding that out after building 13 modules wastes months. |
| 7 setups, long and short, all at once | **One setup (5-min ORB, long only) from start to finish**, then add others one at a time | One setup working end to end teaches more than seven half-built ones. Shorting small-cap gappers carries unlimited-loss, squeeze, and borrow risk, so it is deferred. |
| FastAPI + React + Postgres + Timescale + Redis + Celery + WebSockets + Docker | **Python + DuckDB/Parquet + pytest** for research; add FastAPI/React/Postgres only in Phase 4 | A solo first project needs few moving parts. Celery and Redis solve scaling problems you do not have yet. |
| "NO NEWS / NO TRADE" assumed | **Treated as a hypothesis to test**: catalyst vs. no-catalyst gappers | The spec says to measure the edge, not assume it, and this rule is the core claim. |
| Backtest integrity listed | Adds **LLM look-ahead leakage**, **delisted tickers**, **bar-resolution fill limits**, and **minimum sample sizes** | These are the most common ways this kind of backtest gives false results. |
| No phase exit criteria beyond "works" | **Go/no-go gates** with numeric thresholds you set before seeing results | This prevents moving the goalposts after the results are in. |

---

## 1. Mission (unchanged, narrowed)

Answer one question with evidence before building anything else:

> Do US stocks that gap >3% premarket on a verifiable catalyst offer a
> repeatable, positive-expectancy intraday setup **after realistic costs**,
> and does the catalyst actually matter?

Everything else (dashboard, watchlist, journal, alerts) helps you act on a yes,
so it comes after the yes.

---

## 2. Core principles (kept from v1, condensed)

- Correctness and data quality over polish. Deterministic math for prices, indicators, sizing, P&L. AI only for bounded tasks (news classification, explanation).
- Provider abstractions so vendors can be swapped.
- Screening thresholds and trading rules live in versioned config files. Every scan and backtest records its config hash and git commit.
- Keep apart: **verified facts**, **AI interpretation**, and **technical signals**.
- Never infer missing prices, volume, float, borrow, or news. Missing means `unknown`.
- Never present IEX-only volume as market volume, or delayed data as real-time.
- Never call a strategy profitable without out-of-sample evidence (see §8).
- Development fixtures are labelled as such and never mixed into research datasets.

---

## 3. Strategy baseline (kept: `original_video_baseline`)

*Corrected 2026-12-15 against the source video. The v1 "−35% to +35%" range
was a transcription error and has been removed.*

Source key: **[video]** = shown in the source video · **[provisional]** = our
assumption, not verified by the video.

| Criterion | Baseline | Source |
|---|---|---|
| Premarket change (`premarket_change` setting) | Outside −3% to +3% | [video] |
| Premarket gap (`premarket_gap` setting) | > 3% | [video], shown as a separate filter |
| Reference price for both | Previous regular-session close | **[provisional]**, see §3.0 |
| Average daily volume | > 1,000,000 shares, 10 completed sessions | [video] |
| Maximum % movement | None | [video] (no maximum specified) |
| News catalyst | Required | [video] |
| Catalyst grading | A+, A, B, C | [video] |
| No verifiable catalyst | NO NEWS / NO TRADE | [video] |

### 3.0 Provisional assumption A1: premarket gap vs. premarket change

- **What the video shows:** "premarket gap" and "premarket change" as two separate filters.
- **What it does not show:** whether they use different reference prices.
- **Provisional implementation:** both are computed as % change from the **previous regular-session close** to the premarket reference price (§3.1).
- **Kept separate:** they are two independently named settings, each with its own `reference`, `threshold`, and `enabled` fields, so either can be redefined later without touching the other:
  ```yaml
  premarket_change: { enabled: true, reference: prev_regular_close, outside_band_pct: [-3, 3] }
  premarket_gap:    { enabled: true, reference: prev_regular_close, min_pct: 3, direction: TBD }
  ```
- **Possible future alternative:** `premarket_change.reference: premarket_session_open` (first eligible trade at/after 04:00 ET), added as a separately named config, never as a silent change to the baseline.
- **Sub-question to confirm (A1a):** with both set to the previous close, a gap filter of `> +3%` applied together with the ±3% change filter would drop all gap-downs. Until confirmed, `premarket_gap.direction` defaults to `absolute` (|gap| > 3%), which keeps both directions. The alternative `up_only` exists as a named variant.
- Every scan stores the computed values of both settings and the config hash, so results can be recomputed if the definition changes.

Implementation notes:
- The universe includes **both gap-ups and gap-downs**. Every candidate stores `gap_direction` (`up`/`down`), and trading direction is decided later by the setup rules, not by the screen.
- Any upper cap on movement (e.g., excluding +100% runners) is an **experimental** filter, off in the baseline.
- ADV(100) and ADV(20) remain available as experimental variants for comparison.

### 3.1 Calculations (precise definitions)

- **Gap %** = `(premarket_ref_price − prev_regular_close) / prev_regular_close × 100`
  - `premarket_ref_price` default: last consolidated trade at or before the scan time (default 09:15 ET), from the **same feed** as `prev_regular_close`.
  - Record the scan timestamp, feed, and source field.
- **ADV(10)** = mean regular-session volume over the 10 completed sessions before the scan date. The current session is excluded. Lookback N is a config parameter (baseline 10). With only 10 sessions, a single earlier spike day can push a stock over 1M, so record `adv_max_day_share` (largest day ÷ sum) for later analysis.
- **Premarket volume** = sum of consolidated volume from 04:00 ET to scan time.
- **Intraday RVOL (experimental)** = cumulative volume at time *t* ÷ mean cumulative volume at the same *t* over the prior 20 sessions. Half-days are excluded from the lookback. Never compare a partial-day figure to a full-day average.
- **Price filter (new, experimental)**: price ≥ $2 by default. Sub-$2 stocks have spreads and halts that break most fill models.

### 3.2 Experimental filters

RVOL ≥ 2.0, premarket volume minimum, float, market cap, spread, market regime.
Each one is off by default, toggled individually, and recorded per run.
**Add them one at a time, only after the baseline has been measured.**

---

## 4. Data reality check (read before choosing providers)

Provider plans and prices change, so verify all of this against current docs before subscribing.

1. **Scanning needs consolidated (SIP) data.** IEX carries only a few percent of US volume and very little premarket volume. An IEX-only gap/volume scanner will miss stocks and misstate volume. Budget for a SIP feed before the live scanner phase.
2. **Backtesting may not need a paid live feed.** Alpaca has historically allowed free-tier access to *historical* SIP bars, with only the most recent ~15 minutes restricted. If that still holds, Phases 0–3 can run at no data cost. Verify this first.
3. **Survivorship bias is severe in small-cap gappers.** Many delist, reverse-split, or change tickers. The historical universe must include delisted symbols, built from each day's actual movers rather than today's ticker list.
4. **Historical news is the real bottleneck.** Free news APIs often keep only months of history, and timestamps can reflect ingestion rather than publication. SEC EDGAR (8-K and others) is free, primary-source, and has accurate acceptance timestamps. Use it as the backbone for historical catalysts.
5. **1-minute bars cannot tell you intrabar order.** If a 1-minute bar touches both stop and target, assume the stop hit first (conservative), or use trade-level data for those bars.

---

## 5. Catalyst intelligence (kept from v1, plus leakage controls)

Keep v1 §4 (categories, grades A+/A/B/C/NO_CATALYST, `catalyst_direction`,
required structured output, source verification, dedup, strict schema,
model/prompt versioning). Add:

- **LLM hindsight leakage:** a model may already "know" how a 2024 headline played out from its training data. For historical grading:
  - Give the model only the article text and timestamp. No ticker price history, no post-event information.
  - Prefer a model whose training cutoff is **before** the backtest period, or treat graded results as optimistic.
  - Spot-check: on a sample, compare grades with the company name and ticker hidden against grades with them visible. Large disagreement suggests leakage.
- **Point-in-time only:** a news item counts for a scan only if `published_at < scan_time`, and `retrieved_at` is logged.
- **Cache by `(event_id, model, prompt_version)`.** Never re-grade on every scan.
- **Human calibration set:** hand-grade about 50 events yourself before trusting AI grades. Report agreement.

---

## 6. Setups

### 6.1 Phase 2 scope: 5-minute ORB, long only

Every rule here is a config parameter with these defaults:

- Opening range = high and low of 09:30–09:35 ET regular-session bars.
- **Entry trigger:** first 1-minute bar that *closes* above OR-high, between 09:35 and 10:30 ET. Entry price = next bar's open plus slippage.
- **Volume confirmation (optional, off for baseline):** breakout bar volume ≥ 1.5× average of the OR bars.
- **Stop:** OR-low (alternatives to test later: OR midpoint, VWAP).
- **Target:** 2R. **Time exit:** flat by 11:00 ET or 15:55 ET (config).
- **One trade per symbol per day.** The setup expires if not triggered by 10:30 ET.
- **Reject** if stop distance < $0.05 or > 10% of price, or if computed R:R < 2.

### 6.2 Later setups (only after Phase 2 passes its gate)

15-min ORB, premarket-high breakout, VWAP pullback. Each must be specified to
the level of §6.1 **before** coding: entry, stop, target, expiry, rejection rules.

### 6.3 Short side (deferred)

Keep v1 §5.3 as the design target. Prerequisites before any work:
a borrow/locate data source, a modelled squeeze/halt risk, and a profitable long-side baseline to compare against.

### 6.4 Signal stages (kept from v1)

Screening candidate → catalyst-qualified → setup detected → trade-ready.
Each stage stores which conditions passed or failed, and why.

---

## 7. Risk and fill model

Keep v1 §6 parameters (0.5% risk/trade, 1% max, 2:1 min R:R, 2% daily loss, 3 trades/day) and position-sizing formulas. Add:

- **Slippage model (default):** entry and stop fills = trigger price ± max(1 tick, ½ × estimated spread, 0.05% of price). Run every backtest at 1× and 2× slippage and report both. A strategy that only works at 1× is fragile.
- **Gap-through stops:** if a bar opens beyond the stop, fill at that bar's open, not at the stop.
- **Commissions:** configurable, default $0, plus SEC/FINRA fees on sells.
- **Halts:** if a symbol is halted while in a position, mark the trade `halt_affected` and report these trades separately.

### 7.1 Account profile and compliance (new)

### Provisional assumption A2: broker and account configuration

**[provisional]**: chosen by the user on 2026-12-15, not verified against any
specific broker's terms. Every value is a setting in `configs/accounts/generic_cash_account.yaml`:

```yaml
broker: not_selected
account_type: cash
profile: generic_cash_account
starting_capital_usd: 2000        # upper bound; actual capital is < $2,000
margin: false
long_trading: allowed             # the only direction eligible for any future live phase
short_trading: paper_only         # simulated in a separate paper book; never live
compliance_rules: generic_us_cash # T+1, GFV, freeriding, wash-sale flags (below)
rules_verified_against_broker: false
```

- Until a broker is selected, the **generic U.S. cash-account** settlement and compliance checks below apply.
- `long_trading: allowed` describes what this account could do, not what the platform does: **live execution stays out of scope** (see header) until a separately approved phase.
- When a broker is selected, create a new profile (e.g., `<broker>_cash`) with its specific GFV/freeriding thresholds, fees, and restrictions, and set `rules_verified_against_broker: true` with the source and date. Do not edit the generic profile in place.
- Shorting generally requires margin approval and shares available to borrow, which this profile lacks. That is why short setups are paper-only.

**U.S. rules to model (user-supplied 2026-12-15; confirm per broker):**
| Rule | Model in platform |
|---|---|
| Settlement **T+1** | Track settled vs. unsettled cash per lot. Sale proceeds become settled the next business day (exchange calendar aware). |
| Good Faith Violation | Block (in simulation) or flag any sell of a position that was **bought with unsettled proceeds** before those proceeds settle. Count GFVs on a rolling window; the threshold and penalty come from the broker profile. |
| Freeriding | Flag buying and then selling without fully paying with settled funds. The restriction length comes from the broker profile. |
| Day trading in cash account | Permitted with fully settled cash. No PDT minimum applies to cash accounts. |
| PDT / intraday margin | FINRA's new intraday margin rules took effect **2026-06-04**, with broker transition through **2027-10-20**. Relevant only to margin accounts. Stored as broker-profile fields, not enforced until a margin profile exists. |
| Wash sales | Track realized losses and flag any buy of the same symbol within **30 days before or after** a loss sale. Mark the loss as potentially deferred and adjust cost basis in reports. Informational only, not tax advice. |

**Impact on the strategy, to be measured in backtests and paper trading:**
- **Settled cash is often the binding limit, not risk.** At $2,000 and 0.5% risk, each trade risks **$10**. A $0.20 stop gives 50 shares, but a $50 stock would then need $2,500, which exceeds the account. Sizing = `min(risk-based shares, floor(settled_cash / entry_price), max_position_value)`. Report how often each limit binds.
- **Capital reuse is limited.** After a round trip, proceeds are unsettled until T+1. With 3 trades/day, either split settled cash across slots or accept fewer trades. Backtests under this profile must simulate settled cash day by day.
- **Fixed costs matter more at this size.** Regulatory fees and per-share minimums take a larger share of a $10-risk trade. Report expectancy in $ after costs, not just in R.
- A backtest result that is positive in R but not executable under the cash profile is reported as such.

---

## 8. Research protocol and go/no-go gates

### 8.1 Data split (fix before running anything)

- **Development:** e.g. 2023-01 to 2024-06. Use it to build and debug.
- **Validation:** e.g. 2024-07 to 2025-06. Use it to pick parameters, a few times at most.
- **Holdout:** e.g. 2025-07 onward. **Run once**, at the end, with frozen config.

### 8.2 Required comparisons (each strategy, reported separately)

1. **Null baseline:** same universe, enter at 09:35 open, same stop/target/time exit. Does the *setup* add anything?
2. **Catalyst vs. no-catalyst** gappers, same setup. Does the *catalyst* add anything?
3. By catalyst grade, direction, gap bucket, RVOL bucket, time of day, market regime (SPY above/below its 20-day MA as a first proxy).

### 8.3 Metrics

Trades, win rate, avg win/loss, profit factor, expectancy in R and $, max drawdown,
avg holding time, results at 1× and 2× slippage, and a bootstrap 95% confidence
interval on expectancy.

### 8.4 Gates (write your numbers here before running; these are suggested defaults)

| Gate | Pass condition |
|---|---|
| Phase 2 → 3 | ≥ 200 dev+validation trades; expectancy > 0.10R at **2× slippage**; better than the null baseline |
| Phase 3 → 4 | Catalyst-qualified subset beats no-catalyst subset on validation data |
| Phase 4 → 5 | Holdout expectancy > 0, CI lower bound not far below 0; results reproducible from saved config + commit |
| Phase 5 → any live discussion | ≥ 60 trading days of forward paper trading, with results within the backtest's expected range |

**A failed gate is a valid result.** Record it, then stop or revise the hypothesis
(as a new named config). Do not tune until it passes.

---

## 9. Architecture (staged)

### 9.1 Phases 0–3: research stack

| Concern | Choice |
|---|---|
| Language | Python 3.12, `uv` for env/deps |
| Storage | Parquet files + DuckDB (bars, universe, news, results) |
| Calendar | `exchange_calendars` or `pandas_market_calendars` (holidays, half-days, DST) |
| Data | Alpaca historical bars (SIP if available), SEC EDGAR |
| Config | YAML files under `configs/`, validated with pydantic |
| Tests | pytest, with hand-computed fixtures for every formula |
| Output | Markdown/HTML report per backtest run + CSV of trades |

### 9.2 Phase 4+: platform stack (v1 stack, introduced only as needed)

FastAPI + Postgres for persistence and API; React + TypeScript + Vite + Lightweight
Charts for UI; a simple scheduler (APScheduler or cron) for morning scans.
Add Redis, Celery, or WebSockets **only** when a measured need appears.

### 9.3 Provider interfaces (kept from v1 §8.4)

`MarketDataProvider`, `NewsProvider`, `CompanyReferenceProvider`, with
normalized internal schemas carrying `provider`, `feed`, `fetched_at`, and raw payload references.

### 9.4 Time handling (kept)

UTC storage; `America/New_York` for sessions; `America/Chicago` for display;
calendar-driven session state, never weekday + clock time alone.

### 9.5 Repository layout (start small)

```text
premarket-research/
├── AGENTS.md              # short: rules from §2, §8, §11; points to this spec
├── README.md
├── .env.example
├── pyproject.toml
├── configs/
│   └── original_video_baseline.yaml
├── src/pcr/
│   ├── providers/         # alpaca.py, edgar.py, base.py
│   ├── calendar.py
│   ├── universe.py        # daily gapper universe incl. delisted
│   ├── metrics.py         # gap, ADV, RVOL
│   ├── setups/orb.py
│   ├── fills.py           # slippage & fill model
│   ├── account/           # broker profiles, settled-cash ledger, GFV/freeriding, wash sales
│   ├── backtest.py
│   ├── catalysts/         # Phase 3
│   └── report.py
├── data/                  # gitignored parquet cache
├── reports/               # generated run reports
└── tests/
```

---

## 10. Open questions (with suggested defaults so work isn't blocked)

| # | Question | Suggested default until answered |
|---|---|---|
| 1 | ~~−35%/+35% range~~ **Resolved [video]:** premarket change outside ±3%, no maximum. | — |
| 1a | Do "premarket gap" and "premarket change" use different reference prices? | **Provisional A1 (§3.0):** both from previous regular close, kept as separate settings. Alternative: change from 04:00 ET open. |
| 1b | Is "premarket gap > 3%" up-only or absolute? | **Provisional A1a:** absolute (keeps gap-downs). `up_only` available as a variant. |
| 2 | Which setups trade gap-downs? | Universe keeps both directions. Phase 2 trades long ORB on gap-ups. Gap-down long setups (e.g., reversal) are separate later experiments. Short setups are paper-only. |
| 2b | Which broker? | **Provisional A2 (§7.1):** `broker: not_selected`, `generic_cash_account`, cash, < $2,000, long allowed, short paper-only, generic U.S. cash rules. |
| 3 | Scan time | 09:15 ET (one fixed snapshot for backtests) |
| 4 | Historical SIP access on Alpaca free tier? | Verify in Phase 0, day 1 |
| 5 | News source for history | SEC EDGAR 8-K first; add Finnhub/Benzinga if their history covers the period |
| 6 | AI model for grading | Decide in Phase 3; prefer cutoff before the test period |
| 7 | Paper trading via Alpaca paper API or an internal simulator? | Internal simulator (guarantees no live orders); revisit in Phase 5 |
| 8 | Live SIP feed budget | Needed only from Phase 4 |

Never invent answers to strategy questions. Record each answer in `docs/decisions/`.

---

## 11. Roadmap

Each phase ends with a working, tested deliverable and a written report.

### Phase 0 — Foundation (≈1 week)
- Repo, `uv` env, pytest, `.env.example`, `AGENTS.md`.
- Alpaca historical-bars adapter with retries and rate limiting; parquet cache.
- Market calendar module.
- Verify feed entitlements (Q4) and write down the result.
**Accept:** `pytest` passes; can download and cache a year of 1-min bars for 5 symbols; calendar tests cover DST, holidays, and half-days.

### Phase 1 — Historical gapper universe + base rates (≈1–2 weeks)
- For each day in the study period, list all symbols meeting baseline gap/ADV/price filters at 09:15 ET, including later-delisted ones.
- Report counts per day and the distribution of open→close, open→11:00, and max adverse/favorable excursion. These are the **base rates**: what gappers do with no setup and no news.
**Accept:** gap/ADV unit tests with hand-computed fixtures; no incomplete sessions in ADV; universe spot-checked against 10 known historical gappers.

### Phase 2 — 5-min ORB long backtest (≈2 weeks)
- Setup detector per §6.1, fill model per §7, metrics per §8.3, report per run.
- Null-baseline comparison.
- Report results two ways: unconstrained (in R), and under the `generic_cash_account` profile (settled cash, position-value cap, $ after costs).
**Accept:** look-ahead tests (e.g., a detector given data only up to *t* gives the same signal as one given the full day); results reproducible from config + commit. **Gate 2→3.**

### Phase 3 — Catalyst layer (≈2–3 weeks)
- EDGAR adapter (8-K, timestamps), optional news provider, event dedup.
- LLM classification with strict schema, caching, versioning, leakage controls (§5).
- Human calibration set (~50 events).
- Catalyst vs. no-catalyst comparison. **Gate 3→4**, then a single holdout run.

### Phase 4 — Live morning scanner + minimal UI
- Daily scan at a configured time using a live SIP feed. Shows feed and coverage, data timestamps, stale flags, catalyst, and grade.
- FastAPI + simple React page (scanner table + chart with VWAP/OR/PM levels).

### Phase 5 — Forward paper trading
- Internal paper simulator using the same fill model; daily loss/trade limits enforced; journal links each trade to its signal and data.
- Runs under the `generic_cash_account` broker profile: settled-cash ledger (T+1), GFV/freeriding checks, wash-sale flags (§7.1).
- Long trades are simulated against the cash profile. Short setups run in a separate paper-only book.
- ≥ 60 trading days, then compare with backtest expectations.

### Phase 6 — Expansion (only for what passed)
Additional setups, short side (with borrow data), Massive adapter, full dashboard
(v1 §7), alerts, performance analytics UI.

---

## 12. Agent operating rules (kept from v1 §14, condensed)

- Work on the current phase only. Small, reviewable changes. Type hints. Validate all external responses.
- Bounded retries; respect rate limits and licensing; idempotent ingestion.
- Secrets only in env vars; never in the frontend; never logged.
- Never silently substitute mock data. Label fixtures.
- Explain every new dependency.
- After each task, report: what changed, files, tests added, tests **actually run** and their results, env vars needed, limitations, acceptance criteria met/remaining, next task.
- No live brokerage execution code paths exist in this repository.
