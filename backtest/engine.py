"""
Daily-bar backtest engine.

Each strategy trades its own sleeve, sized like the live bot:
  - starts with CAPITAL ($2,000)
  - each buy is SIZE_PCT (15%) of the realized balance (starting capital +
    closed-trade P&L), minimum MIN_SIZE ($100)
  - no buy if deployed capital (open positions at cost) + the new position
    would exceed the realized balance — about 6 positions at a time
  - one position per symbol

Fills, in the order they happen on each day:
  1. At the open: positions with an exit signal from yesterday's close sell at
     the open. Positions whose stop (or target) the open already gapped through
     sell at the open price — not the stop price.
  2. At the open: yesterday's entry signals buy at the open, best-ranked first,
     until the capital rule says no. Ties in rank break by symbol name, so the
     result never depends on list order.
  3. During the day (daily high/low): stop hit if low <= stop, target hit if
     high >= target. If one bar touches both, the stop is assumed to come first
     (Config.same_bar_order="target_first" flips that, as a sensitivity only).
     ATR stops (strategy.stop_atr_mult) sit at entry - mult x ATR14 as of the
     signal day's close.
     Entries made at today's open are included (the open is their entry, so only
     the high/low after it counts).
  4. At the close: time stop (max_hold_days), then today's signals are read for
     tomorrow.
Slippage is applied on every fill against us (buys pay up, sells receive less):
`slippage` (0.1%) on every fill, except stops hit during the day, which use
`stop_slippage` (0.3%). That 0.3% is measured from 131 live stop exits since
the Oct 21 restart (measure_live_costs.py): fills on non-gapped stops landed a
mean 0.29% below the stop level. Stops that gap through at the open already
fill at the open here — live those landed within ~0.05% of the open — so they
take the ordinary 0.1% and the gap isn't counted twice. Fixed for all
strategies; not to be tuned to strategy results.
Positions still open at the end are closed at the last close, reason "end".
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class Config:
    capital: float = 2000.0
    size_pct: float = 0.15
    min_size: float = 100.0
    slippage: float = 0.001        # per side, as a fraction of price
    stop_slippage: float = 0.003   # total, on stops hit during the day (not gapped)
    same_bar_order: str = "stop_first"   # or "target_first" (sensitivity only)
    gap_entry_slippage: float = 0.003    # same-day-open (gap-day) entries: opening auctions are wide


@dataclass
class Result:
    trades: pd.DataFrame
    equity: pd.Series
    config: Config
    start: pd.Timestamp
    end: pd.Timestamp
    meta: dict = field(default_factory=dict)


TRADE_COLUMNS = ["symbol", "entry_date", "exit_date", "entry_price", "exit_price", "qty",
                 "cost", "pnl", "pnl_pct", "reason", "gapped", "hold_days", "slip_cost"]


def atr(bars: dict, n: int = 14) -> pd.DataFrame:
    """Average true range (simple n-day mean of true range)."""
    prev = bars["close"].shift(1)
    tr = np.maximum(bars["high"] - bars["low"],
                    np.maximum((bars["high"] - prev).abs(), (bars["low"] - prev).abs()))
    return tr.rolling(n, min_periods=n).mean()


def run(strategy, bars: dict, start=None, end=None, config: Config = None) -> Result:
    """
    Backtest `strategy` on `bars` (wide frames from data.to_wide). Indicators use
    all bars passed in; trades only happen between `start` and `end` (inclusive).
    """
    config = config or Config()
    signals = strategy.signals(bars)

    universe = [s for s in strategy.universe if s in bars["close"].columns]
    dates = bars["close"].index
    start = pd.Timestamp(start) if start is not None else dates[0]
    end = pd.Timestamp(end) if end is not None else dates[-1]
    window = dates[(dates >= start) & (dates <= end)]

    cols = {s: i for i, s in enumerate(universe)}
    O = bars["open"].reindex(columns=universe).to_numpy()
    H = bars["high"].reindex(columns=universe).to_numpy()
    L = bars["low"].reindex(columns=universe).to_numpy()
    C = bars["close"].reindex(columns=universe).to_numpy()
    ent = signals.entries.reindex(index=dates, columns=universe).fillna(False).to_numpy(bool)
    ext = (signals.exits.reindex(index=dates, columns=universe).fillna(False).to_numpy(bool)
           if signals.exits is not None and getattr(strategy, "use_signal_exits", True)
           else np.zeros_like(ent))
    rnk = (signals.rank.reindex(index=dates, columns=universe).to_numpy(float)
           if signals.rank is not None else np.zeros(ent.shape))
    date_pos = {d: i for i, d in enumerate(dates)}

    stop_pct, target_pct = strategy.stop_pct, strategy.target_pct
    atr_mult = getattr(strategy, "stop_atr_mult", None)
    ATR = (atr(bars, getattr(strategy, "stop_atr_period", 14)).reindex(columns=universe).to_numpy()
           if atr_mult else None)
    target_first = config.same_bar_order == "target_first"
    # same-day-open strategies: day t's signal (built from day t's open and earlier data only)
    # fills at day t's own open, paying the gap-open slippage
    same_open = getattr(strategy, "same_day_open", False)
    max_hold = strategy.max_hold_days
    slip = config.slippage

    balance = config.capital       # realized
    positions = {}                 # col -> dict
    trades, equity = [], {}
    pending_entries, pending_exits = [], set()

    def close(col, day, price, reason, gapped=False):
        nonlocal balance
        p = positions.pop(col)
        exit_slip = config.stop_slippage if reason == "stop" and not gapped else slip
        fill = price * (1 - exit_slip)
        pnl = (fill - p["entry_price"]) * p["qty"]
        slip_cost = p["qty"] * (p["entry_price"] * p["entry_slip"] / (1 + p["entry_slip"]) + price * exit_slip)
        balance += pnl
        trades.append({
            "symbol": universe[col], "entry_date": p["entry_date"], "exit_date": day,
            "entry_price": p["entry_price"], "exit_price": fill, "qty": p["qty"],
            "cost": p["cost"], "pnl": pnl, "pnl_pct": fill / p["entry_price"] - 1,
            "reason": reason, "gapped": gapped,
            "hold_days": date_pos[day] - date_pos[p["entry_date"]],
            "slip_cost": slip_cost,
        })

    for day in window:
        i = date_pos[day]

        # 1. exits at the open: signal exits, then gaps through stop/target
        for col in list(positions):
            o = O[i, col]
            if np.isnan(o):
                continue
            p = positions[col]
            if col in pending_exits:
                close(col, day, o, "signal")
            elif p["stop"] is not None and o <= p["stop"]:
                close(col, day, o, "stop", gapped=True)
            elif p["target"] is not None and o >= p["target"]:
                close(col, day, o, "target", gapped=True)
        pending_exits = set()

        # 2. entries at the open
        if same_open:
            cand = [c for c in np.nonzero(ent[i])[0] if c not in positions]
            pending_entries = sorted(cand, key=lambda c: (-(rnk[i, c]) if not np.isnan(rnk[i, c]) else np.inf,
                                                          universe[c]))
        entry_slip = config.gap_entry_slippage if same_open else slip
        for col in pending_entries:
            if col in positions:
                continue
            o = O[i, col]
            if np.isnan(o) or o <= 0:
                continue
            size = balance * config.size_pct
            deployed = sum(p["cost"] for p in positions.values())
            if size < config.min_size or deployed + size > balance:
                break
            entry = o * (1 + entry_slip)
            if atr_mult:
                a = ATR[i - 1, col] if i > 0 else np.nan
                if np.isnan(a):
                    continue                       # can't place the stop — skip the entry
                stop = entry - atr_mult * a
            else:
                stop = entry * (1 - stop_pct) if stop_pct else None
            positions[col] = {
                "entry_date": day, "entry_price": entry, "qty": size / entry, "cost": size,
                "entry_slip": entry_slip, "stop": stop,
                "target": entry * (1 + target_pct) if target_pct else None,
            }
        pending_entries = []

        # 3. stops/targets during the day — stop first if both touched (unless target_first)
        for col in list(positions):
            lo, hi = L[i, col], H[i, col]
            if np.isnan(lo):
                continue
            p = positions[col]
            stop_hit = p["stop"] is not None and lo <= p["stop"]
            target_hit = p["target"] is not None and hi >= p["target"]
            if target_hit and (target_first or not stop_hit):
                close(col, day, p["target"], "target")
            elif stop_hit:
                close(col, day, p["stop"], "stop")

        # 4. time stop at the close, then mark equity and read signals
        if max_hold:
            for col in list(positions):
                if date_pos[day] - date_pos[positions[col]["entry_date"]] >= max_hold and not np.isnan(C[i, col]):
                    close(col, day, C[i, col], "time")
        unrealized = sum((C[i, c] - p["entry_price"]) * p["qty"]
                         for c, p in positions.items() if not np.isnan(C[i, c]))
        equity[day] = balance + unrealized

        pending_exits = {c for c in positions if ext[i, c]}
        cand = np.nonzero(ent[i])[0]
        cand = [c for c in cand if c not in positions]
        # best rank first; NaN ranks last; ties by symbol name
        pending_entries = [] if same_open else sorted(
            cand, key=lambda c: (-(rnk[i, c]) if not np.isnan(rnk[i, c]) else np.inf, universe[c]))

    last = window[-1] if len(window) else end
    li = date_pos.get(last)
    for col in list(positions):
        px = C[li, col]
        if np.isnan(px):
            px = positions[col]["entry_price"]
        close(col, last, px, "end")
    if len(window):
        equity[last] = balance

    return Result(pd.DataFrame(trades, columns=TRADE_COLUMNS), pd.Series(equity, dtype=float),
                  config, start, end)
