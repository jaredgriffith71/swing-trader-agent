"""
main.py — Scheduler that runs the swing trading agent every 30 min during market hours

Market hours: 9:30 AM – 4:00 PM ET, Monday–Friday
The agent checks if the market is open before running,
so it's safe to leave this running 24/7.
"""

import os
import time
import logging
from datetime import datetime

import pytz
from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv

load_dotenv()

from database import init_db, get_session, Trade, update_strategy_capital, reset_daily_pnl
from agent import (
    run_cycle, send_daily_report, send_weekly_report,
    run_earnings_scan, prefetch_earnings_history, reconcile_stale_rows, book_delisted_positions, check_stops,
    EXIT_LOCK, INTRADAY_STRATEGIES, REPORT_HOUR, REPORT_MIN
)
import alpaca_client as alpaca
import notifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
# The every-minute stop monitor would add ~800 "Running job"/"executed
# successfully" lines a day; job errors and misfires are WARNING+ and still show.
logging.getLogger("apscheduler.executors.default").setLevel(logging.WARNING)

ET = pytz.timezone("America/New_York")
SCAN_INTERVAL = int(os.environ.get("SCAN_INTERVAL_MINUTES", 30))


def scheduled_run():
    """Called by scheduler — only runs agent if market is open."""
    now_et = datetime.now(ET)
    log.info(f"Scheduled check at {now_et.strftime('%H:%M ET')}")

    try:
        if alpaca.is_market_open():
            log.info("Market is open — running agent cycle")
            run_cycle()
        else:
            log.info("Market closed — skipping cycle")
    except Exception as e:
        log.error(f"Cycle failed: {e}")
        notifier.notify_error(str(e))


def stop_monitor_job():
    """
    Every-minute stop-loss / take-profit check (see agent.check_stops). Only
    logs when it closes something, so it doesn't flood the logs.
    """
    try:
        if alpaca.is_market_open():
            check_stops()
    except Exception as e:
        log.error(f"Stop monitor failed: {e}")
        notifier.notify_error(str(e))


def reset_daily_pnl_job():
    """Dedicated 9:30 AM ET job — zeroes out every strategy's daily_pnl for the new trading day."""
    now_et = datetime.now(ET)
    log.info(f"Daily P&L reset at {now_et.strftime('%H:%M ET')}")

    try:
        reset_daily_pnl()
    except Exception as e:
        log.error(f"Daily P&L reset failed: {e}")
        notifier.notify_error(str(e))


def earnings_prefetch_job():
    """
    Dedicated 9:15 AM ET job — fetches and caches the prior 20 sessions'
    opening 15-min bars the Earnings scan compares against, so the 9:46 scan
    only has to fetch today's bar instead of a month of history.
    """
    try:
        prefetch_earnings_history()
    except Exception as e:
        log.error(f"Earnings history prefetch failed: {e}")


def earnings_scan_job():
    """
    Dedicated 9:46 AM ET job — runs the Earnings scanner independent of the
    15-min interval cycle. The regular cycle's tick offset drifts on every
    restart, so relying on a tick happening to land inside the scan's
    one-minute window isn't reliable; this job guarantees it runs every
    trading day. run_earnings_scan() also still gets an opportunistic call
    from run_cycle() each interval tick, gated by the same time check, so
    there's no harm if both happen to fire in the same minute.
    """
    now_et = datetime.now(ET)
    log.info(f"Earnings scan job check at {now_et.strftime('%H:%M ET')}")

    if not alpaca.is_market_open():
        log.info("Market closed — skipping earnings scan job")
        return

    try:
        run_earnings_scan()
    except Exception as e:
        log.error(f"Earnings scan job failed: {e}")
        notifier.notify_error(str(e))


def stale_row_cleanup_job():
    """
    Dedicated 4:05 PM ET job (after the close, before the 4:15 daily report) —
    closes out trade rows still marked open in the database whose position is
    no longer held in Alpaca, so they can't linger and distort position state.
    """
    now_et = datetime.now(ET)
    log.info(f"Stale row cleanup at {now_et.strftime('%H:%M ET')}")

    try:
        delisted = book_delisted_positions()
        if delisted:
            lines = ["📕 Delisted positions booked (not tradable at Alpaca; closed at their last price):"]
            for d in delisted:
                pnl = f"+${d['pnl']:.2f}" if d["pnl"] >= 0 else f"-${abs(d['pnl']):.2f}"
                lines.append(f"[{d['strategy']}] {d['symbol']} @ ${d['price']:.2f}: {pnl}")
            notifier.notify("\n".join(lines))
        closed = reconcile_stale_rows()
        if closed:
            lines = ["🧹 Stale rows closed (open in DB, not held in Alpaca):"]
            for r in closed:
                lines.append(f"[{r['strategy']}] {r['symbol']} (opened {r['entry_at']:%b %d})")
            notifier.notify("\n".join(lines))
    except Exception as e:
        log.error(f"Stale row cleanup failed: {e}")
        notifier.notify_error(str(e))


