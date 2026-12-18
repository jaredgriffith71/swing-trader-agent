"""
Reporting: analysis helpers and the markdown report writers.

Pass/fail rules (fixed in advance, applied the same way to every strategy):

  Baselines (in-sample)
    random entry  per-trade return above the 95th percentile of the strategy's
                  own random-entry-with-same-exits distribution
    equal weight  Sharpe above the equal-weight universe's Sharpe
    SPY           Sharpe above buy-and-hold SPY's Sharpe
  Robustness
    >= 100 in-sample trades
    >= 60% of rolling 6-month windows profitable (in-sample)
    >= 50% of parameter combinations with positive per-trade return
    best variant's grid neighbours: median per-trade return > 0
    validation: per-trade return > 0 and Sharpe > 0
  Luck (multiple testing)
    in-sample per-trade return above the expected BEST of N random-entry
    draws (and above zero), N = cumulative discovery trials so far. Expected best-of-N uses a
    normal fit to the random-entry distribution: mean + sd * z(N), with
    z(N) = Phi^-1((N - 0.375) / (N + 0.25)).
  Verdict: advance = all of the above; needs work = beats random entry but
  fails something else; drop = doesn't beat random entry.

Everything is ranked and judged at the conservative cost setting (0.3% on
intraday stop fills); the 0.1%-stop sensitivity is shown alongside, not used.
"""

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

import benchmarks
import data
import engine
import exit_set
import metrics
import trials
from strategies.base import sma
from strategies.controls import RandomEntry, RandomRebalance

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
RESULTS = ROOT / "results"

CONSERVATIVE = engine.Config()                                  # 0.1% fills, 0.3% intraday stops (ranking)
SENSITIVITY  = replace(engine.Config(), stop_slippage=0.001, gap_entry_slippage=0.001)   # 0.1% everywhere (info only)
LOW_COST     = replace(engine.Config(), slippage=0.0003, stop_slippage=0.0015, gap_entry_slippage=0.0003)  # info only
RANDOM_SEEDS = 50

CAVEATS = [
    "Data: Alpaca SIP daily bars (all US exchanges), split- and dividend-adjusted.",
    "Survivorship bias: the universe is today's S&P 500 / Nasdaq-100, so companies that dropped out "
    "(often after big declines) are missing. This flatters buying weakness — mean-reversion results most of all.",
    "Spin-offs and some mergers aren't adjusted in the data (e.g. APTV 2017, EQT 2018) and show up as fake "
    "gaps; trades holding through one are rare but their P&L is not trustworthy.",
    "Costs: 0.1% slippage per fill; 0.3% on stops hit during the day (measured from 131 live stop fills); "
    "gapped stops fill at the open. 0.1%-stop and low-cost (0.03% / 0.15%) runs are shown as information only.",
    "Exits: the locked set (exit_set.json) — A: 10-trading-day time exit; B: A plus a 1.5x ATR14 stop fixed "
    "at entry. Strategies' own signal exits are off under the set; rebalance-based strategies are exempt.",
    "Sizing matches the live bot: $2,000 per strategy, 15% of realized balance per position, "
    "no buy past the balance (about 6 positions).",
]


# ── segments ──────────────────────────────────────────────────────────

def segments():
    sp = data.splits()
    vs, hs = pd.Timestamp(sp["validation_start"]), pd.Timestamp(sp["holdout_start"])
    return {"in_sample": (pd.Timestamp(sp["first_day"]), vs - pd.Timedelta(days=1)),
            "validation": (vs, hs - pd.Timedelta(days=1))}


def header(family, n_strategies, n_variants, extra_caveats=()):
    sp = data.splits()
    seg = segments()
    lines = [f"# Family: {family}", "",
             f"Generated {datetime.now():%Y-%m-%d %H:%M}", "",
             "| | |", "|---|---|",
             f"| Strategies | {n_strategies} |",
             f"| Variants tried (this family) | {n_variants} |",
             f"| Cumulative discovery trials | {trials.count()} of {trials.BUDGET} (cap {trials.PER_STRATEGY} per strategy) |",
             f"| In-sample | {seg['in_sample'][0]:%Y-%m-%d} – {seg['in_sample'][1]:%Y-%m-%d} |",
             f"| Validation | {seg['validation'][0]:%Y-%m-%d} – {seg['validation'][1]:%Y-%m-%d} |",
             f"| Holdout | {sp['holdout_start']} – {sp['live_start']}: **locked** "
             f"({len(__import__('holdout').holdout_runs())} runs on record) |",
             "", "**Caveats**", ""] + [f"- {c}" for c in [*CAVEATS, *extra_caveats]] + [""]
    return lines


# ── analysis helpers ──────────────────────────────────────────────────

def rolling_windows(equity: pd.Series, months=6):
    """Share of rolling `months`-month windows (starting each month) with a gain, and the worst one."""
    starts = equity.groupby(equity.index.to_period("M")).head(1).index
    rets = []
    for s in starts:
        e = s + pd.DateOffset(months=months)
        if e > equity.index[-1]:
            break
        window = equity[(equity.index >= s) & (equity.index <= e)]
        rets.append(window.iloc[-1] / window.iloc[0] - 1)
    if not rets:
        return np.nan, np.nan, 0
    rets = np.array(rets)
    return (rets > 0).mean(), rets.min(), len(rets)


