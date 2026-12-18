# Discovery summary

Closed 2026-12-15 after Phase 5. Plan: `DISCOVERY_PLAN.md`. Detailed results: `reports/`.

## Bottom line

**None of the 21 strategies tested survived.** Not one passed every baseline, robustness and luck check, so under
the plan committed before any trial ran there are **no finalists, no Phase 6 overlays, and no holdout run**. The
holdout (May 2024 – June 2026) is untouched and still available.

The plan named this outcome in advance as acceptable: on daily data, with realistic costs and an honest
adjustment for how many ideas were tried, none of these ideas did clearly better than holding the index.

- **Trials used:** 219 of the 650 budget.
- **Holdout runs:** 0 (`holdout_log.jsonl` has only engine-check and SPY-regime reads).
- **Data:** Alpaca SIP daily bars, split- and dividend-adjusted, 525 symbols, 2016-01 – 2026-06.
  - In-sample: 2016-01 – 2022-04.
  - Validation: 2022-04 – 2024-05.

## How strategies were judged

- **Sizing:** as the live bot. $2,000 per strategy, 15% of balance per position, no buy past the balance.
- **Costs:** 0.1% per fill; 0.3% on intraday stop fills (measured from 131 live stop fills); 0.3% on gap-day open
  entries. Gapped stops fill at the open.
- **Exits:** a fixed set, chosen from random-entry controls only before any strategy ran.
  - A: 10-trading-day time exit.
  - B: A plus a 1.5× ATR stop.
  - Rebalance and own-exit strategies kept their own exits.
- **To advance, a strategy had to:**
  - beat random entries with the same exits (95th percentile);
  - beat equal weight and SPY on Sharpe;
  - have 100+ trades;
  - be profitable in 60% of 6-month windows, in half its parameter combinations, and next to its best parameters;
  - make money in validation;
  - clear the **luck bar** (the expected best of that many random strategies);
  - stay profitable without its top 5 trades.
- **Eligibility:** unscreened stock-universe results were treated as upper bounds (survivorship and
  index-membership look-ahead) and couldn't be finalists. From Phase 3 on, stocks were screened to the day's top
  200 by dollar volume.

## Results

Best variant of each strategy. Per-trade return and Sharpe are in-sample / validation.

| Phase | Strategy | Status | Per trade | Sharpe | Verdict | Failed |
|---|---|---|---|---|---|---|
| 1 Momentum | Sector rotation | clean (ETFs) | +2.80% / +3.15% | 0.67 / 0.86 | needs work | Sharpe below EW and SPY |
| | Dual momentum | clean (ETFs) | +1.87% / +1.98% | 0.58 / 0.61 | needs work | Sharpe below EW and SPY |
| | 6-month momentum | upper bound | +12.3% / +17.0% | 1.38 / 1.55 | not eligible | (passes, but look-ahead driven) |
| | 12-1 momentum | upper bound | +12.1% / +39.6% | 1.01 / 1.64 | not eligible | Sharpe below EW |
| | Relative strength | upper bound | +13.4% / +21.2% | 1.06 / 1.43 | not eligible | loses money without top 5 |
| 2 Trend | Donchian | unscreened | +8.11% / −0.53% | 1.30 / −0.16 | needs work | validation, without top 5 |
| | SMA pullback | unscreened | +1.23% / +1.04% | 0.95 / 0.88 | needs work | Sharpe below EW |
| | Supertrend | unscreened | +4.52% / +4.26% | 0.97 / 0.88 | drop | random, EW, luck, without top 5 |
| | ADX trend | unscreened | +0.73% / −0.02% | 0.81 / −0.02 | drop | nearly everything |
| | 52-week high | unscreened | +0.93% / +0.20% | 0.86 / 0.18 | drop | random, EW, SPY, luck, without top 5 |
| 3 Breakout | **Inside day** | screened | +1.43% / +1.22% | 1.19 / 1.00 | needs work | **luck bar only** (+1.43% vs +1.49%) |
| | Squeeze | screened | +0.88% / +0.01% | 0.94 / 0.02 | needs work | luck, without top 5 |
| | Vol. contraction | screened | +0.70% / +0.36% | 0.82 / 0.34 | drop | random, EW, SPY, luck, without top 5 |
| | Volume surge | screened | +0.59% / +0.84% | 0.45 / 0.55 | drop | random, EW, SPY, luck, without top 5 |
| 4 Mean reversion (kill test) | Down 5 days | upper bound | +1.18% / +1.03% | 0.90 / 0.79 | not eligible | Sharpe below EW, luck |
| | Gap-down fade | upper bound | +1.04% / +0.96% | 0.90 / 0.78 | not eligible | Sharpe below EW, luck |
| | RSI(2) | upper bound | +0.91% / +0.13% | 0.93 / 0.16 | not eligible | random, EW, luck, without top 5 |
| | IBS | upper bound | +0.69% / +0.17% | 0.69 / 0.22 | not eligible | random, EW, SPY, luck, without top 5 |
| | Bollinger dip | upper bound | +0.50% / +0.65% | 0.46 / 0.72 | not eligible | random, EW, SPY, luck |
| 5 Gap | **Gap-and-hold** | screened | +1.01% / +0.72% | 0.88 / 0.46 | needs work | Sharpe below EW and SPY, without top 5 |
| | Gap continuation | screened | +0.45% / +2.24% | 0.25 / 1.20 | drop | random, EW, SPY, luck, without top 5 |

