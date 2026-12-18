# Family: momentum

Generated 2026-11-17 22:30

| | |
|---|---|
| Strategies | 5 |
| Variants tried (this family) | 39 |
| Cumulative discovery trials | 39 of 650 (cap 24 per strategy) |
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
- Phase 1 strategies rebalance monthly with their own exits (exempt from the A/B exit set) and are judged against a random-selection null: the same number of names, picked at random from the same eligible set, on the same month-end days.
- Sector rotation and dual momentum trade the 11 SPDR sector ETFs — the clean, survivorship-free tests. XLC is only eligible after it has its own data for the full lookback (launched 2018-06-19).
- The three stock strategies use today's S&P 500 / Nasdaq-100 members, so their results are **upper bounds**: momentum picks yesterday's winners, and today's index is made of the companies that kept winning.
- Data starts 2016-01-04, so 12-month lookbacks can't trade until early 2017; in-sample is shorter for them.
- Sizing is the live bot's 15% per position, so top_n 2 / 3 / 4 / 6 is about 30% / 45% / 60% / 90% invested.

## Survivorship status

| Strategy | Universe | Status |
|---|---|---|
| sector_rotation | 11 symbols | **clean test** — ETFs, no survivorship bias |
| dual_momentum | 11 symbols | **clean test** — ETFs, no survivorship bias |
| momentum_6m | 515 symbols | **upper bound** — today's index members; real results would be lower |
| momentum_12_1 | 515 symbols | **upper bound** — today's index members; real results would be lower |
| relative_strength | 515 symbols | **upper bound** — today's index members; real results would be lower |

## 2. Baselines (in-sample, best variant)

Random baseline: random picks of the same number of names from the same eligible set at the same monthly cadence, 50 seeds.

| Strategy | Per trade | Random 95th pct | vs random | Sharpe | Equal-weight Sharpe | vs EW | SPY Sharpe | vs SPY |
|---|---|---|---|---|---|---|---|---|
| sector_rotation | +2.80% | +2.12% | pass | 0.67 | 1.06 | **fail** | 0.89 | **fail** |
| dual_momentum | +1.87% | +1.69% | pass | 0.58 | 1.06 | **fail** | 0.89 | **fail** |
| momentum_6m | +12.32% | +2.40% | pass | 1.38 | 1.06 | pass | 0.89 | pass |
| momentum_12_1 | +12.10% | +1.90% | pass | 1.01 | 1.06 | **fail** | 0.89 | pass |
| relative_strength | +13.43% | +1.90% | pass | 1.06 | 1.06 | pass | 0.89 | pass |

**Reference to beat — the live bot's 1.8% / 4% bracket** on the same entries (never a candidate, not a trial, not part of the verdict):

_Not applicable — every strategy here is rebalance-based with its own exits._

## 3. Best variant per strategy

Conservative costs (used for ranking). In brackets: 0.1%-stop / low-cost (0.03% fills, 0.15% intraday stops) — information only. Turnover = trades per year.