def daily_report_job():
    """
    Dedicated 4:15 PM ET job — sends the daily performance report exactly
    once per trading day. This used to fire from the 15-min interval cycle
    via a 16-minute time window (4:15-4:30); with ticks landing on :15 and
    :30 the window matched twice and the report went out twice. A cron job
    fires once by construction.
    """
    now_et = datetime.now(ET)
    log.info(f"Daily report job at {now_et.strftime('%H:%M ET')}")

    try:
        send_daily_report()
    except Exception as e:
        log.error(f"Daily report job failed: {e}")
        notifier.notify_error(str(e))


def weekly_report_job():
    """
    Dedicated Friday 4:42 PM ET job — sends the weekly strategy recap.
    Runs as its own cron job rather than riding the 15-min interval cycle's
    tick alignment: a tick landing inside a narrow window isn't guaranteed,
    and this report is important enough to not risk getting silently
    skipped like the daily report once did.
    """
    now_et = datetime.now(ET)
    log.info(f"Weekly report job check at {now_et.strftime('%H:%M ET')}")

    try:
        send_weekly_report()
    except Exception as e:
        log.error(f"Weekly report job failed: {e}")
        notifier.notify_error(str(e))


def end_of_day_close():
    """
    Dedicated 3:50 PM ET job — force-closes any still-open positions
    belonging to intraday strategies (currently just Earnings), independent
    of the regular scan cycle. Backstops the 3:55 PM forced close in
    check_exits. Also closes any position with no matching DB record at
    all, regardless of strategy, as a general safety net.

    Alpaca, not the DB, drives this — a live position with a missing or
    stale Trade record (e.g. a crash between order placement and the DB
    write) must not silently carry overnight just because the DB doesn't
    know about it or has the wrong status. The DB is only consulted to
    classify each live position's strategy; a position we can't verify
    as belonging to a swing strategy is treated as unsafe and closed too.
    """
    now_et = datetime.now(ET)
    log.info(f"End-of-day close check at {now_et.strftime('%H:%M ET')}")

    if not alpaca.is_market_open():
        log.info("Market closed — skipping end-of-day close")
        return

    with EXIT_LOCK:
        _end_of_day_close()


def _end_of_day_close():
    """Body of end_of_day_close, run while holding EXIT_LOCK."""
    try:
        live_positions = alpaca.get_exitable_positions()   # skips working closes and untradable (delisted) shares
        if not live_positions:
            log.info("No open positions.")
            return

        symbols = [p["symbol"] for p in live_positions]

        db = get_session()
        # Most recent trade per symbol, any status — a stale `status`
        # column shouldn't hide an intraday position from this job.
        rows = (
            db.query(Trade)
            .filter(Trade.symbol.in_(symbols))
            .order_by(Trade.entry_at.desc())
            .all()
        )
        trade_data = [(t.symbol, t.id, t.strategy, t.status, t.entry_price) for t in rows]
        db.close()

        latest_by_symbol = {}
        for symbol, trade_id, strategy, status, entry_price in trade_data:
            latest_by_symbol.setdefault(symbol, (trade_id, strategy, status, entry_price))

        closed  = []
        now_utc = datetime.utcnow()

        for pos in live_positions:
            symbol = pos["symbol"]
            match  = latest_by_symbol.get(symbol)

            if match:
                trade_id, strategy, status, entry_price = match
                if strategy not in INTRADAY_STRATEGIES:
                    continue  # verified swing position — leave it open overnight
            else:
                # No Trade record at all for a live Alpaca position — can't
                # verify it's safe to carry overnight, so close it too.
                trade_id, strategy, status, entry_price = None, "unclassified", None, pos["avg_entry"]
                log.warning(f"{symbol} is open in Alpaca with no matching Trade record — closing as a precaution.")

            result = alpaca.close_position(symbol)
            if not result:
                continue

            pnl_dollar = pos["pnl"]
            closed.append({"symbol": symbol, "strategy": strategy, "pnl": pnl_dollar})

            if trade_id and status == "open":
                db = get_session()
                t = db.query(Trade).filter_by(id=trade_id).first()
                if t:
                    pnl_pct_val = (pos["current"] - entry_price) / entry_price * 100 if entry_price else 0
                    t.status     = "closed"
                    t.exit_price = pos["current"]
                    t.pnl        = pnl_dollar
                    t.pnl_pct    = round(pnl_pct_val, 2)
                    t.exit_at    = now_utc
                    t.reason     = "End of day exit"
                    t.exit_order_id   = result["order_id"]
                    t.fill_reconciled = 0
                    db.commit()
                db.close()

            if strategy != "unclassified":
                update_strategy_capital(strategy, pnl_dollar)

        if closed:
            lines = ["🔔 *End of Day Close*\n"]
            total_pnl = 0.0
            for c in closed:
                pnl_str = f"+${c['pnl']:.2f}" if c["pnl"] >= 0 else f"-${abs(c['pnl']):.2f}"
                flag = " ⚠️ unclassified — no DB record" if c["strategy"] == "unclassified" else ""
                lines.append(f"[{c['strategy']}] {c['symbol']}: {pnl_str}{flag}")
                total_pnl += c["pnl"]
            total_str = f"+${total_pnl:.2f}" if total_pnl >= 0 else f"-${abs(total_pnl):.2f}"
            lines.append(f"\nTotal: {total_str}")
            notifier.notify("\n".join(lines))
            log.info(f"End-of-day closed {len(closed)} intraday/unclassified position(s).")
    except Exception as e:
        log.error(f"End-of-day close failed: {e}")
        notifier.notify_error(str(e))