def spy_regime(bars):
    spy = bars["close"]["SPY"]
    return spy > sma(spy.to_frame(), 200)["SPY"]


def concentration(result, regime) -> dict:
    t = result.trades
    out = {}
    total = t["pnl"].sum()
    out["top5_share"] = t["pnl"].nlargest(5).sum() / total if total > 0 and len(t) else np.nan
    above = t["entry_date"].map(regime).fillna(False).astype(bool)
    for label, mask in (("spy_above", above), ("spy_below", ~above)):
        sub = t[mask]
        out[f"{label}_trades"] = len(sub)
        out[f"{label}_per_trade"] = sub["pnl_pct"].mean() if len(sub) else np.nan
    half = t["exit_date"].dt.year.astype(str) + "H" + ((t["exit_date"].dt.month > 6) + 1).astype(str)
    out["by_half_year"] = t.groupby(half)["pnl"].sum().round(2).to_dict()
    streak = best = 0
    for p in t.sort_values("exit_date")["pnl"]:
        streak = streak + 1 if p <= 0 else 0
        best = max(best, streak)
    out["longest_losing_streak"] = best
    eq = result.equity
    under = (eq < eq.cummax()).astype(int)
    runs = under.groupby((under != under.shift()).cumsum()).sum()
    out["longest_underwater_days"] = int(runs.max()) if len(runs) else 0
    return out


def trade_quality(result) -> dict:
    t = result.trades
    m = metrics.summarize(result)
    stops = t[t["reason"] == "stop"]
    gross_win = t.loc[t["pnl"] > 0, "pnl"].sum()
    return {"avg_hold_days": m["avg_hold_days"],
            **{k: m[k] for k in ("exit_stop", "exit_target", "exit_signal", "exit_time", "exit_end")},
            "stops_gapped": stops["gapped"].mean() if len(stops) else np.nan,
            "slippage_cost": t["slip_cost"].sum(),
            "slippage_pct_of_gross_profit": t["slip_cost"].sum() / gross_win if gross_win > 0 else np.nan}


def expected_best_of(mu, sd, n) -> float:
    if n < 1 or not np.isfinite(sd):
        return np.nan
    z = NormalDist().inv_cdf((n - 0.375) / (n + 0.25)) if n > 1 else 0.0
    return mu + sd * z


def random_distribution(strategy, bars, start, end, config, seeds=RANDOM_SEEDS):
    """
    The strategy's luck baseline: random entries with its own exits, or — for
    rebalance strategies — random picks of the same number of names from its
    eligible set at the same monthly cadence.
    """
    base_signals = strategy.signals(bars)
    null = RandomRebalance if getattr(strategy, "rebalance", False) else RandomEntry
    rows, results = [], []
    for seed in range(seeds):
        r = engine.run(null(strategy, seed=seed, base_signals=base_signals), bars, start, end, config)
        rows.append(metrics.summarize(r)); results.append(r)
    return pd.DataFrame(rows), results


# ── formatting ────────────────────────────────────────────────────────

def pct(v, signed=True, digits=2):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "—"
    return f"{v:+.{digits}%}" if signed else f"{v:.{digits}%}"


def num(v, digits=2):
    return "—" if v is None or (isinstance(v, float) and not np.isfinite(v)) else f"{v:.{digits}f}"


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out


# ── controls report ───────────────────────────────────────────────────

