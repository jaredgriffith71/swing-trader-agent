"""
Exit-config study on random entries only — controls, never strategy results.

Random stocks from the S&P 500 + Nasdaq-100 are bought at a fixed rate (on
average ENTRIES_PER_DAY candidates a day; the capital limit keeps ~6 open),
sized like the live bot, and exited ONLY by the config under test:
  stop    {1.8%, 3%, 1.5x ATR14, none}
  target  {4%, 8%, none}
  time    {none, 5 days, 10 days}
36 configs x SEEDS seeds x in-sample/validation. Logged as family "control"
(not discovery trials). Writes reports/exit_configs.md.

    .venv/bin/python exit_study.py
"""

import time
from itertools import product

import numpy as np
import pandas as pd

import benchmarks
import data
import engine
import metrics
import report
import trials
import universe as U
from strategies.base import Strategy, Signals
from strategies.controls import RandomEntry

SEEDS = 30
ENTRIES_PER_DAY = 5
STOPS   = [("1.8%", {"stop_pct": 0.018}), ("3%", {"stop_pct": 0.03}), ("1.5x ATR", {"stop_atr_mult": 1.5}), ("none", {})]
TARGETS = [("4%", 0.04), ("8%", 0.08), ("none", None)]
TIMES   = [("none", None), ("5d", 5), ("10d", 10)]
UNIVERSE = sorted(set(U.SP500) | set(U.NASDAQ_100))


class ExitsOnly(Strategy):
    """No entry rule of its own (RandomEntry supplies entries) and no signal exits."""
    family = "control"
    universe = UNIVERSE

    def __init__(self, label, stop, target, hold):
        super().__init__()
        self.name = f"exits[{label}]"
        self.stop_pct = stop.get("stop_pct")
        self.stop_atr_mult = stop.get("stop_atr_mult")
        self.target_pct = target
        self.max_hold_days = hold

    def generate_signals(self, bars):
        idx, cols = bars["close"].index, self.universe
        none = pd.DataFrame(False, index=idx, columns=cols)
        return Signals(entries=none, rank=none.astype(float), exits=None)


def configs():
    for (sl, s), (tl, t), (hl, h) in product(STOPS, TARGETS, TIMES):
        yield f"stop {sl} / target {tl} / time {hl}", s, t, h


def exposure(result) -> float:
    """Average share of equity invested (open positions at cost / equity), over the run's days."""
    eq = result.equity
    days = eq.index
    invested = np.zeros(len(days))
    t = result.trades
    if len(t):
        start = days.searchsorted(t["entry_date"].to_numpy())
        stop = days.searchsorted(t["exit_date"].to_numpy())      # held through the day before exit
        delta = np.zeros(len(days) + 1)
        np.add.at(delta, start, t["cost"].to_numpy())
        np.add.at(delta, stop, -t["cost"].to_numpy())
        invested = np.cumsum(delta)[:-1]
    return float(np.mean(invested / eq.to_numpy()))


def matched_ew(ew_returns: pd.Series, e: float) -> dict:
    """Equal weight held at a constant exposure e, the rest in cash (0%)."""
    eq = (1 + e * ew_returns.fillna(0.0)).cumprod()
    return metrics.equity_stats(eq)


def breakeven_win_rate(avg_win, avg_loss):
    """Win rate at which average wins exactly pay for average losses."""
    if not (np.isfinite(avg_win) and np.isfinite(avg_loss)) or avg_win <= 0 or avg_loss >= 0:
        return np.nan
    return -avg_loss / (avg_win - avg_loss)