| Strategy | Params | Segment | Trades | Turnover | Avg hold (days) | Win % | Avg win / loss | Return | Max DD | Per trade |
|---|---|---|---|---|---|---|---|---|---|---|
| sector_rotation | {"lookback_months": 3, "top_n": 4}, exit own | in-sample | 107 | 17 | 56.0 | 68.2% | +6.74% / -5.66% | +51.0% (+51.0% / +54.3%) | -21.0% | +2.80% (+2.80% / +2.94%) |
|  |  | validation | 38 | 18 | 54.2 | 57.9% | +9.13% / -5.07% | +18.6% (+18.6% / +19.5%) | -10.8% | +3.15% (+3.15% / +3.29%) |
| dual_momentum | {"lookback_months": 3, "top_n": 4}, exit own | in-sample | 108 | 17 | 50.7 | 65.7% | +5.46% / -5.02% | +31.9% (+31.9% / +34.9%) | -13.4% | +1.87% (+1.87% / +2.01%) |
|  |  | validation | 38 | 18 | 45.9 | 52.6% | +7.92% / -4.62% | +11.2% (+11.2% / +12.0%) | -10.6% | +1.98% (+1.98% / +2.12%) |
| momentum_6m | {"skip_months": 1, "top_n": 3}, exit own | in-sample | 109 | 17 | 38.9 | 60.6% | +27.37% / -10.77% | +393.1% (+393.1% / +404.4%) | -25.8% | +12.32% (+12.32% / +12.48%) |
|  |  | validation | 29 | 14 | 53.3 | 65.5% | +32.09% / -11.80% | +92.1% (+92.1% / +93.3%) | -12.5% | +16.96% (+16.96% / +17.12%) |
| momentum_12_1 | {"top_n": 6}, exit own | in-sample | 136 | 22 | 57.8 | 55.9% | +30.08% / -10.67% | +442.3% (+442.3% / +455.1%) | -38.5% | +12.10% (+12.10% / +12.26%) |
|  |  | validation | 43 | 20 | 71.9 | 67.4% | +66.21% / -15.63% | +278.7% (+278.7% / +281.3%) | -26.2% | +39.56% (+39.56% / +39.76%) |
| relative_strength | {"lookback_months": 12, "top_n": 6}, exit own | in-sample | 127 | 20 | 61.8 | 56.7% | +31.67% / -10.45% | +497.4% (+497.4% / +510.7%) | -47.4% | +13.43% (+13.43% / +13.59%) |
|  |  | validation | 52 | 25 | 59.4 | 53.8% | +49.87% / -12.35% | +163.7% (+163.7% / +165.9%) | -26.4% | +21.15% (+21.15% / +21.32%) |

## 4. Robustness (all variants: parameter combos x exit configs)

| Strategy | Param combos profitable | Best per trade | Median per trade | Neighbours' median | 6-mo windows profitable | Worst 6-mo window |
|---|---|---|---|---|---|---|
| sector_rotation | 100% | +7.59% | +2.72% | +2.63% | 74% | -10.7% |
| dual_momentum | 100% | +6.92% | +2.94% | +2.69% | 66% | -7.2% |
| momentum_6m | 100% | +12.32% | +10.53% | +10.71% | 89% | -15.8% |
| momentum_12_1 | 100% | +21.48% | +16.75% | +16.75% | 70% | -13.1% |
| relative_strength | 100% | +15.54% | +9.96% | +10.80% | 73% | -17.8% |

## 5. Concentration and regime (best variant, in-sample)

| Strategy | Profit from top 5 trades | Per trade, SPY > SMA200 (n) | Per trade, SPY < SMA200 (n) | Half-years profitable | Worst half-year | Longest losing streak | Longest underwater (days) |
|---|---|---|---|---|---|---|---|
| sector_rotation | 63% | +2.52% (81) | +3.69% (26) | 9/13 | 2020H1 ($-171) | 4 | 303 |
| dual_momentum | 73% | +2.24% (87) | +0.33% (21) | 8/13 | 2016H2 ($-76) | 5 | 654 |
| momentum_6m | 76% | +9.72% (91) | +25.49% (18) | 11/12 | 2022H1 ($-999) | 8 | 172 |
| momentum_12_1 | 74% | +6.60% (125) | +74.67% (11) | 10/11 | 2018H1 ($-40) | 8 | 233 |
| relative_strength | 67% | +11.93% (117) | +31.04% (10) | 9/11 | 2020H1 ($-335) | 6 | 234 |

## 6. Trade quality (best variant, in-sample)

| Strategy | Avg hold (days) | Turnover (trades/yr) | Exits: stop / target / signal / time | Stops that gapped | Slippage as % of gross profit |
|---|---|---|---|---|---|
| sector_rotation | 56.0 | 17 | 0% / 0% / 96% / 0% | — | 4% |
| dual_momentum | 50.7 | 17 | 0% / 0% / 98% / 0% | — | 6% |
| momentum_6m | 38.9 | 17 | 0% / 0% / 97% / 0% | — | 1% |
| momentum_12_1 | 57.8 | 22 | 0% / 0% / 96% / 0% | — | 1% |
| relative_strength | 61.8 | 20 | 0% / 0% / 95% / 0% | — | 1% |