def controls_report(bars, reference_strategy):
    """reports/family_controls.md: SPY buy-and-hold, equal-weight universe, random entry with the reference's exits."""
    seg = segments()
    regime = spy_regime(bars)
    ref = reference_strategy
    lines = header("controls", 3, f"{RANDOM_SEEDS} random-entry seeds per segment (controls, not counted as trials)")
    lines[0] = "# Controls"

    bench, rand, rand_sens, ref_res = {}, {}, {}, {}
    for name, (a, b) in seg.items():
        bench[name] = {"spy": metrics.equity_stats(benchmarks.spy_buy_hold(bars, a, b)),
                       "ew": metrics.equity_stats(benchmarks.equal_weight(bars, a, b))}
        rand[name] = random_distribution(ref, bars, a, b, CONSERVATIVE)
        rand_sens[name] = random_distribution(ref, bars, a, b, SENSITIVITY)[0]
        ref_res[name] = engine.run(ref, bars, a, b, CONSERVATIVE)
        for i, row in rand[name][0].iterrows():
            trials.log("control", f"random_entry[{ref.name}]", {"seed": i}, name, row.to_dict())
        trials.log("control", "spy_buy_hold", {}, name, bench[name]["spy"])
        trials.log("control", "equal_weight", {}, name, bench[name]["ew"])

    lines += ["## 1. What the controls are", "",
              "- **Buy-and-hold SPY**: $2,000 fully invested in SPY for the whole segment.",
              "- **Equal-weight universe**: $2,000 split equally across every S&P 500 / Nasdaq-100 stock, "
              "rebalanced monthly.",
              f"- **Random entry with {ref.name.split('_')[0]}'s exits**: buys random stocks from the "
              f"{ref.name.split('_')[0]} universe at the same average rate {ref.name} signals, then exits exactly as "
              f"{ref.name.split('_')[0]} does (stop {ref.stop_pct:.1%}, target {ref.target_pct:.0%}, SMA sell "
              f"signal), with the same sizing. Run {RANDOM_SEEDS} times with different random seeds. A strategy has "
              "to beat this to show its entry rule adds anything.", ""]

    lines += ["## 2. Results", ""]
    hdr = ["", "Trades", "Win %", "Per trade", "Total return", "CAGR", "Max DD", "Sharpe"]
    for name in seg:
        a, b = seg[name]
        df = rand[name][0]
        refm = metrics.summarize(ref_res[name])
        rows = [
            ["Buy-and-hold SPY", "—", "—", "—", pct(bench[name]["spy"]["total_return"], digits=1),
             pct(bench[name]["spy"]["cagr"], digits=1), pct(bench[name]["spy"]["max_drawdown"], False, 1),
             num(bench[name]["spy"]["sharpe"])],
            ["Equal-weight universe", "—", "—", "—", pct(bench[name]["ew"]["total_return"], digits=1),
             pct(bench[name]["ew"]["cagr"], digits=1), pct(bench[name]["ew"]["max_drawdown"], False, 1),
             num(bench[name]["ew"]["sharpe"])],
            [f"Random entry, median of {RANDOM_SEEDS}", f"{df['trades'].median():.0f}", pct(df["win_rate"].median(), False, 1),
             pct(df["ret_per_trade_pct"].median()), pct(df["total_return"].median(), digits=1),
             pct(df["cagr"].median(), digits=1), pct(df["max_drawdown"].median(), False, 1), num(df["sharpe"].median())],
            [f"Random entry, 5th–95th pct", "", "",
             f"{pct(df['ret_per_trade_pct'].quantile(.05))} to {pct(df['ret_per_trade_pct'].quantile(.95))}",
             f"{pct(df['total_return'].quantile(.05), digits=1)} to {pct(df['total_return'].quantile(.95), digits=1)}",
             "", "", f"{num(df['sharpe'].quantile(.05))} to {num(df['sharpe'].quantile(.95))}"],
            [f"Random entry, median at 0.1% stop cost (sensitivity)", f"{rand_sens[name]['trades'].median():.0f}",
             pct(rand_sens[name]["win_rate"].median(), False, 1), pct(rand_sens[name]["ret_per_trade_pct"].median()),
             pct(rand_sens[name]["total_return"].median(), digits=1), pct(rand_sens[name]["cagr"].median(), digits=1),
             pct(rand_sens[name]["max_drawdown"].median(), False, 1), num(rand_sens[name]["sharpe"].median())],
            [f"*Reference: {ref.name} itself*", f"{refm['trades']:.0f}", pct(refm["win_rate"], False, 1),
             pct(refm["ret_per_trade_pct"]), pct(refm["total_return"], digits=1), pct(refm["cagr"], digits=1),
             pct(refm["max_drawdown"], False, 1), num(refm["sharpe"])],
        ]
        lines += [f"### {name.replace('_', '-').capitalize()} ({a:%Y-%m-%d} – {b:%Y-%m-%d})", ""]
        lines += md_table(hdr, rows) + [""]
        p95 = df["ret_per_trade_pct"].quantile(.95)
        verdict = "beats" if refm["ret_per_trade_pct"] > p95 else "does **not** beat"
        lines += [f"{ref.name} {verdict} random entry with its own exits here "
                  f"({pct(refm['ret_per_trade_pct'])} per trade vs the random 95th percentile of {pct(p95)}).", ""]

    lines += ["## 3. The luck bar: expected best of N random strategies", "",
              "If you try N strategies that are really just random entries, the best one will look this good "
              "by chance alone (in-sample per-trade return, normal fit to the random-entry runs). As the trial "
              "count grows, a real strategy has to clear a higher bar.", ""]
    df = rand["in_sample"][0]
    mu, sd = df["ret_per_trade_pct"].mean(), df["ret_per_trade_pct"].std()
    lines += md_table(["Trials (N)", "Expected best per-trade return"],
                      [[n, pct(expected_best_of(mu, sd, n), digits=3)] for n in (1, 10, 50, 100, 500, 1000)]) + [""]
    lines += [f"Random-entry in-sample per-trade return: mean {pct(mu, digits=3)}, sd {pct(sd, False, 3)} "
              f"across {RANDOM_SEEDS} seeds.", ""]

    lines += ["## 4. Robustness and regime (random entry, pooled across seeds)", ""]
    rows = []
    for name in seg:
        res = rand[name][1]
        win = [rolling_windows(r.equity) for r in res]
        conc = [concentration(r, regime) for r in res]
        rows.append([name.replace("_", "-"), pct(np.nanmean([w[0] for w in win]), False, 0),
                     pct(np.nanmedian([w[1] for w in win]), digits=1),
                     pct(np.nanmean([c["spy_above_per_trade"] for c in conc])),
                     pct(np.nanmean([c["spy_below_per_trade"] for c in conc])),
                     f"{np.median([c['longest_losing_streak'] for c in conc]):.0f}",
                     f"{np.median([c['longest_underwater_days'] for c in conc]):.0f}"])
    lines += md_table(["Segment", "6-mo windows profitable", "Worst 6-mo window (median)",
                       "Per trade, SPY above SMA200", "Per trade, SPY below SMA200",
                       "Longest losing streak (median)", "Longest underwater, days (median)"], rows) + [""]

    lines += ["## 5. Trade quality (random entry, pooled across seeds)", ""]
    rows = []
    for name in seg:
        q = pd.DataFrame([trade_quality(r) for r in rand[name][1]]).mean()
        rows.append([name.replace("_", "-"), num(q["avg_hold_days"], 1), pct(q["exit_stop"], False, 0),
                     pct(q["exit_target"], False, 0), pct(q["exit_signal"], False, 0), pct(q["exit_end"], False, 0),
                     pct(q["stops_gapped"], False, 0), pct(q["slippage_pct_of_gross_profit"], False, 0)])
    lines += md_table(["Segment", "Avg hold (days)", "Stop", "Target", "Signal", "End of data",
                       "Stops that gapped", "Slippage as % of gross profit"], rows) + [""]

    lines += ["## 6. What this means", "",
              *_controls_takeaways(bench, rand, ref_res), ""]
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "family_controls.md").write_text("\n".join(lines))
    _save(RESULTS / "controls.json", {
        name: {"spy": bench[name]["spy"], "ew": bench[name]["ew"],
               "random": rand[name][0].describe().to_dict()} for name in seg})
    return lines


