# Family: trend

Generated 2026-11-17 22:40

| | |
|---|---|
| Strategies | 5 |
| Variants tried (this family) | 48 |
| Cumulative discovery trials | 87 of 650 (cap 24 per strategy) |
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
- Donchian and Supertrend keep their own exits (channel low / trend flip) — the exit is part of the definition; their exit parameters are counted as trials. They have no separate stop. The other three use the locked A/B exit set.
- All five trade today's S&P 500 / Nasdaq-100 members. The plan doesn't mark trend as an upper bound, but Phase 1 found index-membership look-ahead in stock momentum, and trend-following buys the same kind of winners — see section 9 before trusting any result.
- Rank for open slots: 63-day return (ADX trend: ADX).

## 2. Baselines (in-sample, best variant)

Random baseline: random entries with the same exits, 50 seeds.

| Strategy | Per trade | Random 95th pct | vs random | Sharpe | Equal-weight Sharpe | vs EW | SPY Sharpe | vs SPY |
|---|---|---|---|---|---|---|---|---|
| donchian | +8.11% | +5.24% | pass | 1.30 | 1.06 | pass | 0.89 | pass |
| supertrend | +4.52% | +7.64% | **fail** | 0.97 | 1.06 | **fail** | 0.89 | pass |
| sma_pullback | +1.23% | +0.91% | pass | 0.95 | 1.06 | **fail** | 0.89 | pass |
| adx_trend | +0.73% | +0.95% | **fail** | 0.81 | 1.06 | **fail** | 0.89 | **fail** |
| high_52w | +0.93% | +0.93% | **fail** | 0.86 | 1.06 | **fail** | 0.89 | **fail** |

**Reference to beat — the live bot's 1.8% / 4% bracket** on the same entries (never a candidate, not a trial, not part of the verdict):

| Strategy | Best variant IS (per trade / Sharpe) | Live bracket IS | Live bracket validation | In-sample |
|---|---|---|---|---|
| donchian | +8.11% / 1.30 | -0.31% / -1.50 | -0.26% / -1.43 | beats it |
| supertrend | +4.52% / 0.97 | -0.19% / -0.82 | -0.24% / -1.09 | beats it |
| sma_pullback | +1.23% / 0.95 | -0.24% / -1.18 | -0.33% / -1.81 | beats it |
| adx_trend | +0.73% / 0.81 | -0.15% / -0.52 | -0.13% / -0.44 | beats it |
| high_52w | +0.93% / 0.86 | -0.24% / -1.21 | -0.32% / -1.60 | beats it |

## 3. Best variant per strategy

Conservative costs (used for ranking). In brackets: 0.1%-stop / low-cost (0.03% fills, 0.15% intraday stops) — information only. Turnover = trades per year.

| Strategy | Params | Segment | Trades | Turnover | Avg hold (days) | Win % | Avg win / loss | Return | Max DD | Per trade |
|---|---|---|---|---|---|---|---|---|---|---|
| donchian | {"entry_n": 20, "exit_n": 20}, exit own | in-sample | 169 | 27 | 56.8 | 55.0% | +21.44% / -8.20% | +447.7% (+447.7% / +486.9%) | -32.0% | +8.11% (+8.11% / +8.51%) |
|  |  | validation | 83 | 40 | 37.7 | 33.7% | +14.14% / -7.99% | -11.1% (-11.1% / -9.6%) | -36.8% | -0.53% (-0.53% / -0.39%) |
| supertrend | {"atr_period": 14, "mult": 4}, exit own | in-sample | 162 | 26 | 57.8 | 45.7% | +18.61% / -7.33% | +152.0% (+152.0% / +153.4%) | -29.9% | +4.52% (+4.52% / +4.51%) |
|  |  | validation | 61 | 29 | 49.6 | 36.1% | +24.74% / -7.29% | +30.8% (+30.8% / +32.2%) | -18.6% | +4.26% (+4.26% / +4.41%) |
| sma_pullback | {"pullback_sma": 10, "depth": 0.08}, exit A | in-sample | 726 | 116 | 10.0 | 54.4% | +7.14% / -5.82% | +217.1% (+217.1% / +268.9%) | -30.9% | +1.23% (+1.23% / +1.38%) |
|  |  | validation | 280 | 133 | 9.9 | 52.9% | +6.83% / -5.45% | +47.5% (+47.5% / +56.4%) | -19.2% | +1.04% (+1.04% / +1.18%) |
| adx_trend | {"sma_n": 20, "adx_min": 30}, exit A | in-sample | 699 | 111 | 10.0 | 57.1% | +4.34% / -4.06% | +100.4% (+100.4% / +132.1%) | -21.9% | +0.73% (+0.73% / +0.87%) |
|  |  | validation | 236 | 112 | 9.9 | 48.7% | +4.65% / -4.45% | -3.2% (-3.2% / +1.7%) | -29.1% | -0.02% (-0.02% / +0.12%) |
| high_52w | {"proximity": 0.02, "lookback_days": 126}, exit A | in-sample | 792 | 126 | 10.0 | 56.8% | +5.53% / -5.14% | +164.0% (+164.0% / +211.7%) | -35.3% | +0.93% (+0.93% / +1.07%) |
|  |  | validation | 286 | 136 | 9.9 | 50.3% | +6.41% / -6.09% | +3.1% (+3.1% / +9.5%) | -30.7% | +0.20% (+0.20% / +0.34%) |

