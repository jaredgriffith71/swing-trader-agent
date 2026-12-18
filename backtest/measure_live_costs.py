"""
Calibrate the engine's stop-exit cost from the live bot's real fills.

For every live stop-loss exit since the Oct 21 restart (stops checked every
minute, exits booked at the actual fill):
  stop level = actual entry fill x (1 - strategy's stop %)
  gapped     = that day's open was already at or below the stop level
The engine already fills gapped stops at the open, so only the NON-gapped
stops measure the residual cost the engine has to add on top:
  residual   = (stop level - actual exit fill) / stop level
Gapped stops are reported too, measured against the open instead.

Also reports live A1/D1 win rates computed from booked prices vs actual Alpaca
fills on both sides.

    railway run -- env PUB_DB_URL=... .venv/bin/python measure_live_costs.py
"""

import os
from datetime import timedelta

import numpy as np
import pandas as pd
import psycopg2
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrdersRequest

import data

STOP_PCT = {"Earnings": 0.03, "Rocket": 0.015, "Mark": 0.02}   # others: 0.018 (agent.py)
DEFAULT_STOP = 0.018


def all_orders(client, after):
    out = []
    while True:
        batch = client.get_orders(GetOrdersRequest(status=QueryOrderStatus.CLOSED, after=after,
                                                   limit=500, direction="asc"))
        out += batch
        if len(batch) < 500:
            return [o for o in out if o.filled_avg_price and float(o.filled_qty or 0) > 0]
        after = batch[-1].submitted_at


def main():
    c = psycopg2.connect(os.environ["PUB_DB_URL"]); c.set_session(readonly=True)
    trades = pd.read_sql("""SELECT id, strategy, symbol, order_id, entry_price, exit_price, entry_at, exit_at,
                                   reason, fill_reconciled FROM trades WHERE status='closed'""", c)
    restart = pd.read_sql("SELECT MIN(taken_at) t FROM strategy_baselines WHERE label='restart'", c)["t"][0]
    c.close()

    client = TradingClient(os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"], paper=True)
    orders = all_orders(client, trades["entry_at"].min() - timedelta(days=1))
    buys = {str(o.id): float(o.filled_avg_price) for o in orders if o.side.value == "buy"}
    sells = {}
    for o in orders:
        if o.side.value == "sell":
            sells.setdefault(o.symbol, []).append((o.submitted_at.replace(tzinfo=None), float(o.filled_avg_price)))

    def sell_fill(sym, exit_at):
        c = [f for t, f in sells.get(sym, []) if exit_at - timedelta(minutes=2) <= t <= exit_at + timedelta(minutes=10)]
        return c[0] if len(c) == 1 else np.nan

    trades["entry_fill"] = trades["order_id"].map(buys)
    trades["exit_fill"] = [sell_fill(s, e) for s, e in zip(trades["symbol"], trades["exit_at"])]

    bars = data.live_segment()
    opens = bars["open"]

    # ── stop overshoot since restart ──
    s = trades[(trades["exit_at"] > restart) & trades["reason"].str.startswith("Stop loss")
               & trades["entry_fill"].notna() & trades["exit_fill"].notna()].copy()
    s["stop_level"] = s["entry_fill"] * (1 - s["strategy"].map(STOP_PCT).fillna(DEFAULT_STOP))
    s["day"] = pd.to_datetime(s["exit_at"]).dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    s["open"] = [opens.at[d, sym] if d in opens.index and sym in opens.columns else np.nan
                 for d, sym in zip(s["day"], s["symbol"])]
    s = s[s["open"].notna()]
    s["gapped"] = s["open"] <= s["stop_level"]
    ng, g = s[~s["gapped"]], s[s["gapped"]]
    ng_res = (ng["stop_level"] - ng["exit_fill"]) / ng["stop_level"]
    g_res = (g["open"] - g["exit_fill"]) / g["open"]
    total = (s["stop_level"] - s["exit_fill"]) / s["stop_level"]

    print("== Live stop exits since restart (minute-checked, actual fills) ==")
    print(f"stop exits measured: {len(s)}  (gapped through at the open: {len(g)}, {len(g)/len(s):.0%})")
    print(f"all stops, fill below stop level:      mean {total.mean():.3%}  median {total.median():.3%}")
    print(f"NON-gapped, fill below stop level:     mean {ng_res.mean():.3%}  median {ng_res.median():.3%}  "
          f"p90 {ng_res.quantile(.9):.3%}   <- residual the engine must add")
    print(f"gapped, fill below that day's open:    mean {g_res.mean():.3%}  median {g_res.median():.3%}")
    ent = trades[(trades["entry_at"] > restart) & trades["entry_fill"].notna()]
    print(f"entries since restart: fill vs recorded signal price: mean {(ent['entry_fill']/ent['entry_price']-1).mean():+.3%}")

    # ── win rates, booked vs actual fills ──
    print("\n== Live A1/D1 win rates: booked prices vs actual fills ==")
    for strat in ("A1_sector_sma200", "D1_nasdaq100_sma200"):
        for label, mask in (("full era", trades["strategy"] == strat),
                            ("before restart", (trades["strategy"] == strat) & (trades["exit_at"] <= restart)),
                            ("since restart", (trades["strategy"] == strat) & (trades["exit_at"] > restart))):
            t = trades[mask & trades["entry_fill"].notna() & trades["exit_fill"].notna()]
            booked = (t["exit_price"] / t["entry_price"] - 1)
            actual = (t["exit_fill"] / t["entry_fill"] - 1)
            print(f"{strat[:2]} {label:<15} n={len(t):<4} win% booked {(booked > 0).mean():.1%}  "
                  f"actual fills {(actual > 0).mean():.1%}   per trade booked {booked.mean():+.2%}  actual {actual.mean():+.2%}")


if __name__ == "__main__":
    main()
