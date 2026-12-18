# Exit-config study (random entries — controls only)

Every row is random entries — no entry rule — exited only by that row's stop / target / time rule. Differences between rows come purely from the exits, not from any strategy. Nothing here used a strategy's results.

- Universe: S&P 500 + Nasdaq-100 (515 stocks). Random entries, on average 5 candidates a day, ranked randomly; sizing as the live bot ($2,000, 15% per position, no buy past the balance).
- 30 seeds per config per segment; figures are medians across seeds.
- Costs: conservative (0.1% fills, 0.3% on intraday stops). Same-bar stop+target: stop first.
- **Judged against exposure-matched equal weight**: the equal-weight universe held at the config's own average exposure (share of capital invested), the rest in cash at 0%. *Edge* = the config's annual return minus that benchmark's. This removes the advantage a config gets just from being invested more of the time.
- **stop none / target none / time none** never sells (a random ~6-stock buy-and-hold). It's shown as the drift reference, not a candidate.
- Breakeven win rate = |avg loss| / (avg win + |avg loss|).
- Not counted as discovery trials. In-sample 2016-01-04 – 2022-04-13; validation 2022-04-14 – 2024-05-20. Holdout (2024-05-21 on) not used.

## Robust regions

For each candidate config: its *floor* is its worse edge of the two segments; its *region floor* is the worst floor among itself and its grid neighbours (one step on one axis — stop 1.8% → 3% → 1.5x ATR → none, target 4% → 8% → none, time 5d → 10d → none). A high region floor means the config and everything next to it held up in both segments, so the result doesn't hinge on one lucky parameter choice. Candidates need 100+ in-sample trades; the drift corner is excluded.

| Config | Own floor | Region floor | Region median | Neighbours | Weakest in region |
|---|---|---|---|---|---|
| stop none / target none / time 10d | -4.8% | -9.4% | -4.8% | 4 | stop 1.5x ATR / target none / time 10d |
| stop none / target 8% / time none | -5.0% | -9.5% | -3.7% | 4 | stop 1.5x ATR / target 8% / time none |
| stop none / target 8% / time 10d | -3.7% | -9.7% | -5.6% | 5 | stop 1.5x ATR / target 8% / time 10d |
| stop none / target 8% / time 5d | -7.2% | -10.7% | -7.2% | 4 | stop 1.5x ATR / target 8% / time 5d |
| stop none / target 4% / time none | -3.6% | -11.4% | -5.6% | 3 | stop 1.5x ATR / target 4% / time none |
| stop 1.5x ATR / target 8% / time none | -9.5% | -11.4% | -9.6% | 5 | stop 1.5x ATR / target 4% / time none |
| stop none / target none / time 5d | -7.1% | -11.4% | -7.1% | 3 | stop 1.5x ATR / target none / time 5d |
| stop none / target 4% / time 10d | -6.2% | -12.1% | -6.2% | 4 | stop 1.5x ATR / target 4% / time 10d |
| stop 1.5x ATR / target none / time 10d | -9.4% | -12.2% | -9.6% | 5 | stop 3% / target none / time 10d |
| stop 1.5x ATR / target 8% / time 10d | -9.7% | -13.0% | -9.7% | 6 | stop 3% / target 8% / time 10d |
| stop none / target 4% / time 5d | -9.9% | -13.9% | -8.5% | 3 | stop 1.5x ATR / target 4% / time 5d |
| stop 1.5x ATR / target none / time 5d | -11.4% | -14.2% | -10.7% | 4 | stop 3% / target none / time 5d |
| stop 1.5x ATR / target 8% / time 5d | -10.7% | -15.1% | -11.1% | 5 | stop 3% / target 8% / time 5d |
| stop 1.5x ATR / target 4% / time none | -11.4% | -15.4% | -11.4% | 4 | stop 3% / target 4% / time none |
| stop 3% / target 8% / time none | -10.0% | -15.4% | -11.5% | 5 | stop 3% / target 4% / time none |
| stop 1.5x ATR / target 4% / time 10d | -12.1% | -16.4% | -11.7% | 5 | stop 3% / target 4% / time 10d |
| stop 3% / target 8% / time 10d | -13.0% | -16.6% | -13.0% | 6 | stop 1.8% / target 8% / time 10d |
| stop 3% / target none / time 10d | -12.2% | -17.0% | -12.6% | 5 | stop 1.8% / target none / time 10d |
| stop 1.5x ATR / target 4% / time 5d | -13.9% | -18.2% | -12.1% | 4 | stop 3% / target 4% / time 5d |
| stop 3% / target none / time 5d | -14.2% | -19.3% | -14.2% | 4 | stop 1.8% / target none / time 5d |
| stop 1.8% / target none / time 10d | -17.0% | -19.3% | -16.6% | 4 | stop 1.8% / target none / time 5d |
| stop 3% / target 8% / time 5d | -15.1% | -19.8% | -14.6% | 5 | stop 1.8% / target 8% / time 5d |
| stop 1.8% / target none / time 5d | -19.3% | -19.8% | -18.2% | 3 | stop 1.8% / target 8% / time 5d |
| stop 1.8% / target 8% / time none | -14.9% | -21.0% | -14.9% | 4 | stop 1.8% / target 4% / time none |
| stop 3% / target 4% / time none | -15.4% | -21.0% | -15.4% | 4 | stop 1.8% / target 4% / time none |
| stop 3% / target 4% / time 10d | -16.4% | -22.4% | -15.9% | 5 | stop 1.8% / target 4% / time 10d |
| stop 1.8% / target 8% / time 10d | -16.6% | -22.4% | -16.8% | 5 | stop 1.8% / target 4% / time 10d |
| stop 1.8% / target 4% / time none | -21.0% | -22.4% | -18.2% | 3 | stop 1.8% / target 4% / time 10d |
| stop 3% / target 4% / time 5d | -18.2% | -24.4% | -16.4% | 4 | stop 1.8% / target 4% / time 5d |
| stop 1.8% / target 8% / time 5d | -19.8% | -24.4% | -19.3% | 4 | stop 1.8% / target 4% / time 5d |
| stop 1.8% / target 4% / time 10d | -22.4% | -24.4% | -21.0% | 4 | stop 1.8% / target 4% / time 5d |
| stop 1.8% / target 4% / time 5d | -24.4% | -24.4% | -21.1% | 3 | stop 1.8% / target 4% / time 5d |