## 4. Robustness (all variants: parameter combos x exit configs)

| Strategy | Param combos profitable | Best per trade | Median per trade | Neighbours' median | 6-mo windows profitable | Worst 6-mo window |
|---|---|---|---|---|---|---|
| donchian | 100% | +8.11% | +4.50% | +4.97% | 87% | -10.2% |
| supertrend | 100% | +4.52% | +2.95% | +3.29% | 77% | -20.5% |
| sma_pullback | 100% | +1.23% | +0.71% | +0.89% | 67% | -16.4% |
| adx_trend | 75% | +0.73% | +0.23% | -0.24% | 79% | -11.4% |
| high_52w | 83% | +0.93% | +0.52% | +0.65% | 76% | -22.8% |

## 5. Concentration and regime (best variant, in-sample)

| Strategy | Profit from top 5 trades | Per trade, SPY > SMA200 (n) | Per trade, SPY < SMA200 (n) | Half-years profitable | Worst half-year | Longest losing streak | Longest underwater (days) |
|---|---|---|---|---|---|---|---|
| donchian | 43% | +5.32% (121) | +15.12% (48) | 11/13 | 2019H2 ($-57) | 6 | 333 |
| supertrend | 59% | +3.01% (112) | +7.90% (50) | 10/13 | 2020H1 ($-575) | 10 | 361 |
| sma_pullback | 32% | +0.88% (643) | +4.00% (83) | 9/12 | 2018H2 ($-366) | 12 | 490 |
| adx_trend | 32% | +0.32% (569) | +2.52% (130) | 11/13 | 2021H2 ($-169) | 12 | 227 |
| high_52w | 38% | +0.88% (665) | +1.16% (127) | 7/12 | 2021H1 ($-388) | 12 | 553 |

## 6. Trade quality (best variant, in-sample)

| Strategy | Avg hold (days) | Turnover (trades/yr) | Exits: stop / target / signal / time | Stops that gapped | Slippage as % of gross profit |
|---|---|---|---|---|---|
| donchian | 56.8 | 27 | 0% / 0% / 96% / 0% | — | 2% |
| supertrend | 57.8 | 26 | 0% / 0% / 96% / 0% | — | 2% |
| sma_pullback | 10.0 | 116 | 0% / 0% / 0% / 99% | — | 5% |
| adx_trend | 10.0 | 111 | 0% / 0% / 0% / 99% | — | 8% |
| high_52w | 10.0 | 126 | 0% / 0% / 0% / 99% | — | 6% |

## 7. Multiple-testing adjustment