def main():
    log.info("=== Swing Trading Agent Starting ===")

    # Initialize database tables
    log.info("Initializing database...")
    init_db()
    log.info("Database ready.")

    # Send startup notification
    notifier.notify(
        "🤖 *Swing Trading Agent Online*\n"
        f"Scanning every {SCAN_INTERVAL} min during market hours.\n"
        "Use Alpaca dashboard to monitor paper trades."
    )

    # Run once immediately on startup
    scheduled_run()

    # Then run on schedule
    scheduler = BlockingScheduler(timezone=ET)
    scheduler.add_job(
        scheduled_run,
        trigger="interval",
        minutes=SCAN_INTERVAL,
        id="swing_trader",
        name="Swing Trading Agent"
    )
    scheduler.add_job(
        stop_monitor_job,
        trigger="interval",
        minutes=1,
        id="stop_monitor",
        name="Stop Monitor",
        coalesce=True
    )
    scheduler.add_job(
        end_of_day_close,
        trigger="cron",
        day_of_week="mon-fri",
        hour=15,
        minute=50,
        id="end_of_day_close",
        name="End of Day Close (intraday strategies)"
    )
    scheduler.add_job(
        reset_daily_pnl_job,
        trigger="cron",
        day_of_week="mon-fri",
        hour=9,
        minute=30,
        id="reset_daily_pnl",
        name="Reset Daily P&L"
    )
    scheduler.add_job(
        earnings_prefetch_job,
        trigger="cron",
        day_of_week="mon-fri",
        hour=9,
        minute=15,
        id="earnings_prefetch",
        name="Earnings History Prefetch",
        misfire_grace_time=600,
        coalesce=True
    )
    scheduler.add_job(
        earnings_scan_job,
        trigger="cron",
        day_of_week="mon-fri",
        hour=9,
        minute=46,
        id="earnings_scan",
        name="Earnings Scanner"
    )
    scheduler.add_job(
        stale_row_cleanup_job,
        trigger="cron",
        day_of_week="mon-fri",
        hour=16,
        minute=5,
        id="stale_row_cleanup",
        name="Stale Row Cleanup",
        misfire_grace_time=600,
        coalesce=True
    )
    scheduler.add_job(
        daily_report_job,
        trigger="cron",
        day_of_week="mon-fri",
        hour=REPORT_HOUR,
        minute=REPORT_MIN,
        id="daily_report",
        name="Daily Report",
        misfire_grace_time=600,
        coalesce=True
    )
    scheduler.add_job(
        weekly_report_job,
        trigger="cron",
        day_of_week="fri",
        hour=16,
        minute=42,
        id="weekly_report",
        name="Weekly Recap"
    )

    log.info(f"Scheduler running — agent will scan every {SCAN_INTERVAL} minutes.")
    log.info("Stop monitor scheduled every minute during market hours.")
    log.info("End-of-day close job scheduled for 3:50 PM ET, Mon-Fri.")
    log.info("Daily P&L reset job scheduled for 9:30 AM ET, Mon-Fri.")
    log.info("Earnings history prefetch scheduled for 9:15 AM ET, Mon-Fri.")
    log.info("Earnings scan job scheduled for 9:46 AM ET, Mon-Fri.")
    log.info("Stale row cleanup job scheduled for 4:05 PM ET, Mon-Fri.")
    log.info(f"Daily report job scheduled for {REPORT_HOUR}:{REPORT_MIN:02d} ET, Mon-Fri.")
    log.info("Weekly recap job scheduled for 4:42 PM ET, Fri.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Agent stopped.")
        notifier.notify("🛑 Swing Trading Agent stopped.")


if __name__ == "__main__":
    main()