def main():
    t0 = time.time()
    bars = data.load_discovery()
    seg = report.segments()
    rate = ENTRIES_PER_DAY / len(UNIVERSE)
    ew_returns = {name: benchmarks.equal_weight(bars, a, b).pct_change() for name, (a, b) in seg.items()}
    rows = []
    for label, stop, target, hold in configs():
        base = ExitsOnly(label, stop, target, hold)
        base_signals = base.generate_signals(bars)
        for seg_name, (a, b) in seg.items():
            ms = []
            for seed in range(SEEDS):
                r = engine.run(RandomEntry(base, seed=seed, base_signals=base_signals, rate=rate), bars, a, b)
                m = metrics.summarize(r)
                q = report.trade_quality(r)
                m["slippage_pct_of_gross_profit"] = q["slippage_pct_of_gross_profit"]
                m["exposure"] = exposure(r)
                mm = matched_ew(ew_returns[seg_name], m["exposure"])
                m["matched_cagr"], m["matched_dd"] = mm["cagr"], mm["max_drawdown"]
                m["excess_cagr"] = m["cagr"] - mm["cagr"]
                ms.append(m)
                trials.log("control", base.name, {"seed": seed}, seg_name, m)
            df = pd.DataFrame(ms)
            rows.append({"config": label, "segment": seg_name,
                         "trades": df["trades"].median(),
                         "per_trade": df["ret_per_trade_pct"].median(),
                         "per_trade_p05": df["ret_per_trade_pct"].quantile(.05),
                         "per_trade_p95": df["ret_per_trade_pct"].quantile(.95),
                         "sharpe": df["sharpe"].median(),
                         "win_rate": df["win_rate"].median(),
                         "breakeven": breakeven_win_rate(df["avg_win_pct"].median(), df["avg_loss_pct"].median()),
                         "max_dd": df["max_drawdown"].median(),
                         "cagr": df["cagr"].median(),
                         "hold": df["avg_hold_days"].median(),
                         "slip_share": df["slippage_pct_of_gross_profit"].median(),
                         "exposure": df["exposure"].median(),
                         "matched_cagr": df["matched_cagr"].median(),
                         "matched_dd": df["matched_dd"].median(),
                         "excess_cagr": df["excess_cagr"].median(),
                         "excess_p05": df["excess_cagr"].quantile(.05),
                         "excess_p95": df["excess_cagr"].quantile(.95)})
        print(f"{label}: done ({time.time() - t0:.0f}s)", flush=True)

    res = pd.DataFrame(rows)
    res.to_csv(report.RESULTS / "exit_configs.csv", index=False)
    write_report(res, rate, seg)
    print(f"finished in {time.time() - t0:.0f}s")


STOP_ORDER   = [l for l, _ in STOPS]       # tight -> none (1.5x ATR is ~3% for a typical stock)
TARGET_ORDER = [l for l, _ in TARGETS]     # 4% -> none
TIME_ORDER   = ["5d", "10d", "none"]       # short -> none
DRIFT_CORNER = "stop none / target none / time none"


def parse(label):
    s, t, h = [part.split(" ", 1)[1] for part in label.split(" / ")]
    return s, t, h


def neighbours(label, labels):
    """Configs one step away on exactly one axis (stop, target or time)."""
    s, t, h = parse(label)
    pos = (STOP_ORDER.index(s), TARGET_ORDER.index(t), TIME_ORDER.index(h))
    out = []
    for other in labels:
        if other == label:
            continue
        o = parse(other)
        opos = (STOP_ORDER.index(o[0]), TARGET_ORDER.index(o[1]), TIME_ORDER.index(o[2]))
        if sum(abs(a - b) for a, b in zip(pos, opos)) == 1:
            out.append(other)
    return out


def region_table(res):
    """For each candidate: its worst edge (both segments) and the worst edge across it + its neighbours."""
    wide = res.pivot(index="config", columns="segment", values="excess_cagr")
    trades_is = res[res["segment"] == "in_sample"].set_index("config")["trades"]
    own_floor = wide[["in_sample", "validation"]].min(axis=1)
    rows = []
    for c in wide.index:
        if c == DRIFT_CORNER or trades_is[c] < 100:
            continue
        nb = neighbours(c, list(wide.index))
        floors = own_floor[[c, *nb]]
        rows.append({"config": c, "own_floor": own_floor[c], "region_floor": floors.min(),
                     "region_median": floors.median(), "n_neighbours": len(nb),
                     "weakest": floors.idxmin()})
    return pd.DataFrame(rows).sort_values(["region_floor", "region_median"], ascending=False)


