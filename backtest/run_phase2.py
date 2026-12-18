"""
Phase 2 — trend. Runs once on in-sample + validation (discovery data only), logs
every variant as a trial, writes reports/family_trend.md and updates the leaderboard.

    .venv/bin/python run_phase2.py
"""

import time

import data
import exit_set
import report
import trials
from strategies.trend import Donchian, Supertrend, SmaPullback, AdxTrend, High52

STRATEGIES = [Donchian, Supertrend, SmaPullback, AdxTrend, High52]

CAVEATS = [
    "Donchian and Supertrend keep their own exits (channel low / trend flip) — the exit is part of the "
    "definition; their exit parameters are counted as trials. They have no separate stop. The other three use "
    "the locked A/B exit set.",
    "All five trade today's S&P 500 / Nasdaq-100 members. The plan doesn't mark trend as an upper bound, but "
    "Phase 1 found index-membership look-ahead in stock momentum, and trend-following buys the same kind of "
    "winners — see section 9 before trusting any result.",
    "Rank for open slots: 63-day return (ADX trend: ADX).",
]

if __name__ == "__main__":
    t = time.time()
    planned = sum(len(c.grid()) * len(exit_set.labels_for(c)) for c in STRATEGIES)
    print(f"Phase 2: {planned} trials planned; cumulative before: {trials.count()} of {trials.BUDGET}", flush=True)
    bars = data.load_discovery()
    report.family_report("trend", STRATEGIES, bars, extra_caveats=CAVEATS)
    print(f"done in {time.time() - t:.0f}s; cumulative trials now {trials.count()} of {trials.BUDGET}")
