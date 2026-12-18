"""
Engine check: run the daily A1/D1 approximations over the live bot's trading
period and compare with its actual A1/D1 trades. Writes reports/engine_validation.md.

Needs PUB_DB_URL (the Postgres public URL) to read live trades:
    railway run -- env PUB_DB_URL=... .venv/bin/python validate_live.py
"""

import os
import subprocess
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg2

import data
import engine
import metrics
import trials
from strategies.sma_trend import A1Daily, D1Daily

ROOT = Path(__file__).resolve().parent
LIVE_NAMES = {"A1_daily": "A1_sector_sma200", "D1_daily": "D1_nasdaq100_sma200"}


def live_trades():
    c = psycopg2.connect(os.environ["PUB_DB_URL"]); c.set_session(readonly=True)
    t = pd.read_sql("""SELECT strategy, symbol, status, entry_price, exit_price, pnl, pnl_pct,
                              entry_at, exit_at, reason, fill_reconciled
                       FROM trades WHERE strategy IN %(s)s""", c, params={"s": tuple(LIVE_NAMES.values())})
    restart = pd.read_sql("SELECT MIN(taken_at) AS t FROM strategy_baselines WHERE label='restart'", c)["t"][0]
    c.close()
    return t, pd.Timestamp(restart)


def live_reason(r):
    r = (r or "").lower()
    if r.startswith("stop loss"): return "stop"
    if r.startswith("take profit"): return "target"
    if r.startswith("sma sell"): return "signal"
    if r.startswith("closed to bring"): return "forced"
    if "stale" in r: return "stale"
    return "other"


def live_summary(t, start, end):
    t = t[(t["entry_at"] >= start) & (t["entry_at"] <= end)]
    closed = t[(t["status"] == "closed") & t["exit_price"].notna() & t["entry_price"].notna()].copy()
    closed["ret"] = closed["exit_price"] / closed["entry_price"] - 1
    closed["kind"] = closed["reason"].map(live_reason)
    closed["hold"] = (closed["exit_at"] - closed["entry_at"]).dt.total_seconds() / 86400 * (252 / 365)
    w, l = closed[closed["ret"] > 0], closed[closed["ret"] <= 0]
    n = len(closed)
    m = {"trades": n, "win_rate": len(w) / n if n else np.nan,
         "avg_win_pct": w["ret"].mean(), "avg_loss_pct": l["ret"].mean(),
         "ret_per_trade_pct": closed["ret"].mean() if n else np.nan,
         "total_return": np.nan, "max_drawdown": np.nan,
         "avg_hold_days": closed["hold"].mean() if n else np.nan}
    for k in ("stop", "target", "signal"):
        m[f"exit_{k}"] = (closed["kind"] == k).mean() if n else np.nan
    return m, t


def overlap(live_entries, bt_trades, dates, tol=3):
    """Share of live entries the backtest also entered (same symbol within +/- tol trading days), and vice versa."""
    pos = {d: i for i, d in enumerate(dates)}
    def idx(ts):
        d = pd.Timestamp(ts).normalize()
        return pos.get(d, pos[dates[dates.searchsorted(d)]] if dates.searchsorted(d) < len(dates) else None)
    live = [(s, idx(d)) for s, d in zip(live_entries["symbol"], live_entries["entry_at"])]
    bt = [(s, pos[pd.Timestamp(d)]) for s, d in zip(bt_trades["symbol"], bt_trades["entry_date"])]
    def matched(a, b):
        return sum(any(s == s2 and i is not None and j is not None and abs(i - j) <= tol for s2, j in b)
                   for s, i in a) / len(a) if a else np.nan
    return matched(live, bt), matched(bt, live)