## In-sample — all configs, sorted by edge over matched EW

| Config | Trades | Exposure | CAGR | Matched EW CAGR | Edge (5th–95th) | Sharpe | Win % / breakeven | Per trade | Max DD (matched EW) | Avg hold | Slippage % of gross |
|---|---|---|---|---|---|---|---|---|---|---|---|
| *stop none / target none / time none (drift reference)* | 6 | 54% | +17.5% | +11.1% | +6.7% (-0.3% to +12.8%) | 0.93 | 100.0% / 6.4% | +194.40% | -34.5% (-22.0%) | 1579.7 | 0% |
| stop 1.5x ATR / target none / time none | 18 | 50% | +16.9% | +10.3% | +6.4% (-2.5% to +24.9%) | 0.85 | 33.3% / 2.6% | +67.45% | -37.5% (-20.5%) | 524.0 | 1% |
| stop 1.8% / target none / time none | 60 | 52% | +15.2% | +10.7% | +4.8% (-3.7% to +22.1%) | 0.83 | 9.8% / 1.1% | +20.37% | -33.2% (-21.3%) | 158.4 | 2% |
| stop 3% / target none / time none | 39 | 54% | +14.8% | +11.0% | +3.2% (-2.3% to +14.8%) | 0.84 | 15.4% / 1.6% | +31.45% | -35.3% (-21.9%) | 242.3 | 1% |
| stop none / target 4% / time none | 194 | 101% | +17.1% | +20.6% | -3.6% (-13.6% to +1.8%) | 0.89 | 96.8% / 82.2% | +3.39% | -38.4% (-38.1%) | 53.1 | 5% |
| stop none / target 8% / time 10d | 935 | 81% | +12.9% | +16.6% | -3.7% (-9.8% to +2.0%) | 0.75 | 57.2% / 50.2% | +0.61% | -33.1% (-31.6%) | 9.1 | 8% |
| stop none / target none / time 10d | 863 | 81% | +11.8% | +16.6% | -4.8% (-8.9% to +0.1%) | 0.68 | 56.0% / 48.9% | +0.64% | -35.9% (-31.5%) | 10.0 | 8% |
| stop none / target 8% / time none | 102 | 103% | +16.1% | +20.9% | -5.0% (-9.8% to +0.8%) | 0.82 | 93.9% / 72.5% | +6.40% | -37.2% (-38.6%) | 105.6 | 3% |
| stop none / target 4% / time 10d | 1128 | 80% | +11.0% | +16.4% | -5.4% (-12.7% to +0.0%) | 0.66 | 62.5% / 57.0% | +0.43% | -33.9% (-31.2%) | 7.4 | 10% |
| stop 1.5x ATR / target 8% / time none | 772 | 81% | +11.1% | +16.5% | -5.4% (-10.9% to -1.8%) | 0.71 | 40.4% / 35.0% | +0.66% | -32.0% (-31.4%) | 11.3 | 9% |
| stop none / target 8% / time 5d | 1627 | 74% | +8.9% | +15.2% | -6.3% (-12.6% to +0.1%) | 0.56 | 54.0% / 50.2% | +0.25% | -32.5% (-29.2%) | 4.8 | 11% |
| stop 1.5x ATR / target 8% / time 10d | 1296 | 77% | +8.6% | +15.6% | -7.0% (-13.5% to -2.3%) | 0.57 | 47.3% / 43.7% | +0.31% | -33.8% (-30.0%) | 6.3 | 12% |
| stop none / target none / time 5d | 1576 | 74% | +8.1% | +15.2% | -7.1% (-15.6% to +0.2%) | 0.51 | 53.0% / 49.2% | +0.24% | -32.6% (-29.3%) | 5.0 | 11% |
| stop 3% / target 8% / time none | 902 | 80% | +9.1% | +16.4% | -7.2% (-12.8% to +1.8%) | 0.64 | 33.1% / 29.3% | +0.48% | -26.7% (-31.2%) | 9.6 | 12% |
| stop none / target 4% / time 5d | 1800 | 73% | +5.9% | +14.9% | -9.1% (-15.7% to -3.4%) | 0.41 | 56.9% / 53.9% | +0.16% | -32.1% (-28.8%) | 4.3 | 13% |
| stop 1.5x ATR / target none / time 10d | 1173 | 77% | +6.3% | +15.7% | -9.4% (-16.0% to -4.3%) | 0.42 | 45.1% / 42.1% | +0.28% | -38.3% (-30.1%) | 7.0 | 12% |
| stop 1.5x ATR / target 4% / time none | 1370 | 77% | +6.2% | +15.7% | -9.5% (-15.1% to -2.2%) | 0.47 | 53.1% / 50.4% | +0.22% | -30.2% (-30.0%) | 5.9 | 13% |
| stop 1.8% / target 8% / time none | 1342 | 76% | +5.7% | +15.5% | -9.8% (-15.1% to -1.0%) | 0.39 | 22.5% / 19.8% | +0.24% | -26.0% (-29.7%) | 6.1 | 18% |
| stop 1.5x ATR / target 4% / time 10d | 1672 | 74% | +4.4% | +15.1% | -10.7% (-18.4% to -5.8%) | 0.35 | 53.1% / 51.5% | +0.13% | -33.5% (-29.1%) | 4.7 | 14% |
| stop 1.5x ATR / target 8% / time 5d | 1919 | 71% | +3.7% | +14.4% | -10.7% (-17.5% to -4.9%) | 0.30 | 49.8% / 48.1% | +0.11% | -34.6% (-27.9%) | 3.9 | 15% |
| stop 1.5x ATR / target none / time 5d | 1844 | 71% | +3.2% | +14.5% | -11.4% (-16.3% to -5.1%) | 0.26 | 49.4% / 47.5% | +0.10% | -38.2% (-28.0%) | 4.1 | 15% |
| stop 3% / target 4% / time none | 1536 | 76% | +3.5% | +15.5% | -12.0% (-17.6% to -6.0%) | 0.30 | 45.9% / 44.2% | +0.14% | -27.7% (-29.6%) | 5.2 | 15% |
| stop 3% / target none / time 10d | 1300 | 76% | +3.4% | +15.6% | -12.2% (-18.5% to -5.8%) | 0.29 | 40.3% / 38.1% | +0.15% | -32.9% (-29.9%) | 6.3 | 15% |
| stop 3% / target 8% / time 10d | 1471 | 76% | +2.5% | +15.5% | -13.0% (-17.1% to -7.5%) | 0.25 | 41.3% / 39.6% | +0.10% | -29.3% (-29.6%) | 5.5 | 15% |
| stop 1.5x ATR / target 4% / time 5d | 2169 | 69% | +0.6% | +14.1% | -13.5% (-18.6% to -8.5%) | 0.11 | 52.8% / 52.2% | +0.03% | -34.4% (-27.3%) | 3.3 | 17% |
| stop 3% / target none / time 5d | 1998 | 70% | +0.2% | +14.3% | -14.2% (-18.6% to -8.6%) | 0.09 | 45.0% / 44.3% | +0.03% | -36.0% (-27.7%) | 3.7 | 18% |
| stop 1.8% / target none / time 10d | 1714 | 72% | +0.5% | +14.7% | -14.2% (-21.1% to -10.4%) | 0.11 | 29.2% / 28.9% | +0.04% | -33.3% (-28.4%) | 4.5 | 21% |
| stop 3% / target 8% / time 5d | 2095 | 70% | -0.9% | +14.2% | -15.1% (-19.6% to -7.7%) | 0.01 | 45.3% / 45.0% | +0.00% | -32.6% (-27.5%) | 3.5 | 18% |
| stop 3% / target 4% / time 10d | 1869 | 72% | -1.6% | +14.8% | -16.4% (-21.5% to -10.7%) | -0.06 | 47.2% / 47.4% | -0.02% | -32.8% (-28.5%) | 4.1 | 17% |
| stop 1.8% / target 8% / time 10d | 1936 | 71% | -2.2% | +14.4% | -16.6% (-19.8% to -11.1%) | -0.09 | 29.7% / 30.0% | -0.02% | -33.9% (-27.9%) | 3.9 | 22% |
| stop 1.8% / target 4% / time none | 2186 | 69% | -2.7% | +14.1% | -16.6% (-23.0% to -8.5%) | -0.05 | 32.8% / 32.8% | -0.02% | -36.2% (-27.3%) | 3.3 | 23% |
| stop 3% / target 4% / time 5d | 2378 | 67% | -4.4% | +13.8% | -18.2% (-23.0% to -12.3%) | -0.27 | 48.0% / 49.1% | -0.06% | -39.4% (-26.7%) | 3.0 | 19% |
| stop 1.8% / target none / time 5d | 2482 | 65% | -6.1% | +13.3% | -19.3% (-24.6% to -13.4%) | -0.36 | 34.9% / 36.4% | -0.09% | -42.8% (-25.8%) | 2.8 | 25% |
| stop 1.8% / target 8% / time 5d | 2602 | 64% | -6.7% | +13.1% | -19.8% (-25.2% to -13.6%) | -0.44 | 34.9% / 36.9% | -0.10% | -42.2% (-25.6%) | 2.6 | 25% |
| stop 1.8% / target 4% / time 10d | 2484 | 66% | -8.9% | +13.5% | -22.4% (-26.5% to -14.6%) | -0.72 | 34.7% / 37.2% | -0.15% | -49.4% (-26.2%) | 2.8 | 25% |
| stop 1.8% / target 4% / time 5d | 2937 | 61% | -12.0% | +12.4% | -24.4% (-27.8% to -18.9%) | -1.03 | 37.5% / 40.8% | -0.17% | -58.6% (-24.4%) | 2.2 | 28% |