def _controls_takeaways(bench, rand, ref_res):
    out = []
    for name in ("in_sample", "validation"):
        df = rand[name][0]
        spy, ew = bench[name]["spy"], bench[name]["ew"]
        out.append(f"- **{name.replace('_', '-').capitalize()}:** SPY returned {pct(spy['cagr'], digits=1)} a year "
                   f"(Sharpe {num(spy['sharpe'])}), equal weight {pct(ew['cagr'], digits=1)} (Sharpe {num(ew['sharpe'])}). "
                   f"Random entries with A1's exits made a median {pct(df['cagr'].median(), digits=1)} a year "
                   f"(Sharpe {num(df['sharpe'].median())}), {pct(df['ret_per_trade_pct'].median())} per trade.")
    out.append("- These are the bars every strategy is measured against: it has to beat its own random-entry "
               "distribution (entry skill), and match or beat the two buy-and-hold benchmarks on Sharpe "
               "(otherwise holding the index would have been better).")
    return out


# ── family report ─────────────────────────────────────────────────────

def evaluate_family(family, strategy_classes, bars, log_trials=True):
    """
    Run every variant of every strategy on in-sample and validation. Non-rebalance
    strategies run under each locked exit config (A and B) — one trial each — with
    their own exits switched off; rebalance strategies run once with their own exits.
    """
    seg = segments()
    regime = spy_regime(bars)
    bench = {name: {"spy": metrics.equity_stats(benchmarks.spy_buy_hold(bars, a, b)),
                    "ew": metrics.equity_stats(benchmarks.equal_weight(bars, a, b))} for name, (a, b) in seg.items()}
    if log_trials and family not in trials.NON_TRIAL_FAMILIES:     # whole family must fit before anything runs
        trials.check_budget([(cls.name, {**p, "exit": label}) for cls in strategy_classes
                             for p in cls.grid() for label in exit_set.labels_for(cls)])
    evals = []
    for cls in strategy_classes:
        variants = []
        for params in cls.grid():
            for label in exit_set.labels_for(cls):
                s = exit_set.apply(cls(**params), label)
                row = {"params": params, "exit": label, "strategy": s}
                for name, (a, b) in seg.items():
                    res = engine.run(s, bars, a, b, CONSERVATIVE)
                    row[name] = res
                    row[f"{name}_m"] = metrics.summarize(res)
                    if log_trials:
                        trials.log(family, cls.name, {**params, "exit": label}, name, row[f"{name}_m"])
                variants.append(row)
        best = max(variants, key=lambda v: (v["in_sample_m"]["trades"] >= 100, v["in_sample_m"]["ret_per_trade_pct"]))
        s = best["strategy"]
        for tag, cfg in (("sens", SENSITIVITY), ("low", LOW_COST)):          # information only
            for name, (a, b) in seg.items():
                best[f"{name}_{tag}_m"] = metrics.summarize(engine.run(s, bars, a, b, cfg))
        ref = None
        if not cls.rebalance:                                                 # live bracket: reference only
            r = exit_set.live_bracket(cls(**best["params"]))
            ref = {name: metrics.summarize(engine.run(r, bars, a, b, CONSERVATIVE)) for name, (a, b) in seg.items()}
        a, b = seg["in_sample"]
        rand_df, _ = random_distribution(s, bars, a, b, CONSERVATIVE)
        evals.append({"cls": cls, "variants": variants, "best": best, "random": rand_df, "reference": ref,
                      "neighbours": _neighbours(cls, variants, best), "regime": regime,
                      "bench": _screened_bench(bars, seg, bench) if cls.screened else bench})
    return evals, bench


