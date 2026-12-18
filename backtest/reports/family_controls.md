# Controls

Generated 2026-12-15 14:37

| | |
|---|---|
| Strategies | 3 |
| Variants tried (this family) | 50 random-entry seeds per segment (controls, not counted as trials) |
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

## 1. What the controls are

- **Buy-and-hold SPY**: $2,000 fully invested in SPY for the whole segment.
- **Equal-weight universe**: $2,000 split equally across every S&P 500 / Nasdaq-100 stock, rebalanced monthly.
- **Random entry with A1's exits**: buys random stocks from the A1 universe at the same average rate A1_daily signals, then exits exactly as A1 does (stop 1.8%, target 4%, SMA sell signal), with the same sizing. Run 50 times with different random seeds. A strategy has to beat this to show its entry rule adds anything.

## 2. Results

### In-sample (2016-01-04 – 2022-04-13)

|  | Trades | Win % | Per trade | Total return | CAGR | Max DD | Sharpe |
|---|---|---|---|---|---|---|---|
| Buy-and-hold SPY | — | — | — | +144.3% | +15.3% | -33.8% | 0.89 |
| Equal-weight universe | — | — | — | +220.1% | +20.4% | -37.7% | 1.06 |
| Random entry, median of 50 | 2752 | 35.2% | -0.13% | -44.8% | -9.0% | -53.6% | -0.64 |
| Random entry, 5th–95th pct |  |  | -0.20% to -0.04% | -59.2% to -19.4% |  |  | -1.03 to -0.19 |
| Random entry, median at 0.1% stop cost (sensitivity) | 2752 | 35.2% | -0.03% | -15.2% | -2.6% | -40.4% | -0.14 |
| *Reference: A1_daily itself* | 1753 | 33.0% | -0.09% | -22.9% | -4.1% | -38.2% | -0.35 |

A1_daily does **not** beat random entry with its own exits here (-0.09% per trade vs the random 95th percentile of -0.04%).

### Validation (2022-04-14 – 2024-05-20)

|  | Trades | Win % | Per trade | Total return | CAGR | Max DD | Sharpe |
|---|---|---|---|---|---|---|---|
| Buy-and-hold SPY | — | — | — | +24.8% | +11.1% | -19.2% | 0.68 |
| Equal-weight universe | — | — | — | +26.9% | +12.0% | -18.7% | 0.70 |
| Random entry, median of 50 | 1170 | 36.4% | -0.19% | -29.6% | -15.4% | -37.3% | -1.21 |
| Random entry, 5th–95th pct |  |  | -0.32% to -0.09% | -43.0% to -16.2% |  |  | -1.93 to -0.54 |
| Random entry, median at 0.1% stop cost (sensitivity) | 1170 | 36.4% | -0.10% | -17.3% | -8.7% | -27.4% | -0.65 |
| *Reference: A1_daily itself* | 699 | 29.0% | -0.38% | -33.4% | -17.6% | -37.7% | -1.71 |

A1_daily does **not** beat random entry with its own exits here (-0.38% per trade vs the random 95th percentile of -0.09%).

## 3. The luck bar: expected best of N random strategies

If you try N strategies that are really just random entries, the best one will look this good by chance alone (in-sample per-trade return, normal fit to the random-entry runs). As the trial count grows, a real strategy has to clear a higher bar.

| Trials (N) | Expected best per-trade return |
|---|---|
| 1 | -0.126% |
| 10 | -0.049% |
| 50 | -0.015% |
| 100 | -0.002% |
| 500 | +0.024% |
| 1000 | +0.034% |

Random-entry in-sample per-trade return: mean -0.126%, sd 0.050% across 50 seeds.

## 4. Robustness and regime (random entry, pooled across seeds)

| Segment | 6-mo windows profitable | Worst 6-mo window (median) | Per trade, SPY above SMA200 | Per trade, SPY below SMA200 | Longest losing streak (median) | Longest underwater, days (median) |
|---|---|---|---|---|---|---|
| in-sample | 40% | -28.8% | -0.04% | -0.33% | 28 | 1062 |
| validation | 18% | -22.6% | -0.11% | -0.29% | 20 | 523 |

## 5. Trade quality (random entry, pooled across seeds)

| Segment | Avg hold (days) | Stop | Target | Signal | End of data | Stops that gapped | Slippage as % of gross profit |
|---|---|---|---|---|---|---|---|
| in-sample | 2.6 | 58% | 25% | 17% | 0% | 9% | 26% |
| validation | 2.0 | 52% | 20% | 27% | 0% | 9% | 29% |

## 6. What this means

- **In-sample:** SPY returned +15.3% a year (Sharpe 0.89), equal weight +20.4% (Sharpe 1.06). Random entries with A1's exits made a median -9.0% a year (Sharpe -0.64), -0.13% per trade.
- **Validation:** SPY returned +11.1% a year (Sharpe 0.68), equal weight +12.0% (Sharpe 0.70). Random entries with A1's exits made a median -15.4% a year (Sharpe -1.21), -0.19% per trade.
- These are the bars every strategy is measured against: it has to beat its own random-entry distribution (entry skill), and match or beat the two buy-and-hold benchmarks on Sharpe (otherwise holding the index would have been better).