def main():
    bars = data.live_segment()
    sp = data.splits()
    dates = bars["close"].index
    last_day = dates[-1]
    lt, restart = live_trades()
    first_live = lt["entry_at"].min().normalize()

    windows = {
        f"Full live era ({first_live:%b %d} – {last_day:%b %d})": first_live,
        f"Since restart ({restart:%b %d} – {last_day:%b %d})": restart.normalize(),
    }

    lines = [
        "# Engine validation: daily A1/D1 vs. live trades", "",
        f"Generated {datetime.now():%Y-%m-%d %H:%M}. Data: Alpaca SIP daily bars, split/dividend adjusted, "
        f"{sp['symbols']} symbols, {sp['first_day']} – {sp['last_day']}.", "",
        "## What this checks", "",
        "Whether the engine, run on daily bars with the live bot's sizing ($2,000 per strategy, 15% per position, "
        "no buy past the balance), produces trades in the same ballpark as the live A1 and D1 strategies.",
        "It **can't match trade for trade**:",
        "- Live entries fire intraday on 15-minute RSI/volume; the backtest uses daily RSI/volume and buys the next open.",
        "- Live candidates go through Claude's review; the backtest takes every signal.",
        "- Live stops are checked every minute (every 15 before Oct 21); the backtest uses daily high/low.",
        "- Before the Oct 21 restart the live bot had no capital limit (A1 held up to 18 positions), and its exit "
        "prices before then are the booked price, not the actual fill (~0.1–0.2% optimistic).",
        "So compare per-trade shape — win rate, average win/loss, exit mix, hold time — not totals.", "",
        "Live-era bars were read through `data.live_segment()` (logged in backtest/holdout_log.jsonl); holdout bars "
        "were used only as indicator warm-up, with no trades or results computed for the holdout period.", "",
        "## Engine unit tests", "",
    ]
    tests = subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "pytest", "tests", "-q"],
                           cwd=ROOT, capture_output=True, text=True)
    lines += ["```", tests.stdout.strip().splitlines()[-1], "```",
              "Covered: next-open entry, stop at stop price, gap through stop fills at the open, gap through target, "
              "stop-first when a bar touches both, entry-day range counts, signal exit at next open, slippage both "
              "sides, $300 sizing and the 6-position capital limit, slot ranking with name tie-break, sizing from "
              "realized balance, time stop, end-of-data close.", ""]

    for label, start in windows.items():
        lines += [f"## {label}", ""]
        for strat_cls in (A1Daily, D1Daily):
            s = strat_cls()
            res = engine.run(s, bars, start=start, end=last_day)
            bt = metrics.summarize(res)
            trials.log("validation", s.name, s.params, f"live:{start:%Y-%m-%d}", bt)
            live_m, live_entries = live_summary(lt[lt["strategy"] == LIVE_NAMES[s.name]], start, last_day + pd.Timedelta(days=1))
            ov_live, ov_bt = overlap(live_entries, res.trades, dates)
            lines += [f"### {s.name.split('_')[0]}", "",
                      metrics.fmt_table({"Live": live_m, "Backtest (daily)": bt}),
                      f"Symbol/timing overlap (same symbol within ±3 trading days): "
                      f"{ov_live:.0%} of live entries also appear in the backtest; "
                      f"{ov_bt:.0%} of backtest entries also appear live.", ""]

    lines += ["## Same-bar ordering sensitivity (live era)", "",
              "When one daily bar touches both the stop and the target, the engine can't know which came first. "
              "It assumes the stop (conservative). This shows the same live-era runs with target-first instead.", ""]
    for label, start in windows.items():
        rows = {}
        for strat_cls in (A1Daily, D1Daily):
            for order in ("stop_first", "target_first"):
                cfg = engine.Config(same_bar_order=order)
                res = engine.run(strat_cls(), bars, start=start, end=last_day, config=cfg)
                m = metrics.summarize(res)
                rows[f"{strat_cls.name.split('_')[0]}, {order.replace('_', '-')}"] = m
        lines += [f"### {label}", "", metrics.fmt_table(rows), ""]

    lines += ["## Longer history (for context, not a live comparison)", ""]
    for strat_cls in (A1Daily, D1Daily):
        s = strat_cls()
        rows = {}
        for seg, a, b in (("In-sample", sp["first_day"], sp["validation_start"]),
                          ("Validation", sp["validation_start"], sp["holdout_start"])):
            res = engine.run(s, bars, start=a, end=pd.Timestamp(b) - pd.Timedelta(days=1))
            m = metrics.summarize(res)
            trials.log("validation", s.name, s.params, seg.lower(), m)
            rows[f"{seg} ({a[:4]}–{b[:4]})"] = m
        lines += [f"### {s.name.split('_')[0]}", "", metrics.fmt_table(rows), ""]

    out = ROOT / "reports" / "engine_validation.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines))
    print(out.read_text())


if __name__ == "__main__":
    main()