_screened_cache = {}


def _screened_bench(bars, seg, bench):
    """SPY as usual; equal weight over the screened pool, re-screened at each monthly rebalance."""
    key = id(bars["close"])
    if key not in _screened_cache:
        from screen import dollar_volume_screen
        pool = dollar_volume_screen(bars)
        _screened_cache.clear()
        _screened_cache[key] = {
            name: {"spy": bench[name]["spy"],
                   "ew": metrics.equity_stats(benchmarks.equal_weight(bars, a, b, symbols=list(pool.columns), pool=pool))}
            for name, (a, b) in seg.items()}
    return _screened_cache[key]


def ex_top5_pnl(result) -> float:
    """P&L of a run's trades excluding its 5 most profitable."""
    t = result.trades
    return float(t["pnl"].sum() - t["pnl"].nlargest(5).sum()) if len(t) else 0.0


def is_stock_strategy(cls) -> bool:
    import universe as U
    return any(s in set(U.STOCKS) for s in cls.universe)


def _neighbours(cls, variants, best):
    """In-sample per-trade returns of variants one grid step from the best (same exit config)."""
    keys = list(cls.PARAM_GRID)
    def idx(p):
        return tuple(cls.PARAM_GRID[k].index(p[k]) for k in keys)
    b = idx(best["params"])
    return [v["in_sample_m"]["ret_per_trade_pct"] for v in variants
            if v["exit"] == best["exit"] and sum(abs(x - y) for x, y in zip(idx(v["params"]), b)) == 1]


NOT_ELIGIBLE = "not eligible (upper bound)"
STATUS_TEXT = {
    "clean": "**clean test** — ETFs, no survivorship bias",
    "upper bound": "**upper bound** — today's index members; real results would be lower; not eligible",
    "screened": "**screened** — entries only from that day's top 200 by 60-day dollar volume; most "
                "index-membership look-ahead removed, not all; eligible, flagged",
    "": "unscreened stock universe",
}
CHECK_LABELS = {"beats_random": "doesn't beat random entry", "beats_ew": "Sharpe below equal weight",
                "beats_spy": "Sharpe below SPY", "min_trades": "under 100 trades",
                "rolling_windows": "under 60% of 6-month windows profitable",
                "param_share": "under half of parameter combos profitable",
                "neighbours": "neighbouring parameters lose money", "validation": "loses money in validation",
                "survives_luck": "indistinguishable from luck",
                "ex_top5": "P&L negative without its top 5 trades"}


def verdict_line(name, j_verdict, underlying, failed):
    reason = "passes every check" if not failed else "; ".join(failed)
    if j_verdict == NOT_ELIGIBLE:
        return f"- **{name}: {NOT_ELIGIBLE}** — would otherwise be *{underlying}*: {reason}."
    return f"- **{name}: {j_verdict}** — {reason}."


def judge(ev, bench, n_trials):
    bench = ev.get("bench", bench)
    best, rand = ev["best"], ev["random"]
    m, vm = best["in_sample_m"], best["validation_m"]
    p95 = rand["ret_per_trade_pct"].quantile(.95)
    luck_bar = expected_best_of(rand["ret_per_trade_pct"].mean(), rand["ret_per_trade_pct"].std(), max(n_trials, 1))
    share_profitable = np.mean([v["in_sample_m"]["ret_per_trade_pct"] > 0 for v in ev["variants"]])
    win_share, worst, _ = rolling_windows(best["in_sample"].equity)
    checks = {
        "beats_random": m["ret_per_trade_pct"] > p95,
        "beats_ew": m["sharpe"] > bench["in_sample"]["ew"]["sharpe"],
        "beats_spy": m["sharpe"] > bench["in_sample"]["spy"]["sharpe"],
        "min_trades": m["trades"] >= 100,
        "rolling_windows": win_share >= 0.60,
        "param_share": share_profitable >= 0.50,
        "neighbours": (np.median(ev["neighbours"]) > 0) if ev["neighbours"] else True,
        "validation": vm["ret_per_trade_pct"] > 0 and vm["sharpe"] > 0,
        # a losing strategy never "survives": the bar is at least break-even
        "survives_luck": m["ret_per_trade_pct"] > max(luck_bar, 0.0),
        # disqualifying check for stock strategies: P&L without the top 5 trades positive in both segments
        "ex_top5": (not is_stock_strategy(ev["cls"])) or
                   (ex_top5_pnl(best["in_sample"]) > 0 and ex_top5_pnl(best["validation"]) > 0),
    }
    if not checks["beats_random"]:
        underlying = "drop"
    elif all(checks.values()):
        underlying = "advance"
    else:
        underlying = "needs work"
    # DISCOVERY_PLAN.md: upper-bound (survivorship) strategies can't be finalists, whatever they score
    verdict = NOT_ELIGIBLE if ev["cls"].survivorship == "upper bound" else underlying
    return {"checks": checks, "p95": p95, "luck_bar": luck_bar, "share_profitable": share_profitable,
            "win_share": win_share, "worst_window": worst, "verdict": verdict, "underlying": underlying}


