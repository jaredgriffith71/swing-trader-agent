"""
Phase 1 — momentum (rebalance-based). Runs once on in-sample + validation
(discovery data only), logs every variant as a trial, writes
reports/family_momentum.md and updates reports/leaderboard.md.

    .venv/bin/python run_phase1.py
"""

import time

import data
import report
import trials
from strategies.momentum import SectorRotation, DualMomentum, Momentum6, Momentum12_1, RelativeStrength

STRATEGIES = [SectorRotation, DualMomentum, Momentum6, Momentum12_1, RelativeStrength]

CAVEATS = [
    "Phase 1 strategies rebalance monthly with their own exits (exempt from the A/B exit set) and are judged "
    "against a random-selection null: the same number of names, picked at random from the same eligible set, "
    "on the same month-end days.",
    "Sector rotation and dual momentum trade the 11 SPDR sector ETFs — the clean, survivorship-free tests. "
    "XLC is only eligible after it has its own data for the full lookback (launched 2018-06-19).",
    "The three stock strategies use today's S&P 500 / Nasdaq-100 members, so their results are **upper bounds**: "
    "momentum picks yesterday's winners, and today's index is made of the companies that kept winning.",
    "Data starts 2016-01-04, so 12-month lookbacks can't trade until early 2017; in-sample is shorter for them.",
    "Sizing is the live bot's 15% per position, so top_n 2 / 3 / 4 / 6 is about 30% / 45% / 60% / 90% invested.",
]

if __name__ == "__main__":
    t = time.time()
    planned = sum(len(c.grid()) for c in STRATEGIES)
    print(f"Phase 1: {planned} trials planned; cumulative before: {trials.count()} of {trials.BUDGET}", flush=True)
    bars = data.load_discovery()
    report.family_report("momentum", STRATEGIES, bars, extra_caveats=CAVEATS)
    print(f"done in {time.time() - t:.0f}s; cumulative trials now {trials.count()} of {trials.BUDGET}")