def write_report(res, rate, seg):
    P, N = report.pct, report.num
    sp = data.splits()
    lines = ["# Exit-config study (random entries — controls only)", "",
             "Every row is random entries — no entry rule — exited only by that row's stop / target / time rule. "
             "Differences between rows come purely from the exits, not from any strategy. Nothing here used a "
             "strategy's results.", "",
             f"- Universe: S&P 500 + Nasdaq-100 ({len(UNIVERSE)} stocks). Random entries, on average "
             f"{ENTRIES_PER_DAY} candidates a day, ranked randomly; sizing as the live bot ($2,000, 15% per "
             "position, no buy past the balance).",
             f"- {SEEDS} seeds per config per segment; figures are medians across seeds.",
             "- Costs: conservative (0.1% fills, 0.3% on intraday stops). Same-bar stop+target: stop first.",
             "- **Judged against exposure-matched equal weight**: the equal-weight universe held at the config's "
             "own average exposure (share of capital invested), the rest in cash at 0%. *Edge* = the config's "
             "annual return minus that benchmark's. This removes the advantage a config gets just from being "
             "invested more of the time.",
             f"- **{DRIFT_CORNER}** never sells (a random ~6-stock buy-and-hold). It's shown as the drift "
             "reference, not a candidate.",
             "- Breakeven win rate = |avg loss| / (avg win + |avg loss|).",
             "- Not counted as discovery trials. "
             f"In-sample {seg['in_sample'][0]:%Y-%m-%d} – {seg['in_sample'][1]:%Y-%m-%d}; validation "
             f"{seg['validation'][0]:%Y-%m-%d} – {seg['validation'][1]:%Y-%m-%d}. Holdout ({sp['holdout_start']} on) "
             "not used.", ""]

    reg = region_table(res)
    lines += ["## Robust regions", "",
              "For each candidate config: its *floor* is its worse edge of the two segments; its *region floor* is "
              "the worst floor among itself and its grid neighbours (one step on one axis — stop 1.8% → 3% → "
              "1.5x ATR → none, target 4% → 8% → none, time 5d → 10d → none). A high region floor means the config "
              "and everything next to it held up in both segments, so the result doesn't hinge on one lucky "
              "parameter choice. Candidates need 100+ in-sample trades; the drift corner is excluded.", ""]
    lines += report.md_table(["Config", "Own floor", "Region floor", "Region median", "Neighbours", "Weakest in region"],
                             [[r.config, P(r.own_floor, digits=1), P(r.region_floor, digits=1),
                               P(r.region_median, digits=1), r.n_neighbours, r.weakest]
                              for r in reg.itertuples()]) + [""]

    for seg_name in ("in_sample", "validation"):
        sub = res[res["segment"] == seg_name].sort_values("excess_cagr", ascending=False)
        lines += [f"## {seg_name.replace('_', '-').capitalize()} — all configs, sorted by edge over matched EW", ""]
        lines += report.md_table(
            ["Config", "Trades", "Exposure", "CAGR", "Matched EW CAGR", "Edge (5th–95th)", "Sharpe",
             "Win % / breakeven", "Per trade", "Max DD (matched EW)", "Avg hold", "Slippage % of gross"],
            [[("*" + r.config + " (drift reference)*") if r.config == DRIFT_CORNER else r.config,
              f"{r.trades:.0f}", P(r.exposure, False, 0), P(r.cagr, digits=1), P(r.matched_cagr, digits=1),
              f"{P(r.excess_cagr, digits=1)} ({P(r.excess_p05, digits=1)} to {P(r.excess_p95, digits=1)})",
              N(r.sharpe), f"{P(r.win_rate, False, 1)} / {P(r.breakeven, False, 1)}", P(r.per_trade),
              f"{P(r.max_dd, False, 1)} ({P(r.matched_dd, False, 1)})", N(r.hold, 1), P(r.slip_share, False, 0)]
             for r in sub.itertuples()]) + [""]
    (report.REPORTS / "exit_configs.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
