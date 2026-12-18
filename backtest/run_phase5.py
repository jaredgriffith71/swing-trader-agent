"""
Phase 5 — gap strategies on the screened universe. Runs once on in-sample +
validation (discovery data only), logs every variant as a trial, writes
reports/family_gap.md (with the overnight vs intraday split) and updates the
leaderboard.

    .venv/bin/python run_phase5.py
"""

import time

import data
import exit_set
import overnight
import report
import trials
from strategies.gap import GapAndHold, GapContinuation

STRATEGIES = [GapAndHold, GapContinuation]

CAVEATS = [
    "Gap-and-hold buys at the gap day's own open (same-day-open entry), using only that open and earlier data; "
    "its screen is as of the previous close. Those fills pay **0.3% slippage for ranking**; the 0.1% and "
    "low-cost brackets in section 3 include the 0.1% / 0.03% gap-open sensitivity, information only.",
    "Gap continuation buys at the next open after the gap day (ordinary 0.1% fill).",
    "Screened universe; status 'screened' (eligible, flagged). Gap fade was dropped from the plan (it duplicated "
    "Phase 4's gap-down fade).",
]

if __name__ == "__main__":
    t = time.time()
    planned = sum(len(c.grid()) * len(exit_set.labels_for(c)) for c in STRATEGIES)
    print(f"Phase 5: {planned} trials planned; cumulative before: {trials.count()} of {trials.BUDGET}", flush=True)
    bars = data.load_discovery()
    report.family_report("gap", STRATEGIES, bars, extra_caveats=CAVEATS, extra_sections=overnight.section)
    print(f"done in {time.time() - t:.0f}s; cumulative trials now {trials.count()} of {trials.BUDGET}")