Trials in this family: 48 (A/B strategies: each parameter combo counts twice; own-exit strategies: once). Cumulative discovery trials: 87. Luck bar = expected best in-sample per-trade return of that many random-baseline strategies (each strategy's own null distribution), and never below break-even.

| Strategy | Per trade | Luck bar | Verdict |
|---|---|---|---|
| donchian | +8.107% | +6.229% | survives |
| supertrend | +4.517% | +9.519% | indistinguishable from luck |
| sma_pullback | +1.233% | +1.107% | survives |
| adx_trend | +0.733% | +1.107% | indistinguishable from luck |
| high_52w | +0.926% | +1.008% | indistinguishable from luck |

## 8. Verdicts

- **donchian: needs work** — loses money in validation; P&L negative without its top 5 trades.
- **supertrend: drop** — doesn't beat random entry; Sharpe below equal weight; indistinguishable from luck; P&L negative without its top 5 trades.
- **sma_pullback: needs work** — Sharpe below equal weight.
- **adx_trend: drop** — doesn't beat random entry; Sharpe below equal weight; Sharpe below SPY; neighbouring parameters lose money; loses money in validation; indistinguishable from luck; P&L negative without its top 5 trades.
- **high_52w: drop** — doesn't beat random entry; Sharpe below equal weight; Sharpe below SPY; indistinguishable from luck; P&L negative without its top 5 trades.

## 9. Validity checks (can disqualify at review, never rescue)

Top 5 trades of each best variant, the P&L left without them, and how many of the top 5 were inside the top 200 stocks by trailing 60-day dollar volume on their signal day (a proxy for being a large, liquid index member at the time — stocks that only joined the indexes later usually fail it). ETF strategies show — for the screen.

| Strategy | Segment | Top 5 trades | Share of P&L | P&L without top 5 | Top 5 in DV top 200 (of those rankable) |
|---|---|---|---|---|---|
| donchian | in-sample | DVN +88%, ZS +133%, MOS +64%, TPR +78%, OXY +47% | 43% | $5,116 over 164 | 1/5 |
|  | validation | NVDA +81%, AFRM +52%, VST +46%, META +52%, AIZ +21% | — | $-767 over 78 | 3/5 |
| supertrend | in-sample | EQT +68%, AXON +116%, BILL +68%, MELI +73%, ERIE +71% | 59% | $1,242 over 157 | 1/5 |
|  | validation | VST +278%, GE +54%, BSX +37%, ADBE +28%, MPC +23% | 173% | $-448 over 56 | 4/5 |
| sma_pullback | in-sample | OXY +49%, OXY +41%, TSLA +38%, NCLH +27%, CVNA +55% | 32% | $2,971 over 721 | 4/5 |
|  | validation | COIN +37%, SMCI +34%, HWM +26%, TKO +31%, CCL +23% | 58% | $403 over 275 | 3/5 |
| adx_trend | in-sample | CCL +40%, ZM +27%, ZM +26%, MRNA +22%, TSLA +22% | 32% | $1,361 over 694 | 3/5 |
|  | validation | VRT +34%, SMCI +26%, AMD +13%, VTRS +12%, AXP +12% | — | $-326 over 231 | 2/5 |
| high_52w | in-sample | MRNA +69%, MRNA +57%, NET +32%, TSLA +26%, MDB +24% | 38% | $2,046 over 787 | 5/5 |
|  | validation | AFRM +64%, CVNA +69%, CVNA +30%, VST +22%, APP +24% | 904% | $-496 over 281 | 2/5 |


## 10. Ex-top-5 check (applied retroactively, disqualify-only)

Added to the plan after Phase 2: a stock strategy's P&L without its 5 most profitable trades must be positive in both segments. Applied to the saved best variants without re-running the family; it can turn a verdict down, never up. Section 8 above includes it.

| Strategy | In-sample P&L without top 5 | Validation P&L without top 5 | Check | Underlying verdict |
|---|---|---|---|---|
| donchian | $5,116 | $-767 | **fail** | needs work → needs work |
| supertrend | $1,242 | $-448 | **fail** | drop → drop |
| sma_pullback | $2,971 | $403 | pass | needs work → needs work |
| adx_trend | $1,361 | $-326 | **fail** | drop → drop |
| high_52w | $2,046 | $-496 | **fail** | drop → drop |