EXIT_PARAMS = {"stop_pct", "target_pct", "max_hold_days", "stop_atr_mult"}


def _params_label(variant):
    """Entry params plus the exit config; a strategy's own exit params are hidden when the set overrides them."""
    shown = {k: v for k, v in variant["params"].items() if variant["exit"] == "own" or k not in EXIT_PARAMS}
    return (json.dumps(shown) if shown else "defaults") + f", exit {variant['exit']}"


DV_TOP = 200


def validity_section(judged, bars):
    """
    Section 9 — post-hoc validity checks. Per DISCOVERY_PLAN.md these may disqualify a
    strategy (a decision taken at review) but never rescue one; they don't change verdicts here.
    """
    import universe as U
    stocks = [c for c in bars["close"].columns if c in set(U.STOCKS)]
    dv = (bars["close"] * bars["volume"]).reindex(columns=stocks).rolling(60, min_periods=60).mean()
    dv_rank = dv.rank(axis=1, ascending=False, method="min")
    dates = bars["close"].index
    out = ["## 9. Validity checks (can disqualify at review, never rescue)", "",
           f"Top 5 trades of each best variant, the P&L left without them, and how many of the top 5 were inside "
           f"the top {DV_TOP} stocks by trailing 60-day dollar volume on their signal day (a proxy for being a "
           "large, liquid index member at the time — stocks that only joined the indexes later usually fail it). "
           "ETF strategies show — for the screen.", ""]
    rows = []
    for ev, _ in judged:
        for seg_name in ("in_sample", "validation"):
            t = ev["best"][seg_name].trades
            if t.empty:
                continue
            top = t.sort_values("pnl", ascending=False).head(5)
            passed = checked = 0
            for x in top.itertuples():
                if x.symbol in dv_rank.columns:
                    checked += 1
                    sig = dates[max(dates.get_loc(x.entry_date) - 1, 0)]
                    rk = dv_rank.at[sig, x.symbol]
                    passed += bool(pd.notna(rk) and rk <= DV_TOP)
            total = t["pnl"].sum()
            rows.append([ev["cls"].name if seg_name == "in_sample" else "", seg_name.replace("_", "-"),
                         ", ".join(f"{x.symbol} {x.pnl_pct:+.0%}" for x in top.itertuples()),
                         pct(top["pnl"].sum() / total, False, 0) if total > 0 else "—",
                         f"${total - top['pnl'].sum():,.0f} over {len(t) - len(top)}",
                         f"{passed}/{checked}" if checked else "—"])
    out += md_table(["Strategy", "Segment", "Top 5 trades", "Share of P&L", "P&L without top 5",
                     f"Top 5 in DV top {DV_TOP} (of those rankable)"], rows) + [""]
    return out


