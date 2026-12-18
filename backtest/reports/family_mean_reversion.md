# Family: mean_reversion

Generated 2026-12-15 14:38

| | |
|---|---|
| Strategies | 5 |
| Variants tried (this family) | 60 |
| Cumulative discovery trials | 195 of 650 (cap 24 per strategy) |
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
- **Kill test only.** Unscreened stock universe (today's index members), status upper bound: not eligible as finalists whatever they score. Buying dips in stocks that are still in the index today is the most survivorship-flattered strategy type — the ones whose dips never recovered were removed from the index. If even this upper bound fails, the idea is dead.
- At most 6 variants per strategy (12 trials with A/B). The second parameter of each is the trend filter (only buy dips while the close is above SMA200).
- Gap-down fade buys at the next open after the gap day (the daily engine's fill), not at the gap open itself.

## Survivorship status

| Strategy | Universe | Status |
|---|---|---|
| rsi2 | 515 symbols | **upper bound** — today's index members; real results would be lower; not eligible |
| bollinger_dip | 515 symbols | **upper bound** — today's index members; real results would be lower; not eligible |
| down_days | 515 symbols | **upper bound** — today's index members; real results would be lower; not eligible |
| ibs | 515 symbols | **upper bound** — today's index members; real results would be lower; not eligible |
| gap_down_fade | 515 symbols | **upper bound** — today's index members; real results would be lower; not eligible |

## 2. Baselines (in-sample, best variant)

Random baseline: random entries with the same exits, 50 seeds.

| Strategy | Per trade | Random 95th pct | vs random | Sharpe | Equal-weight Sharpe | vs EW | SPY Sharpe | vs SPY |
|---|---|---|---|---|---|---|---|---|
| rsi2 | +0.91% | +0.96% | **fail** | 0.93 | 1.06 | **fail** | 0.89 | pass |
| bollinger_dip | +0.50% | +0.92% | **fail** | 0.46 | 1.06 | **fail** | 0.89 | **fail** |
| down_days | +1.18% | +0.94% | pass | 0.90 | 1.06 | **fail** | 0.89 | pass |
| ibs | +0.69% | +0.97% | **fail** | 0.69 | 1.06 | **fail** | 0.89 | **fail** |
| gap_down_fade | +1.04% | +0.90% | pass | 0.90 | 1.06 | **fail** | 0.89 | pass |

**Reference to beat — the live bot's 1.8% / 4% bracket** on the same entries (never a candidate, not a trial, not part of the verdict):

| Strategy | Best variant IS (per trade / Sharpe) | Live bracket IS | Live bracket validation | In-sample |
|---|---|---|---|---|
| rsi2 | +0.91% / 0.93 | +0.12% / 0.48 | -0.23% / -1.09 | beats it |
| bollinger_dip | +0.50% / 0.46 | -0.07% / -0.26 | -0.35% / -1.50 | beats it |
| down_days | +1.18% / 0.90 | -0.03% / -0.14 | -0.15% / -0.69 | beats it |
| ibs | +0.69% / 0.69 | -0.03% / -0.13 | +0.00% / 0.00 | beats it |
| gap_down_fade | +1.04% / 0.90 | -0.28% / -1.36 | -0.28% / -1.43 | beats it |

## 3. Best variant per strategy

Conservative costs (used for ranking). In brackets: 0.1%-stop / low-cost (0.03% fills, 0.15% intraday stops) — information only. Turnover = trades per year.

| Strategy | Params | Segment | Trades | Turnover | Avg hold (days) | Win % | Avg win / loss | Return | Max DD | Per trade |
|---|---|---|---|---|---|---|---|---|---|---|
| rsi2 | {"threshold": 10, "trend": true}, exit A | in-sample | 752 | 120 | 10.0 | 60.9% | +4.52% / -4.72% | +153.4% (+153.4% / +196.6%) | -25.3% | +0.91% (+0.91% / +1.05%) |
|  |  | validation | 288 | 137 | 9.9 | 50.0% | +4.45% / -4.20% | +2.6% (+2.6% / +9.0%) | -18.0% | +0.13% (+0.13% / +0.27%) |
| bollinger_dip | {"k": 2.0, "trend": true}, exit A | in-sample | 672 | 107 | 10.0 | 57.4% | +4.34% / -4.68% | +47.6% (+47.6% / +70.0%) | -40.3% | +0.50% (+0.50% / +0.64%) |
|  |  | validation | 251 | 120 | 9.9 | 56.2% | +4.63% / -4.45% | +23.7% (+23.7% / +30.4%) | -18.6% | +0.65% (+0.65% / +0.79%) |
| down_days | {"n_days": 5, "trend": false}, exit A | in-sample | 794 | 127 | 10.0 | 57.2% | +6.03% / -5.30% | +227.3% (+227.3% / +286.4%) | -49.7% | +1.18% (+1.18% / +1.32%) |
|  |  | validation | 261 | 124 | 9.9 | 53.3% | +6.41% / -5.11% | +43.8% (+43.8% / +51.9%) | -19.5% | +1.03% (+1.03% / +1.17%) |
| ibs | {"threshold": 0.2, "trend": true}, exit A | in-sample | 753 | 120 | 10.0 | 57.1% | +4.57% / -4.47% | +95.9% (+95.9% / +129.4%) | -38.8% | +0.69% (+0.69% / +0.83%) |
|  |  | validation | 288 | 137 | 9.9 | 50.3% | +4.62% / -4.33% | +4.9% (+4.9% / +11.4%) | -28.1% | +0.17% (+0.17% / +0.31%) |
| gap_down_fade | {"gap": 0.02, "trend": true}, exit A | in-sample | 720 | 115 | 10.0 | 52.6% | +6.14% / -4.64% | +174.9% (+174.9% / +219.6%) | -29.6% | +1.04% (+1.04% / +1.18%) |
|  |  | validation | 275 | 131 | 9.9 | 48.4% | +7.85% / -5.50% | +41.0% (+41.0% / +49.4%) | -18.5% | +0.96% (+0.96% / +1.10%) |

## 4. Robustness (all variants: parameter combos x exit configs)

| Strategy | Param combos profitable | Best per trade | Median per trade | Neighbours' median | 6-mo windows profitable | Worst 6-mo window |
|---|---|---|---|---|---|---|
| rsi2 | 100% | +0.91% | +0.58% | +0.74% | 71% | -15.1% |
| bollinger_dip | 100% | +0.50% | +0.31% | +0.36% | 66% | -30.7% |
| down_days | 100% | +1.18% | +0.74% | +0.85% | 83% | -36.1% |
| ibs | 100% | +0.69% | +0.39% | +0.51% | 69% | -23.0% |
| gap_down_fade | 92% | +1.04% | +0.35% | +0.49% | 80% | -10.9% |

## 5. Concentration and regime (best variant, in-sample)

| Strategy | Profit from top 5 trades | Per trade, SPY > SMA200 (n) | Per trade, SPY < SMA200 (n) | Half-years profitable | Worst half-year | Longest losing streak | Longest underwater (days) |
|---|---|---|---|---|---|---|---|
| rsi2 | 24% | +0.77% (669) | +2.04% (83) | 9/12 | 2018H2 ($-379) | 10 | 341 |
| bollinger_dip | 43% | +0.59% (613) | -0.37% (59) | 7/12 | 2020H1 ($-818) | 9 | 296 |
| down_days | 33% | +1.18% (628) | +1.19% (166) | 11/13 | 2020H1 ($-582) | 14 | 422 |
| ibs | 39% | +0.57% (669) | +1.69% (84) | 9/12 | 2018H2 ($-346) | 8 | 493 |
| gap_down_fade | 29% | +0.68% (638) | +3.84% (82) | 9/12 | 2022H1 ($-519) | 10 | 269 |

## 6. Trade quality (best variant, in-sample)

| Strategy | Avg hold (days) | Turnover (trades/yr) | Exits: stop / target / signal / time | Stops that gapped | Slippage as % of gross profit |
|---|---|---|---|---|---|
| rsi2 | 10.0 | 120 | 0% / 0% / 0% / 99% | — | 7% |
| bollinger_dip | 10.0 | 107 | 0% / 0% / 0% / 99% | — | 8% |
| down_days | 10.0 | 127 | 0% / 0% / 0% / 99% | — | 6% |
| ibs | 10.0 | 120 | 0% / 0% / 0% / 99% | — | 8% |
| gap_down_fade | 10.0 | 115 | 0% / 0% / 0% / 100% | — | 6% |

## 7. Multiple-testing adjustment

Trials in this family: 60 (A/B strategies: each parameter combo counts twice; own-exit strategies: once). Cumulative discovery trials: 195. Luck bar = expected best in-sample per-trade return of that many random-baseline strategies (each strategy's own null distribution), and never below break-even.

| Strategy | Per trade | Luck bar | Verdict |
|---|---|---|---|
| rsi2 | +0.911% | +1.202% | indistinguishable from luck |
| bollinger_dip | +0.503% | +1.098% | indistinguishable from luck |
| down_days | +1.178% | +1.223% | indistinguishable from luck |
| ibs | +0.692% | +1.239% | indistinguishable from luck |
| gap_down_fade | +1.036% | +1.047% | indistinguishable from luck |

## 8. Verdicts

- **rsi2: not eligible (upper bound)** — would otherwise be *drop*: doesn't beat random entry; Sharpe below equal weight; indistinguishable from luck; P&L negative without its top 5 trades.
- **bollinger_dip: not eligible (upper bound)** — would otherwise be *drop*: doesn't beat random entry; Sharpe below equal weight; Sharpe below SPY; indistinguishable from luck.
- **down_days: not eligible (upper bound)** — would otherwise be *needs work*: Sharpe below equal weight; indistinguishable from luck.
- **ibs: not eligible (upper bound)** — would otherwise be *drop*: doesn't beat random entry; Sharpe below equal weight; Sharpe below SPY; indistinguishable from luck; P&L negative without its top 5 trades.
- **gap_down_fade: not eligible (upper bound)** — would otherwise be *needs work*: Sharpe below equal weight; indistinguishable from luck.

## 9. Validity checks (can disqualify at review, never rescue)

Top 5 trades of each best variant, the P&L left without them, and how many of the top 5 were inside the top 200 stocks by trailing 60-day dollar volume on their signal day (a proxy for being a large, liquid index member at the time — stocks that only joined the indexes later usually fail it). ETF strategies show — for the screen.

| Strategy | Segment | Top 5 trades | Share of P&L | P&L without top 5 | Top 5 in DV top 200 (of those rankable) |
|---|---|---|---|---|---|
| rsi2 | in-sample | ALGN +41%, TSLA +39%, AXON +29%, CRWD +28%, ALB +16% | 24% | $2,319 over 747 | 4/5 |
|  | validation | APP +30%, AFRM +21%, CCL +22%, FANG +16%, ABNB +16% | 558% | $-241 over 283 | 2/5 |
| bollinger_dip | in-sample | APA +23%, HAL +19%, TTD +24%, MDB +23%, ALB +21% | 43% | $545 over 667 | 0/5 |
|  | validation | SMCI +35%, HOOD +25%, DLTR +26%, FSLR +22%, DVN +22% | 85% | $73 over 246 | 3/5 |
| down_days | in-sample | BIIB +51%, NET +46%, XYZ +31%, RCL +35%, OXY +24% | 33% | $3,057 over 789 | 5/5 |
|  | validation | CVNA +56%, AFRM +53%, UAL +26%, TSLA +21%, AES +19% | 67% | $294 over 256 | 3/5 |
| ibs | in-sample | OXY +44%, RCL +36%, F +23%, DXCM +39%, TRGP +21% | 39% | $1,167 over 748 | 4/5 |
|  | validation | TEAM +20%, CVNA +19%, HAS +15%, KEY +17%, AOS +17% | 243% | $-141 over 283 | 2/5 |
| gap_down_fade | in-sample | MRNA +30%, FANG +26%, NCLH +28%, XYZ +26%, ZM +34% | 29% | $2,473 over 715 | 4/5 |
|  | validation | PLTR +56%, CVNA +49%, CVNA +40%, WSM +31%, COIN +29% | 90% | $78 over 270 | 3/5 |
