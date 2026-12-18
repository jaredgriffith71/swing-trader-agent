# Diagnostic: top-5 momentum trades vs a top-200 dollar-volume screen

Diagnostic only — no trials, no strategy changes. For each of the top-5 trades in `family_momentum.md` section 9: the stock's rank among the 515-stock universe by trailing 60-day average dollar volume (close × volume) on the signal day, and whether it was inside the top 200.

| Strategy | Segment | Stock | Signal day | Entry → exit | Return | Dollar-volume rank | Top 200? |
|---|---|---|---|---|---|---|---|
| momentum_6m | in_sample | TSLA | 2019-12-31 | 2020-01-02 → 2020-09-01 | +490% | 4 | yes |
| momentum_6m | in_sample | MRNA | 2020-03-31 | 2020-04-01 → 2020-10-01 | +131% | 149 | yes |
| momentum_6m | in_sample | TSLA | 2020-09-30 | 2020-10-01 → 2021-04-01 | +56% | 1 | yes |
| momentum_6m | in_sample | EXE | 2021-03-31 | 2021-04-01 → 2021-10-01 | +46% | 495 | **no** |
| momentum_6m | in_sample | TPR | 2021-01-29 | 2021-02-01 → 2021-05-03 | +50% | 346 | **no** |
| momentum_6m | validation | SMCI | 2023-04-28 | 2023-05-01 → 2023-06-01 | +115% | 335 | **no** |
| momentum_6m | validation | CVNA | 2023-07-31 | 2023-08-01 → 2024-03-01 | +71% | 48 | yes |
| momentum_6m | validation | COIN | 2024-01-31 | 2024-02-01 → 2024-03-01 | +57% | 16 | yes |
| momentum_6m | validation | NVDA | 2023-04-28 | 2023-05-01 → 2023-09-01 | +78% | 2 | yes |
| momentum_6m | validation | VRT | 2023-10-31 | 2023-11-01 → 2024-02-01 | +46% | 210 | **no** |
| momentum_12_1 | validation | SMCI | 2022-12-30 | 2023-01-03 → 2024-05-20 | +986% | 438 | **no** |
| momentum_12_1 | validation | CVNA | 2023-10-31 | 2023-11-01 → 2024-05-20 | +342% | 130 | yes |
| momentum_12_1 | validation | APP | 2023-10-31 | 2023-11-01 → 2024-05-20 | +131% | 399 | **no** |
| momentum_12_1 | validation | VRT | 2024-01-31 | 2024-02-01 → 2024-05-20 | +73% | 213 | **no** |
| momentum_12_1 | validation | VRT | 2023-07-31 | 2023-08-01 → 2024-01-02 | +85% | 406 | **no** |
| relative_strength | validation | VRT | 2023-06-30 | 2023-07-03 → 2024-05-20 | +300% | 439 | **no** |
| relative_strength | validation | SMCI | 2022-10-31 | 2022-11-01 → 2024-01-02 | +298% | 501 | **no** |
| relative_strength | validation | CVNA | 2023-11-30 | 2023-12-01 → 2024-05-20 | +278% | 168 | yes |
| relative_strength | validation | APP | 2023-12-29 | 2024-01-02 → 2024-05-20 | +114% | 412 | **no** |
| relative_strength | validation | NVDA | 2023-05-31 | 2023-06-01 → 2024-04-01 | +134% | 2 | yes |

**9 of 20** top trades would have passed the screen on the day they were picked.
