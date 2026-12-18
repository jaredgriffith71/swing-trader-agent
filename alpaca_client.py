"""
alpaca_client.py — All Alpaca interactions: market data, portfolio, order execution
"""

import os
import pytz
from datetime import datetime, timedelta
from typing import Optional
import pandas as pd

from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest, GetOrdersRequest
from alpaca.trading.enums import OrderSide, TimeInForce, QueryOrderStatus
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockSnapshotRequest
from alpaca.data.timeframe import TimeFrame

from database import get_session, Trade

ET = pytz.timezone("America/New_York")


def get_trading_client() -> TradingClient:
    return TradingClient(
        api_key=os.environ["ALPACA_API_KEY"],
        secret_key=os.environ["ALPACA_SECRET_KEY"],
        paper=True   # Always paper trading
    )


def get_data_client() -> StockHistoricalDataClient:
    return StockHistoricalDataClient(
        api_key=os.environ["ALPACA_API_KEY"],
        secret_key=os.environ["ALPACA_SECRET_KEY"]
    )


# ── Portfolio ────────────────────────────────────────────────────────

def get_pnl_today() -> float:
    """
    Today's P&L = today's unrealized change on open positions + realized P&L
    on trades closed today.

    Deliberately does NOT use account.equity - account.last_equity: on this
    account last_equity is 0 (never got a prior-day close snapshot), which
    made pnl_today report almost the entire portfolio value as "today's"
    gain. unrealized_intraday_pl is Alpaca's own per-position field for
    today's price move (qty * (current_price - lastday_price)), so it's
    correct even for swing positions that were opened days ago.
    """
    client = get_trading_client()
    positions = client.get_all_positions()
    unrealized_today = sum(float(p.unrealized_intraday_pl) for p in positions)

    now_et   = datetime.now(ET)
    start_et = now_et.replace(hour=0, minute=0, second=0, microsecond=0)
    end_et   = start_et + timedelta(days=1)
    start_utc = start_et.astimezone(pytz.utc).replace(tzinfo=None)
    end_utc   = end_et.astimezone(pytz.utc).replace(tzinfo=None)

    db = get_session()
    try:
        closed_today = db.query(Trade).filter(
            Trade.status == "closed",
            Trade.exit_at >= start_utc,
            Trade.exit_at < end_utc
        ).all()
        realized_today = sum(t.pnl for t in closed_today if t.pnl is not None)
    finally:
        db.close()

    return round(unrealized_today + realized_today, 2)


def get_account_summary() -> dict:
    client = get_trading_client()
    account = client.get_account()
    return {
        "portfolio_value": float(account.portfolio_value),
        "cash":            float(account.cash),
        "buying_power":    float(account.buying_power),
        "pnl_today":       get_pnl_today(),
    }


def get_open_positions() -> list[dict]:
    client = get_trading_client()
    positions = client.get_all_positions()
    result = []
    for p in positions:
        result.append({
            "symbol":      p.symbol,
            "qty":         float(p.qty),
            "avg_entry":   float(p.avg_entry_price),
            "current":     float(p.current_price),
            "pnl":         float(p.unrealized_pl),
            "pnl_pct":     float(p.unrealized_plpc) * 100,
            "market_val":  float(p.market_value),
        })
    return result


# ── Order Execution ──────────────────────────────────────────────────

def place_buy_order(symbol: str, notional: float) -> Optional[dict]:
    """Place a market buy order for a dollar amount."""
    client = get_trading_client()
    try:
        order = client.submit_order(
            MarketOrderRequest(
                symbol=symbol,
                notional=round(notional, 2),
                side=OrderSide.BUY,
                time_in_force=TimeInForce.DAY
            )
        )
        return {"order_id": str(order.id), "symbol": symbol, "notional": notional}
    except Exception as e:
        print(f"[alpaca] Buy order failed for {symbol}: {e}")
        return None


def place_sell_order(symbol: str, qty: float) -> Optional[dict]:
    """Place a market sell order for a quantity."""
    client = get_trading_client()
    try:
        order = client.submit_order(
            MarketOrderRequest(
                symbol=symbol,
                qty=qty,
                side=OrderSide.SELL,
                time_in_force=TimeInForce.DAY
            )
        )
        return {"order_id": str(order.id), "symbol": symbol, "qty": qty}
    except Exception as e:
        print(f"[alpaca] Sell order failed for {symbol}: {e}")
        return None


_untradable_cache = {"day": None, "symbols": {}}


def get_untradable_symbols(symbols) -> set:
    """
    Symbols Alpaca lists as inactive or not tradable — e.g. delisted after a cash
    buyout (AES, Dec 2026), whose shares the paper account keeps showing but can't
    sell. Checked once per symbol per day. If a lookup fails, the symbol is
    treated as tradable, so this can never block a normal exit.
    """
    today = datetime.now(ET).date()
    if _untradable_cache["day"] != today:
        _untradable_cache.update(day=today, symbols={})
    seen = _untradable_cache["symbols"]
    client = None
    for sym in symbols:
        if sym in seen:
            continue
        try:
            client = client or get_trading_client()
            a = client.get_asset(sym)
            seen[sym] = (getattr(a.status, "value", a.status) != "active") or not a.tradable
        except Exception as e:
            print(f"[alpaca] Asset lookup failed for {sym}: {e}")
    return {s for s in symbols if seen.get(s)}


def get_exitable_positions() -> list:
    """Open positions the exit checks may act on: no sell order already working, and still tradable."""
    positions = get_open_positions()
    pending = get_pending_sell_symbols()
    untradable = get_untradable_symbols([p["symbol"] for p in positions])
    return [p for p in positions if p["symbol"] not in pending and p["symbol"] not in untradable]


def get_pending_sell_symbols() -> set:
    """
    Symbols with a sell order still working. A close can take a few minutes to
    fill (the paper account fills it in pieces), and until it does the shares
    still show as a position — exit checks skip these instead of re-sending a
    close Alpaca rejects with "insufficient qty available".
    """
    try:
        orders = get_trading_client().get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN))
        return {o.symbol for o in orders if o.side == OrderSide.SELL}
    except Exception as e:
        print(f"[alpaca] Open orders lookup failed: {e}")
        return set()


def get_order_fill(order_id: str) -> Optional[dict]:
    """An order's status and fill so far: {"status", "filled_avg_price", "filled_qty"}."""
    try:
        o = get_trading_client().get_order_by_id(order_id)
        return {
            "status":           o.status.value,
            "filled_avg_price": float(o.filled_avg_price) if o.filled_avg_price else None,
            "filled_qty":       float(o.filled_qty or 0),
        }
    except Exception as e:
        print(f"[alpaca] Order lookup failed for {order_id}: {e}")
        return None


def close_position(symbol: str) -> Optional[dict]:
    """Close entire position in a symbol."""
    client = get_trading_client()
    try:
        order = client.close_position(symbol)
        return {"order_id": str(order.id), "symbol": symbol}
    except Exception as e:
        print(f"[alpaca] Close position failed for {symbol}: {e}")
        return None


def is_market_open() -> bool:
    client = get_trading_client()
    clock = client.get_clock()
    return clock.is_open
