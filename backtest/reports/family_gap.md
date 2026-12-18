# Family: gap

Generated 2026-12-15 14:43

| | |
|---|---|
| Strategies | 2 |
| Variants tried (this family) | 24 |
| Cumulative discovery trials | 219 of 650 (cap 24 per strategy) |
| In-sample | 2016-01-04 – 2022-04-13 |
| Validation | 2022-04-14 – 2024-05-20 |
| Holdout | 2024-05-21 – 2026-07-01: **locked** (0 runs on record) |

**Caveats**

- Data: Alpaca SIP daily bars (all US exchanges), split- and dividend-adjusted.
- Survivorship bias: the universe is today's S&P 500 / Nasdaq-100, so companies that dropped out (often after big declines) are missing. This flatters buying weakness — mean-reversion results most of all.
- Spin-offs and some mergers aren't adjusted in the data (e.g. APTV 2017, EQT 2018) and show up as fake gaps; trades holding through one are rare but their P&L is not trustworthy.
- Costs: 0.1% slippage per fill; 0.3% on stops hit during the day (measured from 131 live stop fills); gapped stops fill at the open. 0.1%-stop and low-cost (0.03% / 0.15%) runs are shown as information only.
- Exits: the locked set (exit_set.json) — A: 10-trading-day time exit; B: A plus a 1.5x ATR14 stop fixed at entry. Strategies' own signal exits are off under the set; rebalance-based strategies are exempt.
- Sizing matches the live bot: $2,000 per strategy, 15% of realized balance per position, no buy past the balance (about 6 positions).
- Gap-and-hold buys at the gap day's own open (same-day-open entry), using only that open and earlier data; its screen is as of the previous close. Those fills pay **0.3% slippage for ranking**; the 0.1% and low-cost brackets in section 3 include the 0.1% / 0.03% gap-open sensitivity, information only.
- Gap continuation buys at the next open after the gap day (ordinary 0.1% fill).
- Screened universe; status 'screened' (eligible, flagged). Gap fade was dropped from the plan (it duplicated Phase 4's gap-down fade).

## Survivorship status

| Strategy | Universe | Status |
|---|---|---|
| gap_and_hold | 515 symbols | **screened** — entries only from that day's top 200 by 60-day dollar volume; most index-membership look-ahead removed, not all; eligible, flagged |
| gap_continuation | 515 symbols | **screened** — entries only from that day's top 200 by 60-day dollar volume; most index-membership look-ahead removed, not all; eligible, flagged |

## 2. Baselines (in-sample, best variant)

Random baseline: random entries with the same exits, 50 seeds.

| Strategy | Per trade | Random 95th pct | vs random | Sharpe | Equal-weight Sharpe | vs EW | SPY Sharpe | vs SPY |
|---|---|---|---|---|---|---|---|---|
| gap_and_hold | +1.01% | +0.68% | pass | 0.88 | 0.91 | **fail** | 0.89 | **fail** |
| gap_continuation | +0.45% | +0.95% | **fail** | 0.25 | 0.91 | **fail** | 0.89 | **fail** |

**Reference to beat — the live bot's 1.8% / 4% bracket** on the same entries (never a candidate, not a trial, not part of the verdict):

| Strategy | Best variant IS (per trade / Sharpe) | Live bracket IS | Live bracket validation | In-sample |
|---|---|---|---|---|
| gap_and_hold | +1.01% / 0.88 | -0.51% / -2.39 | -0.68% / -4.21 | beats it |
| gap_continuation | +0.45% / 0.25 | -0.41% / -1.23 | -0.38% / -1.28 | beats it |

## 3. Best variant per strategy

Conservative costs (used for ranking). In brackets: 0.1%-stop / low-cost (0.03% fills, 0.15% intraday stops) — information only. Turnover = trades per year.

| Strategy | Params | Segment | Trades | Turnover | Avg hold (days) | Win % | Avg win / loss | Return | Max DD | Per trade |
|---|---|---|---|---|---|---|---|---|---|---|
| gap_and_hold | {"gap": 0.02, "trend": true}, exit A | in-sample | 756 | 121 | 10.0 | 52.2% | +6.91% / -5.44% | +180.6% (+251.6% / +311.9%) | -18.4% | +1.01% (+1.21% / +1.35%) |
|  |  | validation | 259 | 123 | 9.9 | 47.5% | +9.01% / -6.77% | +20.4% (+30.1% / +37.3%) | -27.6% | +0.72% (+0.93% / +1.07%) |
| gap_continuation | {"gap": 0.03, "close_location": 0.75}, exit A | in-sample | 467 | 74 | 10.0 | 52.7% | +7.10% / -6.94% | +21.9% (+21.9% / +34.5%) | -37.4% | +0.45% (+0.45% / +0.59%) |
|  |  | validation | 192 | 91 | 9.9 | 57.3% | +9.02% / -6.85% | +76.9% (+76.9% / +84.1%) | -19.3% | +2.24% (+2.24% / +2.38%) |

## 4. Robustness (all variants: parameter combos x exit configs)

| Strategy | Param combos profitable | Best per trade | Median per trade | Neighbours' median | 6-mo windows profitable | Worst 6-mo window |
|---|---|---|---|---|---|---|
| gap_and_hold | 75% | +1.01% | +0.19% | +0.22% | 79% | -10.0% |
| gap_continuation | 50% | +0.45% | -0.01% | +0.25% | 60% | -18.6% |

## 5. Concentration and regime (best variant, in-sample)

| Strategy | Profit from top 5 trades | Per trade, SPY > SMA200 (n) | Per trade, SPY < SMA200 (n) | Half-years profitable | Worst half-year | Longest losing streak | Longest underwater (days) |
|---|---|---|---|---|---|---|---|
| gap_and_hold | 43% | +0.61% (610) | +2.68% (146) | 8/13 | 2022H1 ($-406) | 11 | 171 |
| gap_continuation | 168% | +0.28% (360) | +1.03% (107) | 7/13 | 2022H1 ($-554) | 11 | 595 |

## 6. Trade quality (best variant, in-sample)

| Strategy | Avg hold (days) | Turnover (trades/yr) | Exits: stop / target / signal / time | Stops that gapped | Slippage as % of gross profit |
|---|---|---|---|---|---|
| gap_and_hold | 10.0 | 121 | 0% / 0% / 0% / 99% | — | 11% |
| gap_continuation | 10.0 | 74 | 0% / 0% / 0% / 100% | — | 5% |

## 7. Multiple-testing adjustment

Trials in this family: 24 (A/B strategies: each parameter combo counts twice; own-exit strategies: once). Cumulative discovery trials: 219. Luck bar = expected best in-sample per-trade return of that many random-baseline strategies (each strategy's own null distribution), and never below break-even.

| Strategy | Per trade | Luck bar | Verdict |
|---|---|---|---|
| gap_and_hold | +1.011% | +0.916% | survives |
| gap_continuation | +0.454% | +1.224% | indistinguishable from luck |

## 8. Verdicts

- **gap_and_hold: needs work** — Sharpe below equal weight; Sharpe below SPY; P&L negative without its top 5 trades.
- **gap_continuation: drop** — doesn't beat random entry; Sharpe below equal weight; Sharpe below SPY; indistinguishable from luck; P&L negative without its top 5 trades.

## 9. Validity checks (can disqualify at review, never rescue)

Top 5 trades of each best variant, the P&L left without them, and how many of the top 5 were inside the top 200 stocks by trailing 60-day dollar volume on their signal day (a proxy for being a large, liquid index member at the time — stocks that only joined the indexes later usually fail it). ETF strategies show — for the screen.

| Strategy | Segment | Top 5 trades | Share of P&L | P&L without top 5 | Top 5 in DV top 200 (of those rankable) |
|---|---|---|---|---|---|
| gap_and_hold | in-sample | NCLH +82%, MRNA +49%, TSLA +46%, TSLA +67%, MRNA +52% | 43% | $2,075 over 751 | 5/5 |
|  | validation | CVNA +77%, SMCI +44%, AFRM +47%, MU +26%, RIVN +34% | 159% | $-242 over 254 | 5/5 |
| gap_continuation | in-sample | MRNA +59%, MRNA +57%, TSLA +39%, SPG +32%, MDB +28% | 168% | $-297 over 462 | 5/5 |
|  | validation | CVNA +59%, COIN +55%, SMCI +45%, AFRM +32%, COIN +39% | 61% | $599 over 187 | 5/5 |

## 10. Overnight vs intraday (descriptive only)

Where each best variant's returns came from: the overnight part (prior close → open) and the intraday part (open → close), summed in log returns over every holding day of every trade. Not a strategy, not a trial, not used in any verdict.

| Strategy | Segment | Trades | Avg trade (log) | of which overnight | of which intraday | Trades with overnight gain | Trades with intraday gain |
|---|---|---|---|---|---|---|---|
| gap_and_hold | in-sample | 756 | +0.59% | +0.84% | -0.25% | 58% | 47% |
|  | validation | 259 | +0.14% | +0.61% | -0.47% | 54% | 44% |
| gap_continuation | in-sample | 467 | -0.11% | +0.58% | -0.68% | 56% | 49% |
|  | validation | 192 | +1.58% | +0.02% | +1.56% | 52% | 53% |