Benchmarks (in-sample Sharpe): SPY 0.89; equal weight 1.06 (full universe) or 0.91 (screened).

## The closest calls

- **Inside day** (Phase 3) passed every check except the luck bar, which it missed by 0.06% per trade. Its
  validation profit without the top 5 trades was only +$29.
- **Gap-and-hold** (Phase 5) was the only strategy to clear both random entry and the luck bar. But its Sharpe
  sat just under both benchmarks, and it lost money in validation without its top 5 trades.

Neither is a near-miss worth rescuing. The rule is that post-hoc checks may disqualify but never rescue, and
re-testing either with tweaks would spend trials chasing a known result.

## What we learned

- **The live bot's exits are the problem as much as its entries.** Under random entries, the 1.8% stop / 4% target
  bracket was the worst of 36 exit setups. It lost 0.17–0.21% per trade in both periods, and slippage ate about a
  quarter of gross profit. All 16 non-rebalance strategies had a higher in-sample Sharpe with the A/B exits than
  with the live bracket on the same entries.
- **Stops cost money on average.** Under random entries, adding any stop cut the edge by about 3–7% a year. A stop
  is insurance against single-stock blowups, not a source of return.
- **Stock-universe results are dominated by look-ahead.** Today's index members include stocks that joined only
  after huge run-ups (SMCI, APP, VRT, CVNA). Stock momentum looked spectacular until that was checked; most of its
  biggest winners would have failed a top-200 dollar-volume screen on the day they were bought.
- **Profits were concentrated.** For most strategies, a handful of trades produced most of the validation profit.
  Many lost money without their top 5.
- **The bar is holding the index.** Equal weight and SPY are hard to beat on a risk-adjusted basis once costs and
  the number of ideas tried are counted. Several strategies beat random entry and still fell short of that.
- **Where returns come from:** strategies that made money mostly made it overnight (close to open) and gave some
  back during the day.

## Bugs found along the way (all fixed)

- The live bot booked P&L at the price when a close was sent, not the fill. Balances overstated results by about
  $100 over 212 trades; fixed and backfilled.
- The screened equal-weight baseline went NaN during the screen's 60-day warm-up; fixed before Phase 3's report
  was finalized.
- The RSI function returned 0 instead of 100 when a window had no down moves. Fixed in the backtest. **The same bug
  is in the live bot's `compute_rsi`;** a separate task is proposed to fix it.

## Not tested

- Strategies that need an earnings calendar (post-earnings drift, pre-earnings run-up).
- Intraday-entry strategies like the live A1/D1. The daily engine can't replicate 15-minute entries, and a daily
  approximation matched only 15–29% of live trades.
- Short selling, options, other asset classes.

## If you pick this up again

- **The holdout is still clean.** Any new idea should go through the same process: a new plan edit committed
  first, trials counted against the remaining 431, then validation, and only a strategy that survives everything
  gets its single holdout run.
- **New trials raise the luck bar for everything.** The count continues from 219.
- **To reproduce:** `backtest/README.md`, plus `run_controls.py`, `exit_study.py` and `run_phase1.py` …
  `run_phase5.py`. Local state needed: `results/trials.sqlite` (the trial log) and `cache/` (re-downloadable).
