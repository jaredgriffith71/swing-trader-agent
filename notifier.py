"""
notifier.py — Telegram notifications for every agent action
"""

import os
import asyncio
from telegram import Bot


def _get_bot() -> Bot:
    return Bot(token=os.environ["TELEGRAM_BOT_TOKEN"])


def _chat_id() -> str:
    return os.environ["TELEGRAM_CHAT_ID"]


async def _send(text: str, parse_mode=None):
    bot = _get_bot()
    await bot.send_message(
        chat_id=_chat_id(),
        text=text,
        parse_mode=parse_mode
    )


def notify(text: str):
    """
    Send a Telegram message (sync wrapper). Tries Markdown first; if Telegram
    rejects the formatting (e.g. unbalanced underscores in a strategy name),
    resends as plain text rather than losing the alert.
    """
    try:
        asyncio.run(_send(text, parse_mode="Markdown"))
    except Exception as e:
        print(f"[telegram] Markdown send failed ({e}); retrying as plain text")
        try:
            asyncio.run(_send(text))
        except Exception as e2:
            print(f"[telegram] Notification failed: {e2}")


# ── Pre-built message templates ──────────────────────────────────────

def notify_buy(symbol: str, price: float, notional: float, reason: str):
    notify(
        f"🟢 *BUY — {symbol}*\n"
        f"Price: ${price:.2f}\n"
        f"Amount: ${notional:.2f}\n"
        f"Reason: {reason}"
    )


def notify_sell(symbol: str, price: float, qty: float, pnl: float, reason: str):
    emoji = "✅" if pnl >= 0 else "🔴"
    notify(
        f"{emoji} *SELL — {symbol}*\n"
        f"Price: ${price:.2f} | Qty: {qty}\n"
        f"P&L: ${pnl:+.2f}\n"
        f"Reason: {reason}"
    )


def notify_cycle_summary(positions: int, cash: float, pnl_today: float, notes: str):
    notify(
        f"📊 *Agent Cycle Complete*\n"
        f"Open positions: {positions}\n"
        f"Cash available: ${cash:,.2f}\n"
        f"P&L today: ${pnl_today:+.2f}\n"
        f"Notes: {notes}"
    )


def notify_error(error: str):
    notify(f"⚠️ *Agent Error*\n{error}")


def notify_market_closed():
    notify("💤 Market is closed. Agent standing by.")
