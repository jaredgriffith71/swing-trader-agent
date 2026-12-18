# Family: validation

> **Format demo** — the family report run on the daily A1/D1 approximations (engine-validation family; not discovery trials, not on the leaderboard).

Generated 2026-12-15 14:37

| | |
|---|---|
| Strategies | 2 |
| Variants tried (this family) | 4 |
| Cumulative discovery trials | 135 of 650 (cap 24 per strategy) |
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

## 2. Baselines (in-sample, best variant)

Random baseline: random entries with the same exits, 50 seeds.

| Strategy | Per trade | Random 95th pct | vs random | Sharpe | Equal-weight Sharpe | vs EW | SPY Sharpe | vs SPY |
|---|---|---|---|---|---|---|---|---|
| A1_daily | +0.90% | +1.03% | **fail** | 0.95 | 1.06 | **fail** | 0.89 | pass |
| D1_daily | +0.99% | +1.35% | **fail** | 0.97 | 1.06 | **fail** | 0.89 | pass |

**Reference to beat — the live bot's 1.8% / 4% bracket** on the same entries (never a candidate, not a trial, not part of the verdict):

| Strategy | Best variant IS (per trade / Sharpe) | Live bracket IS | Live bracket validation | In-sample |
|---|---|---|---|---|
| A1_daily | +0.90% / 0.95 | -0.09% / -0.35 | -0.38% / -1.71 | beats it |
| D1_daily | +0.99% / 0.97 | -0.18% / -0.84 | -0.35% / -1.49 | beats it |

## 3. Best variant per strategy

Conservative costs (used for ranking). In brackets: 0.1%-stop / low-cost (0.03% fills, 0.15% intraday stops) — information only. Turnover = trades per year.

| Strategy | Params | Segment | Trades | Turnover | Avg hold (days) | Win % | Avg win / loss | Return | Max DD | Per trade |
|---|---|---|---|---|---|---|---|---|---|---|
| A1_daily | defaults, exit A | in-sample | 706 | 113 | 10.0 | 55.9% | +4.88% / -4.15% | +138.7% (+138.7% / +176.6%) | -23.9% | +0.90% (+0.90% / +1.04%) |
|  |  | validation | 257 | 122 | 9.9 | 47.5% | +5.21% / -5.17% | -13.4% (-13.4% / -8.6%) | -33.5% | -0.24% (-0.24% / -0.10%) |
| D1_daily | defaults, exit A | in-sample | 726 | 116 | 10.0 | 56.5% | +5.43% / -4.77% | +166.6% (+166.6% / +210.3%) | -23.8% | +0.99% (+0.99% / +1.13%) |
|  |  | validation | 246 | 117 | 9.9 | 51.2% | +5.97% / -4.91% | +22.3% (+22.3% / +28.7%) | -21.5% | +0.66% (+0.66% / +0.80%) |

## 4. Robustness (all variants: parameter combos x exit configs)

| Strategy | Param combos profitable | Best per trade | Median per trade | Neighbours' median | 6-mo windows profitable | Worst 6-mo window |
|---|---|---|---|---|---|---|
| A1_daily | 100% | +0.90% | +0.60% | — | 67% | -17.9% |
| D1_daily | 100% | +0.99% | +0.73% | — | 83% | -12.9% |

## 5. Concentration and regime (best variant, in-sample)

| Strategy | Profit from top 5 trades | Per trade, SPY > SMA200 (n) | Per trade, SPY < SMA200 (n) | Half-years profitable | Worst half-year | Longest losing streak | Longest underwater (days) |
|---|---|---|---|---|---|---|---|
| A1_daily | 26% | +0.95% (648) | +0.38% (58) | 9/12 | 2020H1 ($-396) | 9 | 323 |
| D1_daily | 34% | +0.86% (651) | +2.16% (75) | 10/12 | 2022H1 ($-818) | 11 | 139 |

## 6. Trade quality (best variant, in-sample)

| Strategy | Avg hold (days) | Turnover (trades/yr) | Exits: stop / target / signal / time | Stops that gapped | Slippage as % of gross profit |
|---|---|---|---|---|---|
| A1_daily | 10.0 | 113 | 0% / 0% / 0% / 100% | — | 7% |
| D1_daily | 10.0 | 116 | 0% / 0% / 0% / 99% | — | 6% |

## 7. Multiple-testing adjustment

Trials in this family: 4 (A/B strategies: each parameter combo counts twice; own-exit strategies: once). Cumulative discovery trials: 135. Luck bar = expected best in-sample per-trade return of that many random-baseline strategies (each strategy's own null distribution), and never below break-even.

| Strategy | Per trade | Luck bar | Verdict |
|---|---|---|---|
| A1_daily | +0.900% | +1.187% | indistinguishable from luck |
| D1_daily | +0.993% | +1.575% | indistinguishable from luck |

## 8. Verdicts

- **A1_daily: drop** — doesn't beat random entry; Sharpe below equal weight; loses money in validation; indistinguishable from luck; P&L negative without its top 5 trades.
- **D1_daily: drop** — doesn't beat random entry; Sharpe below equal weight; indistinguishable from luck.

## 9. Validity checks (can disqualify at review, never rescue)

Top 5 trades of each best variant, the P&L left without them, and how many of the top 5 were inside the top 200 stocks by trailing 60-day dollar volume on their signal day (a proxy for being a large, liquid index member at the time — stocks that only joined the indexes later usually fail it). ETF strategies show — for the screen.

| Strategy | Segment | Top 5 trades | Share of P&L | P&L without top 5 | Top 5 in DV top 200 (of those rankable) |
|---|---|---|---|---|---|
| A1_daily | in-sample | BKR +30%, CTRA +38%, CVX +24%, MRO +27%, AMD +40% | 26% | $2,040 over 701 | 2/3 |
|  | validation | NVDA +24%, PANW +23%, OXY +17%, SLB +16%, SNPS +20% | — | $-518 over 252 | 5/5 |
| D1_daily | in-sample | AMD +40%, NET +27%, TSLA +33%, TSLA +32%, CRWD +27% | 34% | $2,198 over 721 | 5/5 |
|  | validation | AFRM +36%, PLTR +27%, COIN +20%, NVDA +21%, COIN +22% | 93% | $30 over 241 | 5/5 |
