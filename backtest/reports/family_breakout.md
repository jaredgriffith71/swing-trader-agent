# Family: breakout

Generated 2026-11-17 22:51

| | |
|---|---|
| Strategies | 4 |
| Variants tried (this family) | 48 |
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
- Screened universe: a stock can only be entered on a day it's in the top 200 of the 515 by trailing 60-day SIP dollar volume (as of that close). The random-entry null draws from the same pool each day and the equal-weight baseline holds that month's screened stocks — so 'Equal-weight Sharpe' below is the screened equal weight, not the full-universe one used in Phases 1-2.
- Status 'screened': most index-membership look-ahead removed, not all (heavily traded stocks that joined an index later still pass). Eligible as finalists, flagged.
- All four use the locked A/B exit set; entries are one-day events.

## Survivorship status

| Strategy | Universe | Status |
|---|---|---|
| vol_contraction | 515 symbols | **screened** — entries only from that day's top 200 by 60-day dollar volume; most index-membership look-ahead removed, not all; eligible, flagged |
| inside_day | 515 symbols | **screened** — entries only from that day's top 200 by 60-day dollar volume; most index-membership look-ahead removed, not all; eligible, flagged |
| squeeze | 515 symbols | **screened** — entries only from that day's top 200 by 60-day dollar volume; most index-membership look-ahead removed, not all; eligible, flagged |
| volume_surge | 515 symbols | **screened** — entries only from that day's top 200 by 60-day dollar volume; most index-membership look-ahead removed, not all; eligible, flagged |

## 2. Baselines (in-sample, best variant)

Random baseline: random entries with the same exits, 50 seeds.

| Strategy | Per trade | Random 95th pct | vs random | Sharpe | Equal-weight Sharpe | vs EW | SPY Sharpe | vs SPY |
|---|---|---|---|---|---|---|---|---|
| vol_contraction | +0.70% | +0.91% | **fail** | 0.82 | 0.91 | **fail** | 0.89 | **fail** |
| inside_day | +1.43% | +1.14% | pass | 1.19 | 0.91 | pass | 0.89 | pass |
| squeeze | +0.88% | +0.83% | pass | 0.94 | 0.91 | pass | 0.89 | pass |
| volume_surge | +0.59% | +0.93% | **fail** | 0.45 | 0.91 | **fail** | 0.89 | **fail** |

**Reference to beat — the live bot's 1.8% / 4% bracket** on the same entries (never a candidate, not a trial, not part of the verdict):

| Strategy | Best variant IS (per trade / Sharpe) | Live bracket IS | Live bracket validation | In-sample |
|---|---|---|---|---|
| vol_contraction | +0.70% / 0.82 | +0.12% / 0.34 | -0.23% / -0.81 | beats it |
| inside_day | +1.43% / 1.19 | +0.14% / 0.32 | +0.11% / 0.22 | beats it |
| squeeze | +0.88% / 0.94 | -0.20% / -0.84 | -0.19% / -0.79 | beats it |
| volume_surge | +0.59% / 0.45 | -0.35% / -1.54 | -0.19% / -0.88 | beats it |

## 3. Best variant per strategy

Conservative costs (used for ranking). In brackets: 0.1%-stop / low-cost (0.03% fills, 0.15% intraday stops) — information only. Turnover = trades per year.

| Strategy | Params | Segment | Trades | Turnover | Avg hold (days) | Win % | Avg win / loss | Return | Max DD | Per trade |
|---|---|---|---|---|---|---|---|---|---|---|
| vol_contraction | {"lookback": 120, "quantile": 0.1}, exit A | in-sample | 537 | 86 | 10.0 | 56.8% | +4.29% / -4.00% | +69.1% (+69.1% / +89.3%) | -15.8% | +0.70% (+0.70% / +0.85%) |
|  |  | validation | 222 | 106 | 9.8 | 54.5% | +5.02% / -5.22% | +9.2% (+9.2% / +14.4%) | -26.8% | +0.36% (+0.36% / +0.50%) |
| inside_day | {"trend_sma": 0, "inside_days": 2}, exit A | in-sample | 321 | 51 | 10.0 | 58.6% | +5.29% / -4.03% | +91.5% (+91.5% / +104.9%) | -22.3% | +1.43% (+1.43% / +1.57%) |
|  |  | validation | 100 | 48 | 9.9 | 58.0% | +5.55% / -4.76% | +19.1% (+19.1% / +21.6%) | -6.0% | +1.22% (+1.22% / +1.36%) |
| squeeze | {"kc_mult": 2.0, "min_days": 5}, exit A | in-sample | 761 | 121 | 10.0 | 56.6% | +5.01% / -4.51% | +151.8% (+151.8% / +195.2%) | -25.5% | +0.88% (+0.88% / +1.02%) |
|  |  | validation | 256 | 122 | 9.9 | 50.4% | +5.73% / -5.79% | -3.5% (-3.5% / +0.8%) | -24.6% | +0.01% (+0.01% / +0.13%) |
| volume_surge | {"vol_mult": 2, "min_up": 0.04}, exit A | in-sample | 657 | 105 | 10.0 | 54.9% | +6.11% / -6.14% | +57.6% (+57.6% / +80.9%) | -34.7% | +0.59% (+0.59% / +0.73%) |
|  |  | validation | 225 | 107 | 9.9 | 53.3% | +7.12% / -6.33% | +25.2% (+25.2% / +31.3%) | -30.9% | +0.84% (+0.84% / +0.98%) |

