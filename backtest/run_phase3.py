"""
Phase 3 — breakout / volatility on the screened universe. Runs once on
in-sample + validation (discovery data only), logs every variant as a trial,
writes reports/family_breakout.md and updates the leaderboard.

    .venv/bin/python run_phase3.py
"""

import time

import data
import exit_set
import report
import trials
from strategies.breakout import VolContraction, InsideDay, Squeeze, VolumeSurge

STRATEGIES = [VolContraction, InsideDay, Squeeze, VolumeSurge]

CAVEATS = [
    "Screened universe: a stock can only be entered on a day it's in the top 200 of the 515 by trailing 60-day "
    "SIP dollar volume (as of that close). The random-entry null draws from the same pool each day and the "
    "equal-weight baseline holds that month's screened stocks — so 'Equal-weight Sharpe' below is the screened "
    "equal weight, not the full-universe one used in Phases 1-2.",
    "Status 'screened': most index-membership look-ahead removed, not all (heavily traded stocks that joined an "
    "index later still pass). Eligible as finalists, flagged.",
    "All four use the locked A/B exit set; entries are one-day events.",
]

if __name__ == "__main__":
    t = time.time()
    planned = sum(len(c.grid()) * len(exit_set.labels_for(c)) for c in STRATEGIES)
    print(f"Phase 3: {planned} trials planned; cumulative before: {trials.count()} of {trials.BUDGET}", flush=True)
    bars = data.load_discovery()
    report.family_report("breakout", STRATEGIES, bars, extra_caveats=CAVEATS)
    print(f"done in {time.time() - t:.0f}s; cumulative trials now {trials.count()} of {trials.BUDGET}")
