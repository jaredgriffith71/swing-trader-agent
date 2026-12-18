# Engine validation: daily A1/D1 vs. live trades

Generated 2026-11-17 21:51. Data: Alpaca SIP daily bars, split/dividend adjusted, 525 symbols, 2016-01-04 – 2026-11-16.

## What this checks

Whether the engine, run on daily bars with the live bot's sizing ($2,000 per strategy, 15% per position, no buy past the balance), produces trades in the same ballpark as the live A1 and D1 strategies.
It **can't match trade for trade**:
- Live entries fire intraday on 15-minute RSI/volume; the backtest uses daily RSI/volume and buys the next open.
- Live candidates go through Claude's review; the backtest takes every signal.
- Live stops are checked every minute (every 15 before Oct 21); the backtest uses daily high/low.
- Before the Oct 21 restart the live bot had no capital limit (A1 held up to 18 positions), and its exit prices before then are the booked price, not the actual fill (~0.1–0.2% optimistic).
So compare per-trade shape — win rate, average win/loss, exit mix, hold time — not totals.

Live-era bars were read through `data.live_segment()` (logged in backtest/holdout_log.jsonl); holdout bars were used only as indicator warm-up, with no trades or results computed for the holdout period.

## Engine unit tests

```
19 passed in 0.71s
```
Covered: next-open entry, stop at stop price, gap through stop fills at the open, gap through target, stop-first when a bar touches both, entry-day range counts, signal exit at next open, slippage both sides, $300 sizing and the 6-position capital limit, slot ranking with name tie-break, sizing from realized balance, time stop, end-of-data close.

## Full live era (Jul 20 – Nov 16)

### A1

| | Trades | Win % | Avg win | Avg loss | Per trade | Total return | Max DD | Avg hold (days) | Stop exits | Target exits | Signal exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Live | 168 | 44.6% | +4.30% | -2.39% | +0.60% | — | — | 2.7 | 54% | 42% | 1% |
| Backtest (daily) | 178 | 25.8% | +4.14% | -2.13% | -0.51% | -12.9% | -13.8% | 1.5 | 72% | 26% | 0% |

Symbol/timing overlap (same symbol within ±3 trading days): 24% of live entries also appear in the backtest; 28% of backtest entries also appear live.

### D1

| | Trades | Win % | Avg win | Avg loss | Per trade | Total return | Max DD | Avg hold (days) | Stop exits | Target exits | Signal exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Live | 135 | 40.7% | +4.63% | -2.40% | +0.46% | — | — | 2.2 | 58% | 40% | 2% |
| Backtest (daily) | 170 | 28.2% | +4.02% | -2.10% | -0.37% | -9.2% | -10.9% | 1.6 | 71% | 28% | 0% |

Symbol/timing overlap (same symbol within ±3 trading days): 15% of live entries also appear in the backtest; 14% of backtest entries also appear live.

## Since restart (Oct 21 – Nov 16)

### A1

| | Trades | Win % | Avg win | Avg loss | Per trade | Total return | Max DD | Avg hold (days) | Stop exits | Target exits | Signal exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Live | 45 | 35.6% | +4.24% | -2.43% | -0.06% | — | — | 1.7 | 64% | 36% | 0% |
| Backtest (daily) | 42 | 14.3% | +3.98% | -1.97% | -1.12% | -6.9% | -6.9% | 1.1 | 79% | 14% | 0% |

Symbol/timing overlap (same symbol within ±3 trading days): 29% of live entries also appear in the backtest; 48% of backtest entries also appear live.

### D1

| | Trades | Win % | Avg win | Avg loss | Per trade | Total return | Max DD | Avg hold (days) | Stop exits | Target exits | Signal exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Live | 41 | 26.8% | +4.33% | -2.47% | -0.65% | — | — | 1.4 | 73% | 27% | 0% |
| Backtest (daily) | 43 | 20.9% | +4.10% | -2.06% | -0.77% | -4.9% | -4.9% | 0.8 | 77% | 21% | 0% |

Symbol/timing overlap (same symbol within ±3 trading days): 20% of live entries also appear in the backtest; 26% of backtest entries also appear live.

## Same-bar ordering sensitivity (live era)

When one daily bar touches both the stop and the target, the engine can't know which came first. It assumes the stop (conservative). This shows the same live-era runs with target-first instead.

### Full live era (Jul 20 – Nov 16)

| | Trades | Win % | Avg win | Avg loss | Per trade | Total return | Max DD | Avg hold (days) | Stop exits | Target exits | Signal exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A1, stop-first | 178 | 25.8% | +4.14% | -2.13% | -0.51% | -12.9% | -13.8% | 1.5 | 72% | 26% | 0% |
| A1, target-first | 178 | 26.4% | +4.13% | -2.13% | -0.47% | -12.1% | -13.1% | 1.5 | 72% | 26% | 0% |
| D1, stop-first | 170 | 28.2% | +4.02% | -2.10% | -0.37% | -9.2% | -10.9% | 1.6 | 71% | 28% | 0% |
| D1, target-first | 170 | 29.4% | +4.01% | -2.10% | -0.30% | -7.5% | -9.2% | 1.6 | 69% | 29% | 0% |


### Since restart (Oct 21 – Nov 16)

| | Trades | Win % | Avg win | Avg loss | Per trade | Total return | Max DD | Avg hold (days) | Stop exits | Target exits | Signal exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A1, stop-first | 42 | 14.3% | +3.98% | -1.97% | -1.12% | -6.9% | -6.9% | 1.1 | 79% | 14% | 0% |
| A1, target-first | 42 | 16.7% | +3.97% | -1.97% | -0.98% | -6.0% | -6.1% | 1.1 | 76% | 17% | 0% |
| D1, stop-first | 43 | 20.9% | +4.10% | -2.06% | -0.77% | -4.9% | -4.9% | 0.8 | 77% | 21% | 0% |
| D1, target-first | 43 | 23.3% | +4.08% | -2.05% | -0.63% | -4.0% | -4.0% | 0.8 | 74% | 23% | 0% |


## Longer history (for context, not a live comparison)

### A1

| | Trades | Win % | Avg win | Avg loss | Per trade | Total return | Max DD | Avg hold (days) | Stop exits | Target exits | Signal exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| In-sample (2016–2022) | 1755 | 32.9% | +4.11% | -2.16% | -0.09% | -24.3% | -38.2% | 3.1 | 67% | 33% | 0% |
| Validation (2022–2024) | 699 | 29.0% | +4.00% | -2.17% | -0.38% | -33.4% | -37.7% | 2.4 | 71% | 29% | 0% |


### D1

| | Trades | Win % | Avg win | Avg loss | Per trade | Total return | Max DD | Avg hold (days) | Stop exits | Target exits | Signal exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| In-sample (2016–2022) | 2020 | 31.8% | +4.06% | -2.16% | -0.18% | -43.5% | -50.4% | 2.6 | 68% | 32% | 0% |
| Validation (2022–2024) | 667 | 29.1% | +4.12% | -2.19% | -0.35% | -30.7% | -31.7% | 2.3 | 71% | 29% | 0% |

