"""
close_excess.py — close the positions that put a strategy over its capital.

For each strategy whose deployed capital (open qty x entry price) exceeds its
current balance, closes its weakest positions (lowest unrealized P&L %) until
it's back within balance. Closes go through agent.close_and_record, so the
trade rows are closed and P&L is booked to the strategy — unlike closing in
the Alpaca dashboard, which leaves the rows to be marked "stale" with no P&L.

With --execute it then records the "restart" baseline: a snapshot of every
strategy's balance and stats that the daily report measures "since restart"
from. Nothing is reset — all-time numbers are kept.

Dry run by default (lists what it would close). Needs Railway's env vars:

    railway run python close_excess.py            # dry run
    railway run python close_excess.py --execute  # place the closes (market hours only)
"""

import sys
from collections import defaultdict

import alpaca_client as alpaca
from agent import EXIT_LOCK, close_and_record
from database import get_session, Trade, StrategyCapital, record_baseline, get_baseline_report, RESTART_LABEL


def plan_closes():
    positions = {p["symbol"]: p for p in alpaca.get_open_positions()}

    db = get_session()
    try:
        balances = {r.strategy: r.current_capital for r in db.query(StrategyCapital).all()}
        rows = db.query(Trade).filter_by(status="open").all()
        open_by_strategy = defaultdict(list)
        for t in rows:
            open_by_strategy[t.strategy].append((t.symbol, (t.qty or 0) * (t.entry_price or 0)))
    finally:
        db.close()

    plan = []
    for strategy, trades in sorted(open_by_strategy.items()):
        balance  = balances.get(strategy)
        deployed = sum(cost for _, cost in trades)
        if balance is None or deployed <= balance:
            continue
        # Weakest first; positions Alpaca doesn't hold can't be closed here
        held = sorted((t for t in trades if t[0] in positions),
                      key=lambda t: positions[t[0]]["pnl_pct"])
        before, closing = deployed, 0
        for symbol, cost in held:
            if deployed <= balance:
                break
            plan.append((strategy, symbol, cost, positions[symbol]))
            deployed -= cost
            closing += 1
        print(f"{strategy}: balance ${balance:,.2f}, deployed ${before:,.2f} "
              f"-> ${deployed:,.2f} after closing {closing}")
    return plan


def mark_restart():
    existing = get_baseline_report(RESTART_LABEL)
    if existing:
        print(f"\nRestart baseline already recorded at {existing['taken_at']:%Y-%m-%d %H:%M} UTC — left as-is.")
        return
    taken_at = record_baseline(RESTART_LABEL)
    print(f"\nRestart baseline recorded at {taken_at:%Y-%m-%d %H:%M} UTC.")


def main():
    execute = "--execute" in sys.argv
    plan = plan_closes()
    if not plan:
        print("No strategy is over its capital — nothing to close.")
        if execute:
            mark_restart()
        return

    print(f"\n{'Closing' if execute else 'Would close'} {len(plan)} position(s):")
    for strategy, symbol, cost, pos in plan:
        print(f"  [{strategy}] {symbol}: cost ${cost:,.2f}, unrealized ${pos['pnl']:+,.2f} ({pos['pnl_pct']:+.2f}%)")
    print(f"  Total unrealized P&L realized: ${sum(p['pnl'] for *_, p in plan):+,.2f}")

    if not execute:
        print("\nDry run — rerun with --execute during market hours to close these.")
        return
    if not alpaca.is_market_open():
        print("\nMarket is closed — not closing (the booked price would be stale). Rerun during market hours.")
        return

    with EXIT_LOCK:
        for strategy, symbol, _, pos in plan:
            reason = "Closed to bring strategy back within its capital"
            ok = close_and_record(pos, strategy, reason)
            print(f"  {'Closed' if ok else 'FAILED to close'} {symbol} [{strategy}]")
    mark_restart()


if __name__ == "__main__":
    main()