## 7. Multiple-testing adjustment

Trials in this family: 39 (own-exit strategies: one trial per parameter combo). Cumulative discovery trials: 39. Luck bar = expected best in-sample per-trade return of that many random-baseline strategies (each strategy's own null distribution), and never below break-even.

| Strategy | Per trade | Luck bar | Verdict |
|---|---|---|---|
| sector_rotation | +2.801% | +2.254% | survives |
| dual_momentum | +1.868% | +1.831% | survives |
| momentum_6m | +12.324% | +2.795% | survives |
| momentum_12_1 | +12.102% | +2.133% | survives |
| relative_strength | +13.431% | +2.133% | survives |

## 8. Verdicts

- **sector_rotation: needs work** — Sharpe below equal weight; Sharpe below SPY.
- **dual_momentum: needs work** — Sharpe below equal weight; Sharpe below SPY.
- **momentum_6m: not eligible (upper bound)** — would otherwise be *advance*: passes every check.
- **momentum_12_1: not eligible (upper bound)** — would otherwise be *needs work*: Sharpe below equal weight.
- **relative_strength: not eligible (upper bound)** — would otherwise be *needs work*: P&L negative without its top 5 trades.

## 9. Data-validity checks (added after the run, same results)

**Stock momentum profits come from a few famous survivors.** Top 5 trades of each best variant, and what's left
without them:

| Strategy | Segment | Top 5 trades | Rest of the trades |
|---|---|---|---|
| momentum_6m | in-sample | TSLA 2020 +490%, MRNA 2020 +131%, TSLA +56%, EXE +46%, TPR +50% | +$1,918 over 104 trades |
| momentum_6m | validation | SMCI +115%, CVNA +71%, COIN +57%, NVDA +78%, VRT +46% | +$340 over 24 trades |
| momentum_12_1 | validation | SMCI +986%, CVNA +342%, APP +131%, VRT +73%, VRT +85% | +$246 over 38 trades |
| relative_strength | validation | VRT +300%, SMCI +298%, CVNA +278%, APP +114%, NVDA +134% | **−$87** over 47 trades |
| sector_rotation | validation | XLK +30%, XLK +27%, XLC +25%, XLE +21%, XLF +19% | +$5 over 33 trades |

- **This is index-membership look-ahead, not just survivorship.** Several of these stocks joined the S&P 500 /
  Nasdaq-100 only after the run-ups the backtest held them for — SMCI, for example, joined the S&P 500 in
  March 2024, after the 2023 trades above. A strategy that could only buy the index members of the day couldn't
  have held them. The stock momentum numbers aren't just high; they're not achievable as measured.
- **EXE** (Chesapeake) was picked partly because of the unadjusted bankruptcy-exit jump on 2021-02-10 inflating
  its trailing return; the trade's own P&L afterwards is real price movement.
- The **ETF** results (clean) are concentrated too: sector rotation's validation profit is almost entirely its
  five best trades.


## 10. Ex-top-5 check (applied retroactively, disqualify-only)

Added to the plan after Phase 2: a stock strategy's P&L without its 5 most profitable trades must be positive in both segments. Applied to the saved best variants without re-running the family; it can turn a verdict down, never up. Section 8 above includes it.

| Strategy | In-sample P&L without top 5 | Validation P&L without top 5 | Check | Underlying verdict |
|---|---|---|---|---|
| sector_rotation | — | — | not applicable (ETFs) | needs work → needs work |
| dual_momentum | — | — | not applicable (ETFs) | needs work → needs work |
| momentum_6m | $1,918 | $340 | pass | advance → advance |
| momentum_12_1 | $2,329 | $246 | pass | needs work → needs work |
| relative_strength | $3,299 | $-87 | **fail** | advance → needs work |
