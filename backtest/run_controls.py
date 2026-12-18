"""
Generate the controls report (and the empty leaderboard), plus a format demo of
a family report run on the A1/D1 daily approximations (family "validation",
not counted as discovery trials). Discovery data only — no holdout access.

    .venv/bin/python run_controls.py
"""

import time

import data
import report
from strategies.sma_trend import A1Daily, D1Daily

if __name__ == "__main__":
    t = time.time()
    bars = data.load_discovery()
    report.controls_report(bars, A1Daily())
    print(f"controls report done in {time.time() - t:.0f}s", flush=True)
    report.family_report("validation", [A1Daily, D1Daily], bars,
                         title_note="> **Format demo** — the family report run on the daily A1/D1 approximations "
                                    "(engine-validation family; not discovery trials, not on the leaderboard).")
    report.leaderboard()
    print(f"all reports done in {time.time() - t:.0f}s")
