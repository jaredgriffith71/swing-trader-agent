"""
Daily-bar approximations of the live A1 and D1 strategies.

Live rules (agent.get_signal), and how each is approximated on daily bars:
  - daily SMA13 and SMA34 both above SMA200            -> same, at the close
  - 15-min RSI14 > 50 and rising                        -> daily RSI14 > 50 and rising
  - 15-min volume >= 1.1x its 20-bar average            -> daily volume >= 1.1x 20-day average
  - stock's sector ETF above its SMA200 (A1 universe)   -> same, at the close
  - Claude reviews the candidates before buying         -> not replicable; all signals taken
  - exit: stop 1.8%, take-profit 4% (checked each minute) -> daily high/low
  - exit: SMA13 and SMA34 below SMA200 for 2 days       -> same
  - candidates ranked by volume ratio                   -> same

So this is a rough sanity check of the engine, not a replica: the live bot
enters intraday on 15-minute momentum, this enters at the next day's open.
"""

import pandas as pd

import universe as U
from strategies.base import Strategy, Signals, sma, rsi


class SmaTrend(Strategy):
    family = "validation"
    PARAM_GRID = {"stop_pct": [0.018], "target_pct": [0.04]}
    DEFAULTS = {"stop_pct": 0.018, "target_pct": 0.04, "rsi_min": 50, "vol_min": 1.1}
    use_sector_filter = True

    def generate_signals(self, bars):
        close = bars["close"].reindex(columns=self.universe)
        volume = bars["volume"].reindex(columns=self.universe)
        s13, s34, s200 = sma(close, 13), sma(close, 34), sma(close, 200)
        above = (s13 > s200) & (s34 > s200)
        below = (s13 < s200) & (s34 < s200)

        r = rsi(close, 14)
        rsi_ok = (r > self.rsi_min) & (r > r.shift(1))
        vol_ratio = volume / volume.rolling(20).mean()
        vol_ok = vol_ratio >= self.vol_min

        entries = above & rsi_ok & vol_ok
        if self.use_sector_filter:
            etf_close = bars["close"].reindex(columns=list(U.SECTOR_ETFS))
            etf_ok = etf_close > sma(etf_close, 200)
            sector_ok = pd.DataFrame(True, index=close.index, columns=close.columns)
            for sym in close.columns:
                etf = U.STOCK_TO_ETF.get(sym)
                if etf in etf_ok:
                    sector_ok[sym] = etf_ok[etf]
            entries &= sector_ok

        exits = below & below.shift(1, fill_value=False)
        return Signals(entries=entries, rank=vol_ratio, exits=exits)


class A1Daily(SmaTrend):
    name = "A1_daily"
    description = "Daily approximation of live A1 (sector stocks, sector ETF above SMA200)"
    universe = U.SECTOR_STOCKS


class D1Daily(SmaTrend):
    name = "D1_daily"
    description = "Daily approximation of live D1 (Nasdaq-100)"
    universe = U.NASDAQ_100