## Validation — all configs, sorted by edge over matched EW

| Config | Trades | Exposure | CAGR | Matched EW CAGR | Edge (5th–95th) | Sharpe | Win % / breakeven | Per trade | Max DD (matched EW) | Avg hold | Slippage % of gross |
|---|---|---|---|---|---|---|---|---|---|---|---|
| stop none / target none / time 10d | 288 | 81% | +8.1% | +9.9% | -1.8% (-16.7% to +9.0%) | 0.51 | 52.4% / 48.5% | +0.47% | -20.2% (-15.4%) | 9.9 | 8% |
| stop none / target 4% / time none | 56 | 102% | +10.1% | +12.2% | -2.3% (-13.5% to +9.5%) | 0.62 | 89.0% / 75.3% | +2.43% | -18.2% (-19.1%) | 60.9 | 6% |
| stop none / target 8% / time 10d | 316 | 81% | +7.7% | +9.9% | -2.3% (-13.1% to +9.2%) | 0.50 | 54.6% / 50.0% | +0.41% | -19.6% (-15.4%) | 9.0 | 8% |
| *stop none / target none / time none (drift reference)* | 6 | 89% | +8.3% | +10.8% | -2.4% (-15.1% to +15.6%) | 0.58 | 66.7% / 27.7% | +20.32% | -18.9% (-16.8%) | 524.8 | 1% |
| stop 3% / target none / time none | 73 | 73% | +5.7% | +9.0% | -3.2% (-15.2% to +19.9%) | 0.39 | 8.2% / 5.0% | +1.87% | -24.1% (-13.8%) | 42.3 | 8% |
| stop 1.8% / target none / time none | 110 | 74% | +5.2% | +9.1% | -3.9% (-14.2% to +6.2%) | 0.39 | 5.4% / 3.4% | +1.09% | -24.3% (-14.0%) | 27.6 | 13% |
| stop 1.5x ATR / target none / time none | 48 | 76% | +5.1% | +9.3% | -4.1% (-13.6% to +18.8%) | 0.35 | 12.2% / 8.2% | +2.56% | -24.0% (-14.4%) | 64.9 | 5% |
| stop none / target 8% / time none | 26 | 102% | +7.6% | +12.2% | -4.9% (-14.0% to +10.9%) | 0.47 | 81.5% / 61.0% | +3.65% | -19.5% (-19.0%) | 129.1 | 3% |
| stop none / target 4% / time 10d | 391 | 80% | +3.7% | +9.8% | -6.2% (-16.7% to +6.0%) | 0.30 | 61.3% / 58.8% | +0.18% | -21.1% (-15.2%) | 7.1 | 9% |
| stop none / target none / time 5d | 525 | 74% | +2.5% | +9.2% | -6.7% (-21.1% to +1.8%) | 0.22 | 51.1% / 49.5% | +0.11% | -21.5% (-14.1%) | 5.0 | 11% |
| stop none / target 8% / time 5d | 544 | 74% | +2.0% | +9.1% | -7.2% (-15.2% to +8.6%) | 0.20 | 51.6% / 49.8% | +0.09% | -20.3% (-14.1%) | 4.8 | 11% |
| stop 1.5x ATR / target none / time 10d | 392 | 78% | +0.5% | +9.5% | -9.0% (-20.0% to +0.5%) | 0.13 | 42.6% / 41.7% | +0.08% | -22.5% (-14.8%) | 7.1 | 12% |
| stop 3% / target 8% / time 10d | 502 | 76% | +0.2% | +9.3% | -9.1% (-20.2% to -0.1%) | 0.09 | 38.5% / 38.3% | +0.04% | -23.2% (-14.4%) | 5.4 | 15% |
| stop 1.5x ATR / target 8% / time none | 284 | 81% | +0.4% | +9.9% | -9.5% (-17.6% to +2.5%) | 0.11 | 37.3% / 36.2% | +0.12% | -21.9% (-15.4%) | 10.2 | 10% |
| stop 3% / target none / time 10d | 446 | 76% | -0.3% | +9.4% | -9.7% (-20.1% to +2.5%) | 0.08 | 36.9% / 36.7% | +0.05% | -22.0% (-14.5%) | 6.1 | 15% |
| stop 1.5x ATR / target 8% / time 10d | 442 | 77% | -0.2% | +9.5% | -9.7% (-18.6% to +1.0%) | 0.08 | 44.0% / 43.7% | +0.04% | -23.1% (-14.7%) | 6.2 | 13% |
| stop none / target 4% / time 5d | 616 | 73% | -0.8% | +9.0% | -9.9% (-16.9% to +2.7%) | 0.04 | 55.5% / 54.9% | +0.02% | -21.0% (-13.9%) | 4.1 | 12% |
| stop 3% / target 8% / time none | 344 | 80% | -0.2% | +9.8% | -10.0% (-19.1% to +1.5%) | 0.06 | 30.7% / 30.2% | +0.05% | -23.9% (-15.1%) | 8.3 | 13% |
| stop 1.5x ATR / target 8% / time 5d | 642 | 71% | -1.1% | +8.8% | -10.0% (-19.6% to +5.1%) | 0.02 | 47.9% / 47.6% | +0.01% | -21.9% (-13.6%) | 3.9 | 15% |
| stop 1.5x ATR / target none / time 5d | 617 | 72% | -2.3% | +8.9% | -11.2% (-17.6% to +3.0%) | -0.04 | 47.4% / 47.0% | -0.02% | -24.0% (-13.7%) | 4.1 | 15% |
| stop 1.5x ATR / target 4% / time none | 511 | 77% | -1.9% | +9.4% | -11.4% (-18.3% to -3.8%) | -0.04 | 51.0% / 51.3% | -0.02% | -22.8% (-14.6%) | 5.3 | 14% |
| stop 1.5x ATR / target 4% / time 10d | 577 | 75% | -3.0% | +9.2% | -12.1% (-20.7% to -2.4%) | -0.10 | 51.1% / 51.9% | -0.04% | -23.4% (-14.2%) | 4.5 | 15% |
| stop 3% / target none / time 5d | 682 | 70% | -4.8% | +8.6% | -13.4% (-22.3% to -3.3%) | -0.20 | 42.0% / 43.1% | -0.07% | -26.6% (-13.3%) | 3.6 | 18% |
| stop 1.5x ATR / target 4% / time 5d | 742 | 69% | -5.3% | +8.6% | -13.9% (-22.9% to -6.0%) | -0.25 | 51.2% / 52.5% | -0.08% | -25.3% (-13.2%) | 3.3 | 16% |
| stop 3% / target 8% / time 5d | 708 | 70% | -5.9% | +8.6% | -14.5% (-24.7% to -2.5%) | -0.30 | 42.5% / 44.0% | -0.10% | -25.0% (-13.3%) | 3.5 | 18% |
| stop 1.8% / target 8% / time none | 526 | 74% | -5.7% | +9.1% | -14.9% (-24.8% to -5.2%) | -0.35 | 20.1% / 21.7% | -0.14% | -25.7% (-14.1%) | 5.1 | 22% |
| stop 3% / target 4% / time none | 594 | 74% | -6.4% | +9.1% | -15.4% (-23.8% to -6.6%) | -0.38 | 44.1% / 45.7% | -0.13% | -26.0% (-14.1%) | 4.4 | 17% |
| stop 3% / target 4% / time 5d | 826 | 67% | -7.2% | +8.3% | -15.5% (-23.7% to -8.3%) | -0.43 | 46.3% / 48.3% | -0.11% | -29.0% (-12.8%) | 2.9 | 19% |
| stop 1.8% / target 8% / time 10d | 686 | 70% | -7.1% | +8.6% | -15.7% (-24.5% to -7.7%) | -0.42 | 26.6% / 28.3% | -0.12% | -26.0% (-13.3%) | 3.6 | 23% |
| stop 3% / target 4% / time 10d | 668 | 72% | -6.8% | +8.9% | -15.8% (-22.9% to -5.7%) | -0.40 | 45.1% / 46.9% | -0.13% | -26.6% (-13.7%) | 3.8 | 17% |
| stop 1.8% / target none / time 10d | 606 | 71% | -8.2% | +8.8% | -17.0% (-23.1% to -6.3%) | -0.45 | 25.4% / 27.0% | -0.17% | -27.9% (-13.6%) | 4.2 | 24% |
| stop 1.8% / target none / time 5d | 861 | 64% | -11.0% | +8.0% | -19.0% (-29.2% to -8.1%) | -0.66 | 31.8% / 34.7% | -0.18% | -29.5% (-12.3%) | 2.7 | 26% |
| stop 1.8% / target 8% / time 5d | 902 | 63% | -11.5% | +7.9% | -19.3% (-31.8% to -8.1%) | -0.74 | 32.3% / 35.0% | -0.17% | -30.3% (-12.1%) | 2.5 | 26% |
| stop 1.8% / target 4% / time none | 866 | 66% | -12.8% | +8.2% | -21.0% (-27.4% to -15.0%) | -0.96 | 31.6% / 35.0% | -0.21% | -32.6% (-12.6%) | 2.7 | 26% |
| stop 1.8% / target 4% / time 10d | 915 | 64% | -13.3% | +8.0% | -21.3% (-27.6% to -15.1%) | -1.00 | 32.7% / 36.3% | -0.21% | -32.7% (-12.2%) | 2.5 | 26% |
| stop 1.8% / target 4% / time 5d | 1049 | 60% | -14.9% | +7.4% | -22.3% (-28.9% to -18.2%) | -1.12 | 35.5% / 39.4% | -0.20% | -34.8% (-11.4%) | 2.0 | 27% |