## 4. Robustness (all variants: parameter combos x exit configs)

| Strategy | Param combos profitable | Best per trade | Median per trade | Neighbours' median | 6-mo windows profitable | Worst 6-mo window |
|---|---|---|---|---|---|---|
| vol_contraction | 100% | +0.70% | +0.51% | +0.61% | 76% | -8.5% |
| inside_day | 83% | +1.43% | +0.65% | +0.86% | 74% | -11.9% |
| squeeze | 100% | +0.88% | +0.22% | +0.58% | 79% | -17.8% |
| volume_surge | 50% | +0.59% | -0.03% | +0.09% | 67% | -15.9% |

## 5. Concentration and regime (best variant, in-sample)

| Strategy | Profit from top 5 trades | Per trade, SPY > SMA200 (n) | Per trade, SPY < SMA200 (n) | Half-years profitable | Worst half-year | Longest losing streak | Longest underwater (days) |
|---|---|---|---|---|---|---|---|
| vol_contraction | 46% | +0.71% (499) | +0.64% (38) | 10/12 | 2018H2 ($-94) | 8 | 566 |
| inside_day | 45% | +0.94% (270) | +4.01% (51) | 10/13 | 2018H2 ($-307) | 9 | 590 |
| squeeze | 33% | +0.59% (634) | +2.35% (127) | 10/13 | 2022H1 ($-820) | 15 | 503 |
| volume_surge | 60% | +0.62% (533) | +0.48% (124) | 8/13 | 2022H1 ($-501) | 13 | 355 |

## 6. Trade quality (best variant, in-sample)

| Strategy | Avg hold (days) | Turnover (trades/yr) | Exits: stop / target / signal / time | Stops that gapped | Slippage as % of gross profit |
|---|---|---|---|---|---|
| vol_contraction | 10.0 | 86 | 0% / 0% / 0% / 100% | — | 8% |
| inside_day | 10.0 | 51 | 0% / 0% / 0% / 100% | — | 6% |
| squeeze | 10.0 | 121 | 0% / 0% / 0% / 99% | — | 7% |
| volume_surge | 10.0 | 105 | 0% / 0% / 0% / 100% | — | 6% |

## 7. Multiple-testing adjustment

Trials in this family: 48 (A/B strategies: each parameter combo counts twice; own-exit strategies: once). Cumulative discovery trials: 135. Luck bar = expected best in-sample per-trade return of that many random-baseline strategies (each strategy's own null distribution), and never below break-even.

| Strategy | Per trade | Luck bar | Verdict |
|---|---|---|---|
| vol_contraction | +0.705% | +1.128% | indistinguishable from luck |
| inside_day | +1.428% | +1.492% | indistinguishable from luck |
| squeeze | +0.880% | +1.014% | indistinguishable from luck |
| volume_surge | +0.590% | +1.181% | indistinguishable from luck |

## 8. Verdicts

- **vol_contraction: drop** — doesn't beat random entry; Sharpe below equal weight; Sharpe below SPY; indistinguishable from luck; P&L negative without its top 5 trades.
- **inside_day: needs work** — indistinguishable from luck.
- **squeeze: needs work** — indistinguishable from luck; P&L negative without its top 5 trades.
- **volume_surge: drop** — doesn't beat random entry; Sharpe below equal weight; Sharpe below SPY; indistinguishable from luck; P&L negative without its top 5 trades.

## 9. Validity checks (can disqualify at review, never rescue)

Top 5 trades of each best variant, the P&L left without them, and how many of the top 5 were inside the top 200 stocks by trailing 60-day dollar volume on their signal day (a proxy for being a large, liquid index member at the time — stocks that only joined the indexes later usually fail it). ETF strategies show — for the screen.

| Strategy | Segment | Top 5 trades | Share of P&L | P&L without top 5 | Top 5 in DV top 200 (of those rankable) |
|---|---|---|---|---|---|
| vol_contraction | in-sample | NET +45%, TSLA +35%, NVDA +34%, FCX +23%, NET +21% | 46% | $749 over 532 | 5/5 |
|  | validation | CVNA +49%, COIN +46%, ALB +18%, TSLA +20%, ADSK +13% | 221% | $-224 over 217 | 5/5 |
| inside_day | in-sample | NCLH +82%, MRNA +57%, ULTA +29%, NVDA +17%, NVDA +17% | 45% | $1,007 over 316 | 5/5 |
|  | validation | RBLX +40%, SNPS +22%, AMD +19%, UBER +17%, COIN +14% | 92% | $29 over 95 | 5/5 |
| squeeze | in-sample | AMD +40%, MRNA +51%, TSLA +29%, F +25%, ZM +27% | 33% | $2,047 over 756 | 5/5 |
|  | validation | COIN +55%, TEAM +20%, TTD +18%, RIVN +20%, AMD +18% | — | $-418 over 251 | 5/5 |
| volume_surge | in-sample | HAL +52%, AMD +40%, MRNA +36%, DOCU +29%, RCL +29% | 60% | $459 over 652 | 5/5 |
|  | validation | CVNA +54%, SMCI +37%, DELL +30%, AFRM +32%, AFRM +32% | 105% | $-26 over 220 | 5/5 |
