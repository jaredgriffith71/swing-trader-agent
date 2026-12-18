"""
Diagnostic only (no trials logged): would the top-5 trades in family_momentum.md
section 9 have passed a "top 200 by trailing 60-day dollar volume" screen on the
day they were picked? Recreates each best variant's trades on discovery data
and ranks every stock by its mean (close x volume) over the 60 trading days up
to the signal day (the month-end close before the entry). Writes
reports/diagnostic_dollar_volume.md.
"""

import pandas as pd

import data
import engine
import report
import universe as U
from strategies.momentum import Momentum6, Momentum12_1, RelativeStrength

ROWS = [(Momentum6, {"skip_months": 1, "top_n": 3}, "in_sample"),
        (Momentum6, {"skip_months": 1, "top_n": 3}, "validation"),
        (Momentum12_1, {"top_n": 6}, "validation"),
        (RelativeStrength, {"lookback_months": 12, "top_n": 6}, "validation")]
TOP = 200

if __name__ == "__main__":
    bars = data.load_discovery()
    seg = report.segments()
    dv = (bars["close"] * bars["volume"]).reindex(columns=U.STOCKS).rolling(60, min_periods=60).mean()
    rank = dv.rank(axis=1, ascending=False, method="min")
    dates = bars["close"].index
    out = ["# Diagnostic: top-5 momentum trades vs a top-200 dollar-volume screen", "",
           "Diagnostic only — no trials, no strategy changes. For each of the top-5 trades in "
           "`family_momentum.md` section 9: the stock's rank among the 515-stock universe by trailing 60-day "
           f"average dollar volume (close × volume) on the signal day, and whether it was inside the top {TOP}.",
           "", "| Strategy | Segment | Stock | Signal day | Entry → exit | Return | Dollar-volume rank | Top 200? |",
           "|---|---|---|---|---|---|---|---|"]
    passed = total = 0
    for cls, params, segment in ROWS:
        r = engine.run(cls(**params), bars, *seg[segment], report.CONSERVATIVE)
        for t in r.trades.sort_values("pnl", ascending=False).head(5).itertuples():
            signal = dates[dates.get_loc(t.entry_date) - 1]
            rk = rank.at[signal, t.symbol]
            ok = pd.notna(rk) and rk <= TOP
            passed += ok; total += 1
            out.append(f"| {cls.name} | {segment} | {t.symbol} | {signal:%Y-%m-%d} | "
                       f"{t.entry_date:%Y-%m-%d} → {t.exit_date:%Y-%m-%d} | {t.pnl_pct:+.0%} | "
                       f"{'—' if pd.isna(rk) else f'{rk:.0f}'} | {'yes' if ok else '**no**'} |")
    out += ["", f"**{passed} of {total}** top trades would have passed the screen on the day they were picked."]
    (report.REPORTS / "diagnostic_dollar_volume.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))
