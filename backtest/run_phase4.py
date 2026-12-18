"""
Phase 4 — mean reversion, KILL TEST ONLY (upper bound, not eligible). Runs once
on in-sample + validation (discovery data only), logs every variant as a trial,
writes reports/family_mean_reversion.md and updates the leaderboard.

    .venv/bin/python run_phase4.py
"""

import time

import data
import exit_set
import report
import trials
from strategies.mean_reversion import Rsi2, BollingerDip, DownDays, Ibs, GapDownFade

STRATEGIES = [Rsi2, BollingerDip, DownDays, Ibs, GapDownFade]

CAVEATS = [
    "**Kill test only.** Unscreened stock universe (today's index members), status upper bound: not eligible "
    "as finalists whatever they score. Buying dips in stocks that are still in the index today is the most "
    "survivorship-flattered strategy type — the ones whose dips never recovered were removed from the index. "
    "If even this upper bound fails, the idea is dead.",
    "At most 6 variants per strategy (12 trials with A/B). The second parameter of each is the trend filter "
    "(only buy dips while the close is above SMA200).",
    "Gap-down fade buys at the next open after the gap day (the daily engine's fill), not at the gap open itself.",
]

if __name__ == "__main__":
    t = time.time()
    planned = sum(len(c.grid()) * len(exit_set.labels_for(c)) for c in STRATEGIES)
    print(f"Phase 4: {planned} trials planned; cumulative before: {trials.count()} of {trials.BUDGET}", flush=True)
    bars = data.load_discovery()
    report.family_report("mean_reversion", STRATEGIES, bars, extra_caveats=CAVEATS)
    print(f"done in {time.time() - t:.0f}s; cumulative trials now {trials.count()} of {trials.BUDGET}")
