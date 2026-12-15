# Research notes: which edge to test first

Written 2026-12-15. These are working notes, not advice. Every claim from a
paper is the authors' own backtest, which nobody has verified here.

## What the evidence says before you start

- **Most day traders lose money.** Among Brazilians who day-traded mini index futures
  for at least 300 days (2013–2015), 97% lost money and about 1% earned more than
  the minimum wage (Chague, De-Losso & Giovannetti, "Day Trading for a Living?", 2019/2020).
- **Published edges shrink once they're published.** Across 97 predictors, returns fell
  by at least ~32% after publication (McLean & Pontiff, Journal of Finance, 2016).
  Expect any paper's numbers to come in lower when you trade them.
- **Some well-known effects have faded.** Post-earnings drift: Martineau
  ("Rest in Peace Post-Earnings Announcement Drift", Critical Finance Review 2022)
  finds it gone in large caps since about 2006. Later papers dispute that. The
  overnight-return effect in SPY looks weak or gone once spread and costs are
  counted (Alpha Architect replication, 2020).

## Candidates considered

| Idea | Evidence | Fit for a < $2k cash account | Verdict |
|---|---|---|---|
| **5-min opening range breakout on "stocks in play"** (Zarattini, Barbon & Aziz 2024, SSRN 4729284) | Authors report strong 2016–2023 results net of commissions; a QuantConnect replication also reported strong results; an independent replication on *index* CFDs found nothing after costs (a different market, not this test) | Same family as your gap/catalyst idea; long side works in a cash account; needs full-universe minute data, which free Alpaca historical data may cover | **Test first** |
| Intraday SPY momentum with a "noise area" (Zarattini, Aziz & Barbon 2024, "Beat the Market") | Authors report 19.6%/yr, Sharpe 1.33, 2007–2024, net of costs | One ETF, simple data. But it trades long and short and sizes to a volatility target with leverage | Runner-up: test the long-only version next |
| Intraday momentum, first half-hour predicts last half-hour (Gao, Han, Li & Zhou, JFE 2018) | Out-of-sample R² 1.2% on 1993–2013 | Small effect; costs matter | Folded into the runner-up |
| Overnight drift (buy close, sell open) | Mixed; weak once costs are counted | Settlement allows a round trip only every other day with full capital | Skip |
| Post-earnings drift | Disputed; possibly only in microcaps | Microcaps are costly to trade | Skip for now |
| Original gap + catalyst + AI grading | No direct published test found | Expensive to build and to backtest (historical news) | Revisit only if the ORB test shows something |

## Why the ORB "stocks in play" test comes first

1. It's the closest published, rule-based version of your idea. "Stock in play"
   (unusually high volume in the first 5 minutes) is a data-driven stand-in for
   "this stock has a catalyst", with no news feed or AI needed.
2. Every rule is mechanical, so it can be tested honestly.
3. It leads straight back to your original strategy: if it works, adding a
   catalyst filter becomes one more layer to test on top of it.

## Gaps between this test and the paper

- The paper could not be downloaded from this environment. Rules marked
  UNVERIFIED in `src/orb/config.py` (ATR filter, 10%-of-ATR stop, 1% risk,
  4x leverage cap, commission) come from summaries or memory.
- The paper's account used margin (≥ $25k) and traded shorts. The
  `generic_cash_account` run shows what's left in a < $2k cash account with
  long trades only.
- Fills here are deliberately pessimistic (see `strategy.py`).

## Pass/fail gates (set before seeing any results)

For the `generic_cash_account` long book, at 2x slippage:
- at least 200 trades in the development and validation periods combined;
- net expectancy > 0.10R, with the 95% bootstrap interval not mostly below 0;
- beats the "null" baseline (enter at 09:35 with no breakout needed);
- positive in most calendar years, not driven by one year.

Development: 2019–2022. Validation: 2023–2024. Holdout, run once: 2025-01 onward.

## Sources

- Zarattini, Barbon & Aziz (2024), A Profitable Day Trading Strategy For The U.S. Equity Market: https://ideas.repec.org/p/chf/rpseri/rp2498.html · summary: https://www.cxoadvisory.com/individual-investing/intraday-trading-of-overactive-stocks-via-opening-range-breakout/ · replication: https://www.quantconnect.com/research/18444/opening-range-breakout-for-stocks-in-play/p1 · critique: https://www.mql5.com/en/blogs/post/776235
- Zarattini, Aziz & Barbon (2024), Beat the Market: https://www.sfi.ch/de/publications/n-24-97-beat-the-market-an-effective-intraday-momentum-strategy-for-s-p500-etf-spy
- Gao, Han, Li & Zhou (2018), Market intraday momentum: https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414
- Chague, De-Losso & Giovannetti, Day Trading for a Living?: https://ideas.repec.org/p/spa/wpaper/2019wpecon47.html
- McLean & Pontiff (2016): https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:1:p:5-32
- Martineau (2022), Rest in Peace PEAD: https://ideas.repec.org/a/now/jnlcfr/104.00000122.html · rebuttals: https://anderson-review.ucla.edu/is-post-earnings-announcement-drift-a-thing-again
- Overnight returns, costs: https://alphaarchitect.com/2020/06/trading-costs-wipe-out-the-overnight-return-anomaly/
