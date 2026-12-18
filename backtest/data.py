"""
Daily bars: download, cache, and split into segments.

Bars are Alpaca SIP (all US exchanges — IEX alone understates highs/lows and
volume), adjusted for splits and dividends (raw bars turn a split into a fake
overnight crash). The free plan serves SIP history older than 15 minutes.

Segments (chronological, by SPY trading days over RESEARCH_START..RESEARCH_END):
  in_sample   first 60%
  validation  next 20%
  holdout     final 20%  — stored in its own folder, readable only via holdout.py
  live        RESEARCH_END onward — overlaps the live bot's trading, readable
              only via live_segment() for the engine check against live trades

The cache never holds one combined file: discovery code physically cannot read
holdout or live data through load_discovery().

Survivorship bias: the universe is today's S&P 500 / Nasdaq-100 lists, so
companies that fell out of the indexes (often after large declines) are missing.
That flatters strategies that buy weakness (mean reversion) the most.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT        = Path(__file__).resolve().parent
CACHE       = ROOT / "cache"
DISCOVERY   = CACHE / "discovery.parquet"
HOLDOUT_DIR = CACHE / "holdout"
LIVE_DIR    = CACHE / "live"
SPLITS      = CACHE / "splits.json"

RESEARCH_START = date(2016, 1, 1)
RESEARCH_END   = date(2026, 7, 1)    # live-bot era starts here; kept out of research splits
IN_SAMPLE_FRAC, VALIDATION_FRAC = 0.60, 0.20


def _client():
    from alpaca.data.historical import StockHistoricalDataClient
    return StockHistoricalDataClient(os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"])


def _fetch_chunk(client, symbols, start, end):
    import time
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from alpaca.data.enums import Adjustment, DataFeed
    req = StockBarsRequest(symbol_or_symbols=symbols, timeframe=TimeFrame.Day,
                           start=start, end=end, feed=DataFeed.SIP, adjustment=Adjustment.ALL)
    for attempt in range(5):
        try:
            return client.get_stock_bars(req).df
        except Exception as e:
            if "too many requests" in str(e).lower() and attempt < 4:
                time.sleep(10 * (attempt + 1))
                continue
            raise


def download(symbols, start=RESEARCH_START, end=None):
    """Fetch adjusted SIP daily bars and write the segmented cache."""
    end = end or (datetime.utcnow() - timedelta(days=1))
    client = _client()
    chunks = [symbols[i:i + 25] for i in range(0, len(symbols), 25)]
    start_dt = datetime.combine(start, datetime.min.time())
    with ThreadPoolExecutor(max_workers=6) as pool:
        frames = list(pool.map(lambda c: _fetch_chunk(client, c, start_dt, end), chunks))
    bars = pd.concat([f for f in frames if f is not None and not f.empty]).reset_index()
    bars["date"] = pd.to_datetime(bars["timestamp"]).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    bars = bars[["symbol", "date", "open", "high", "low", "close", "volume"]].sort_values(["date", "symbol"])
    _write_segments(bars)
    return bars


def _write_segments(bars):
    spy_days = sorted(bars.loc[(bars["symbol"] == "SPY") & (bars["date"] < pd.Timestamp(RESEARCH_END)), "date"].unique())
    n = len(spy_days)
    validation_start = pd.Timestamp(spy_days[int(n * IN_SAMPLE_FRAC)])
    holdout_start    = pd.Timestamp(spy_days[int(n * (IN_SAMPLE_FRAC + VALIDATION_FRAC))])
    live_start       = pd.Timestamp(RESEARCH_END)

    CACHE.mkdir(exist_ok=True); HOLDOUT_DIR.mkdir(exist_ok=True); LIVE_DIR.mkdir(exist_ok=True)
    bars[bars["date"] < holdout_start].to_parquet(DISCOVERY, index=False)
    bars[(bars["date"] >= holdout_start) & (bars["date"] < live_start)].to_parquet(HOLDOUT_DIR / "holdout.parquet", index=False)
    bars[bars["date"] >= live_start].to_parquet(LIVE_DIR / "live.parquet", index=False)
    SPLITS.write_text(json.dumps({
        "first_day":        str(pd.Timestamp(spy_days[0]).date()),
        "validation_start": str(validation_start.date()),
        "holdout_start":    str(holdout_start.date()),
        "live_start":       str(live_start.date()),
        "last_day":         str(pd.Timestamp(bars["date"].max()).date()),
        "symbols":          int(bars["symbol"].nunique()),
        "rows":             int(len(bars)),
        "feed": "sip", "adjustment": "all",
    }, indent=2))


def splits() -> dict:
    return json.loads(SPLITS.read_text())


def to_wide(bars: pd.DataFrame) -> dict:
    """Long bars -> {"open": DataFrame(date x symbol), "high": ..., ...}."""
    return {f: bars.pivot(index="date", columns="symbol", values=f).sort_index()
            for f in ("open", "high", "low", "close", "volume")}


def load_discovery() -> dict:
    """In-sample + validation bars (wide). Never includes holdout or live data."""
    return to_wide(pd.read_parquet(DISCOVERY))


def live_segment() -> dict:
    """
    Discovery bars plus the live-era bars, for the engine check against the
    live bot's own trades only. Logged to the holdout log like every other
    access outside discovery.
    """
    from holdout import log_access
    log_access("live-engine-check", purpose="compare A1/D1 daily approximations with live trades")
    bars = pd.concat([pd.read_parquet(DISCOVERY), pd.read_parquet(HOLDOUT_DIR / "holdout.parquet"),
                      pd.read_parquet(LIVE_DIR / "live.parquet")])
    return to_wide(bars)
