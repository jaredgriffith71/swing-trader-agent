"""
Descriptive only (not a strategy, not a trial): where a strategy's trade returns
come from — overnight (prior close to open) or intraday (open to close).

For each trade, in log returns:
  entry day   intraday = entry fill -> that day's close
  later days  overnight = prior close -> open, intraday = open -> close
  exit day    a time exit is at the close (counted fully); a stop or signal exit is cut at the exit fill
              (overnight up to the open, then open -> exit fill as intraday, or the gap itself if gapped)
Slippage is inside the entry and exit fills, so the two parts add up to the trade's own log return.
"""

import numpy as np
import pandas as pd

import report


def split_trade(t, O, C, dates_pos, col):
    i0, i1 = dates_pos[t.entry_date], dates_pos[t.exit_date]
    o, c = O[:, col], C[:, col]
    overnight = intraday = 0.0
    if i0 == i1:
        return 0.0, np.log(t.exit_price / t.entry_price)
    intraday += np.log(c[i0] / t.entry_price)
    for i in range(i0 + 1, i1 + 1):
        overnight += np.log(o[i] / c[i - 1])
        if i < i1:
            intraday += np.log(c[i] / o[i])
    intraday += np.log(t.exit_price / o[i1])
    return overnight, intraday


def section(judged, bars):
    out = ["## 10. Overnight vs intraday (descriptive only)", "",
           "Where each best variant's returns came from: the overnight part (prior close → open) and the intraday "
           "part (open → close), summed in log returns over every holding day of every trade. Not a strategy, not "
           "a trial, not used in any verdict.", ""]
    rows = []
    dates_pos = {d: i for i, d in enumerate(bars["close"].index)}
    for ev, _ in judged:
        for seg in ("in_sample", "validation"):
            res = ev["best"][seg]
            t = res.trades
            if t.empty:
                continue
            cols = list(bars["close"].columns)
            O, C = bars["open"].to_numpy(float), bars["close"].to_numpy(float)
            parts = [split_trade(x, O, C, dates_pos, cols.index(x.symbol)) for x in t.itertuples()]
            ov = np.array([p[0] for p in parts]); intra = np.array([p[1] for p in parts])
            total = ov + intra
            rows.append([ev["cls"].name if seg == "in_sample" else "", seg.replace("_", "-"), len(t),
                         report.pct(float(np.mean(total))), report.pct(float(np.mean(ov))),
                         report.pct(float(np.mean(intra))),
                         report.pct(float((ov > 0).mean()), False, 0), report.pct(float((intra > 0).mean()), False, 0)])
    out += report.md_table(["Strategy", "Segment", "Trades", "Avg trade (log)", "of which overnight",
                            "of which intraday", "Trades with overnight gain", "Trades with intraday gain"], rows)
    return out + [""]
