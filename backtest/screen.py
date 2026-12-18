"""
The screened stock universe (DISCOVERY_PLAN.md, fixed): on each signal day, the
top 200 of the 515 stocks by trailing 60-day average SIP dollar volume
(close x volume), as of that day's close.
"""

import pandas as pd

import universe as U

TOP = 200
WINDOW = 60
_cache = {}


def dollar_volume_screen(bars) -> pd.DataFrame:
    """Boolean frame (date x stock): True if the stock is in the screen at that day's close."""
    key = id(bars["close"])
    if key not in _cache:
        stocks = [s for s in U.STOCKS if s in bars["close"].columns]
        dv = (bars["close"][stocks] * bars["volume"][stocks]).rolling(WINDOW, min_periods=WINDOW).mean()
        _cache.clear()
        _cache[key] = dv.rank(axis=1, ascending=False, method="first") <= TOP
    return _cache[key]