def family_report(family, strategy_classes, bars, log_trials=True, title_note="", extra_caveats=(),
                  extra_sections=None):
    evals, bench = evaluate_family(family, strategy_classes, bars, log_trials)
    n_trials = trials.count()
    n_variants = sum(len(e["variants"]) for e in evals)          # params x exit configs = trials
    lines = header(family, len(evals), n_variants, extra_caveats)
    if title_note:
        lines[1:1] = ["", title_note]
    judged = [(ev, judge(ev, bench, n_trials)) for ev in evals]
    yes = lambda b: "pass" if b else "**fail**"

    if any(ev["cls"].survivorship for ev, _ in judged):
        lines += ["## Survivorship status", ""]
        lines += md_table(["Strategy", "Universe", "Status"],
                          [[ev["cls"].name, f"{len(ev['cls'].universe)} symbols",
                            STATUS_TEXT[ev["cls"].survivorship]]
                           for ev, _ in judged]) + [""]
    null_note = ("random picks of the same number of names from the same eligible set at the same monthly "
                 "cadence" if all(ev["cls"].rebalance for ev, _ in judged) else
                 "random entries with the same exits" if not any(ev["cls"].rebalance for ev, _ in judged) else
                 "random picks (rebalance strategies) or random entries with the same exits (others)")

    lines += ["## 2. Baselines (in-sample, best variant)", "", f"Random baseline: {null_note}, {RANDOM_SEEDS} seeds.", ""]
    rows = []
    for ev, j in judged:
        m = ev["best"]["in_sample_m"]
        rows.append([ev["cls"].name, pct(m["ret_per_trade_pct"]), pct(j["p95"]), yes(j["checks"]["beats_random"]),
                     num(m["sharpe"]), num(ev["bench"]["in_sample"]["ew"]["sharpe"]), yes(j["checks"]["beats_ew"]),
                     num(ev["bench"]["in_sample"]["spy"]["sharpe"]), yes(j["checks"]["beats_spy"])])
    lines += md_table(["Strategy", "Per trade", "Random 95th pct", "vs random", "Sharpe",
                       "Equal-weight Sharpe", "vs EW", "SPY Sharpe", "vs SPY"], rows) + [""]
    lines += ["**Reference to beat — the live bot's 1.8% / 4% bracket** on the same entries (never a candidate, "
              "not a trial, not part of the verdict):", ""]
    rows = []
    for ev, _ in judged:
        ref, m = ev["reference"], ev["best"]["in_sample_m"]
        if ref is None:
            continue                                   # rebalance strategies have no bracket to compare
        rows.append([ev["cls"].name, f"{pct(m['ret_per_trade_pct'])} / {num(m['sharpe'])}",
                     f"{pct(ref['in_sample']['ret_per_trade_pct'])} / {num(ref['in_sample']['sharpe'])}",
                     f"{pct(ref['validation']['ret_per_trade_pct'])} / {num(ref['validation']['sharpe'])}",
                     "beats it" if m["sharpe"] > ref["in_sample"]["sharpe"] else "**doesn't beat it**"])
    lines += (md_table(["Strategy", "Best variant IS (per trade / Sharpe)", "Live bracket IS", "Live bracket validation",
                        "In-sample"], rows) if rows else ["_Not applicable — every strategy here is rebalance-based "
                                                          "with its own exits._"]) + [""]

    lines += ["## 3. Best variant per strategy", "",
              "Conservative costs (used for ranking). In brackets: 0.1%-stop / low-cost (0.03% fills, 0.15% intraday "
              "stops) — information only. Turnover = trades per year.", ""]
    rows = []
    for ev, _ in judged:
        b = ev["best"]
        for seg_name in ("in_sample", "validation"):
            m, sm, lm = b[f"{seg_name}_m"], b[f"{seg_name}_sens_m"], b[f"{seg_name}_low_m"]
            rows.append([ev["cls"].name if seg_name == "in_sample" else "",
                         _params_label(b) if seg_name == "in_sample" else "",
                         seg_name.replace("_", "-"), f"{m['trades']:.0f}", f"{m['trades_per_year']:.0f}",
                         num(m["avg_hold_days"], 1), pct(m["win_rate"], False, 1),
                         f"{pct(m['avg_win_pct'])} / {pct(m['avg_loss_pct'])}",
                         f"{pct(m['total_return'], digits=1)} ({pct(sm['total_return'], digits=1)} / "
                         f"{pct(lm['total_return'], digits=1)})",
                         pct(m["max_drawdown"], False, 1),
                         f"{pct(m['ret_per_trade_pct'])} ({pct(sm['ret_per_trade_pct'])} / {pct(lm['ret_per_trade_pct'])})"])
    lines += md_table(["Strategy", "Params", "Segment", "Trades", "Turnover", "Avg hold (days)", "Win %",
                       "Avg win / loss", "Return", "Max DD", "Per trade"], rows) + [""]

    lines += ["## 4. Robustness (all variants: parameter combos x exit configs)", ""]
    rows = []
    for ev, j in judged:
        rets = [v["in_sample_m"]["ret_per_trade_pct"] for v in ev["variants"]]
        rows.append([ev["cls"].name, pct(j["share_profitable"], False, 0), pct(max(rets)), pct(float(np.median(rets))),
                     pct(float(np.median(ev["neighbours"]))) if ev["neighbours"] else "—",
                     pct(j["win_share"], False, 0), pct(j["worst_window"], digits=1)])
    lines += md_table(["Strategy", "Param combos profitable", "Best per trade", "Median per trade",
                       "Neighbours' median", "6-mo windows profitable", "Worst 6-mo window"], rows) + [""]

    lines += ["## 5. Concentration and regime (best variant, in-sample)", ""]
    rows = []
    for ev, _ in judged:
        c = concentration(ev["best"]["in_sample"], ev["regime"])
        halves = c["by_half_year"]
        worst_half = min(halves, key=halves.get) if halves else "—"
        rows.append([ev["cls"].name, pct(c["top5_share"], False, 0),
                     f"{pct(c['spy_above_per_trade'])} ({c['spy_above_trades']})",
                     f"{pct(c['spy_below_per_trade'])} ({c['spy_below_trades']})",
                     f"{sum(v > 0 for v in halves.values())}/{len(halves)}",
                     f"{worst_half} (${halves.get(worst_half, 0):,.0f})" if halves else "—",
                     c["longest_losing_streak"], c["longest_underwater_days"]])
    lines += md_table(["Strategy", "Profit from top 5 trades", "Per trade, SPY > SMA200 (n)",
                       "Per trade, SPY < SMA200 (n)", "Half-years profitable", "Worst half-year",
                       "Longest losing streak", "Longest underwater (days)"], rows) + [""]

    lines += ["## 6. Trade quality (best variant, in-sample)", ""]
    rows = []
    for ev, _ in judged:
        q = trade_quality(ev["best"]["in_sample"])
        rows.append([ev["cls"].name, num(q["avg_hold_days"], 1), f"{ev['best']['in_sample_m']['trades_per_year']:.0f}",
                     " / ".join(pct(q[k], False, 0) for k in ("exit_stop", "exit_target", "exit_signal", "exit_time")),
                     pct(q["stops_gapped"], False, 0), pct(q["slippage_pct_of_gross_profit"], False, 0)])
    lines += md_table(["Strategy", "Avg hold (days)", "Turnover (trades/yr)", "Exits: stop / target / signal / time",
                       "Stops that gapped", "Slippage as % of gross profit"], rows) + [""]

    lines += ["## 7. Multiple-testing adjustment", "",
              f"Trials in this family: {n_variants} (A/B strategies: each parameter combo counts twice; "
              "own-exit strategies: once). " +
              f"Cumulative discovery trials: {n_trials}. "
              "Luck bar = expected best in-sample per-trade return of that many random-baseline strategies "
              "(each strategy's own null distribution), and never below break-even.", ""]
    rows = [[ev["cls"].name, pct(ev["best"]["in_sample_m"]["ret_per_trade_pct"], digits=3),
             pct(max(j["luck_bar"], 0.0), digits=3),
             "survives" if j["checks"]["survives_luck"] else "indistinguishable from luck"] for ev, j in judged]
    lines += md_table(["Strategy", "Per trade", "Luck bar", "Verdict"], rows) + [""]

    lines += ["## 8. Verdicts", ""]
    for ev, j in judged:
        failed = [CHECK_LABELS[k] for k, v in j["checks"].items() if not v]
        lines.append(verdict_line(ev["cls"].name, j["verdict"], j["underlying"], failed))
    lines.append("")
    lines += validity_section(judged, bars)
    if extra_sections:                       # descriptive add-ons; never change verdicts
        lines += extra_sections(judged, bars)

    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"family_{family}.md").write_text("\n".join(lines))
    _save(RESULTS / f"family_{family}.json", [
        {"strategy": ev["cls"].name, "params": {**ev["best"]["params"], "exit": ev["best"]["exit"]}, "verdict": j["verdict"],
         "underlying_verdict": j["underlying"],
         "checks": j["checks"], "in_sample": ev["best"]["in_sample_m"], "validation": ev["best"]["validation_m"],
         "win_share": j["win_share"], "share_profitable": j["share_profitable"],
         "survivorship": ev["cls"].survivorship} for ev, j in judged])
    leaderboard()
    return lines


# ── leaderboard ───────────────────────────────────────────────────────

def leaderboard():
    """
    reports/leaderboard.md. Ranked: strategies that passed every baseline and robustness
    check AND are eligible. Upper-bound (survivorship) strategies that passed are listed
    separately, marked, and never ranked — they can't be finalists.
    """
    ranked, ineligible = [], []
    for f in sorted(RESULTS.glob("family_*.json")):
        family = f.stem.removeprefix("family_")
        if family == "validation":
            continue
        for r in json.loads(f.read_text()):
            c = r["checks"]
            baseline = c["beats_random"] and c["beats_ew"] and c["beats_spy"]
            robust = all(c.get(k, True) for k in ("min_trades", "rolling_windows", "param_share", "neighbours",
                                                  "validation", "ex_top5"))
            if baseline and robust and c["survives_luck"]:     # DISCOVERY_PLAN.md: luck check required
                (ineligible if r.get("survivorship") == "upper bound" else ranked).append((family, r))
    key = lambda fr: (fr[1]["win_share"], fr[1]["share_profitable"], fr[1]["validation"]["ret_per_trade_pct"])
    ranked.sort(key=key, reverse=True)
    ineligible.sort(key=key, reverse=True)

    def row(fam, r, rank):
        return [rank, fam, r["strategy"], json.dumps(r["params"]), r.get("survivorship") or "—",
                "survives",
                pct(r["win_share"], False, 0), pct(r["share_profitable"], False, 0),
                pct(r["in_sample"]["ret_per_trade_pct"]), pct(r["validation"]["ret_per_trade_pct"])]
    hdr = ["#", "Family", "Strategy", "Params", "Status", "Luck check", "6-mo windows", "Combos profitable",
           "In-sample per trade", "Validation per trade"]

    lines = ["# Leaderboard", "", f"Cumulative discovery trials: **{trials.count()}** of {trials.BUDGET}", "",
             "## Ranked survivors (eligible as finalists)", "",
             "Passed every baseline and robustness check and the luck check. Ranked by share of profitable "
             "6-month windows, then share "
             "of profitable parameter combos, then validation per-trade return. Finalists (at most 3) are chosen "
             "from this table after Phase 5. Holdout: locked.", ""]
    lines += md_table(hdr, [row(f, r, i + 1) for i, (f, r) in enumerate(ranked)]) if ranked else ["_No survivors yet._"]
    lines += ["", "## Passed the checks but not eligible (upper bound — survivorship)", "",
              "Stock-universe results on today's index members. Shown for the record; never ranked, never finalists.", ""]
    lines += md_table(hdr, [row(f, r, "—") for f, r in ineligible]) if ineligible else ["_None._"]
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "leaderboard.md").write_text("\n".join(lines) + "\n")


def _save(path, obj):
    path.parent.mkdir(exist_ok=True)
    def conv(o):
        if isinstance(o, (np.floating, np.integer)): return o.item()
        if isinstance(o, (np.bool_,)): return bool(o)
        if isinstance(o, pd.Timestamp): return str(o)
        raise TypeError(type(o))
    path.write_text(json.dumps(obj, indent=2, default=conv))


def holdout_final(*_args, **_kw):
    raise PermissionError("reports/holdout_final.md is only generated when the user triggers the one-time holdout run.")
