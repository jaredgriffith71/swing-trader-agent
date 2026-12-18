"""
Phase 2 — trend. Universe: S&P 500 + Nasdaq-100 stocks.

Own exit (exit part of the definition; exempt from A/B, exit params are trials):
  Donchian    buy a close above the prior entry_n-day high; sell a close below the prior exit_n-day low
  Supertrend  buy when the Supertrend flips up; sell when it flips down
A/B exit set (entries are one-day events: the first day the condition holds):
  SMA pullback  uptrend (close > SMA200, SMA50 > SMA200) and close dips below SMA(pullback_sma) and
                at least `depth` below its 20-day high
  ADX trend     close crosses above SMA(sma_n) while ADX14 > adx_min and +DI > -DI
  52-week high  close within `proximity` of its highest close over lookback_days

Rank (which signals take open slots first): 63-day return for all except ADX
trend, which ranks by ADX. Every indicator at day t uses bars up to t only.
"""

import numpy as np
import pandas as pd

import engine
import universe as U
from strategies.base import Strategy, Signals, sma


def momentum_rank(close):
    return close / close.shift(63) - 1


def event(cond: pd.DataFrame) -> pd.DataFrame:
    """True on the first day a condition holds (not the day before)."""
    return cond & ~cond.shift(1, fill_value=False)


def supertrend_direction(bars, atr_period: int, mult: float) -> pd.DataFrame:
    """+1 / -1 trend direction (0 until there's enough data). Standard final-band recursion."""
    h, l, c = (bars[k].to_numpy(float) for k in ("high", "low", "close"))
    a = engine.atr(bars, atr_period).to_numpy(float)
    hl2 = (h + l) / 2
    basic_up, basic_dn = hl2 + mult * a, hl2 - mult * a
    n, m = c.shape
    upper, lower = np.full((n, m), np.nan), np.full((n, m), np.nan)
    direction = np.zeros((n, m))
    for t in range(n):
        if t == 0:
            upper[t], lower[t] = basic_up[t], basic_dn[t]
            continue
        pu, pl, pc = upper[t - 1], lower[t - 1], c[t - 1]
        upper[t] = np.where(np.isnan(pu) | (basic_up[t] < pu) | (pc > pu), basic_up[t], pu)
        lower[t] = np.where(np.isnan(pl) | (basic_dn[t] > pl) | (pc < pl), basic_dn[t], pl)
        prev = direction[t - 1]
        d = np.where(c[t] > pu, 1, np.where(c[t] < pl, -1, prev))
        d = np.where(np.isnan(pu) | np.isnan(pl), 0, np.where(prev == 0, np.where(c[t] > hl2[t], 1, -1), d))
        direction[t] = np.where(np.isnan(a[t]), 0, d)
    return pd.DataFrame(direction, index=bars["close"].index, columns=bars["close"].columns)


def adx(bars, n: int = 14):
    """Wilder ADX, +DI, -DI."""
    h, l, c = bars["high"], bars["low"], bars["close"]
    up, down = h.diff(), -l.diff()
    plus_dm = up.where((up > down) & (up > 0), 0.0)
    minus_dm = down.where((down > up) & (down > 0), 0.0)
    prev = c.shift(1)
    tr = np.maximum(h - l, np.maximum((h - prev).abs(), (l - prev).abs()))
    w = lambda x: x.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    atr_w = w(tr)
    pdi, mdi = 100 * w(plus_dm) / atr_w, 100 * w(minus_dm) / atr_w
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi)
    return w(dx), pdi, mdi


class TrendStrategy(Strategy):
    family = "trend"
    universe = U.STOCKS

    def cols(self, bars):
        return {k: bars[k].reindex(columns=self.universe) for k in ("open", "high", "low", "close", "volume")}


class Donchian(TrendStrategy):
    name = "donchian"
    own_exit = True
    PARAM_GRID = {"entry_n": [20, 55, 100], "exit_n": [10, 20]}
    DEFAULTS = {"entry_n": 55, "exit_n": 20}

    def generate_signals(self, bars):
        b = self.cols(bars)
        prior_high = b["high"].rolling(self.entry_n, min_periods=self.entry_n).max().shift(1)
        prior_low = b["low"].rolling(self.exit_n, min_periods=self.exit_n).min().shift(1)
        entries = b["close"] > prior_high
        exits = b["close"] < prior_low
        return Signals(entries=entries, rank=momentum_rank(b["close"]), exits=exits)


class Supertrend(TrendStrategy):
    name = "supertrend"
    own_exit = True
    PARAM_GRID = {"atr_period": [10, 14], "mult": [2, 3, 4]}
    DEFAULTS = {"atr_period": 10, "mult": 3}

    def generate_signals(self, bars):
        b = self.cols(bars)
        d = supertrend_direction(b, self.atr_period, self.mult)
        prev = d.shift(1, fill_value=0)
        return Signals(entries=(d == 1) & (prev != 1), rank=momentum_rank(b["close"]), exits=(d == -1) & (prev == 1))


class SmaPullback(TrendStrategy):
    name = "sma_pullback"
    PARAM_GRID = {"pullback_sma": [10, 20], "depth": [0.03, 0.05, 0.08]}
    DEFAULTS = {"pullback_sma": 20, "depth": 0.05}

    def generate_signals(self, bars):
        c = self.cols(bars)["close"]
        s200 = sma(c, 200)
        uptrend = (c > s200) & (sma(c, 50) > s200)
        dip = (c < sma(c, self.pullback_sma)) & (c <= (1 - self.depth) * c.rolling(20).max())
        return Signals(entries=event(uptrend & dip), rank=momentum_rank(c))


class AdxTrend(TrendStrategy):
    name = "adx_trend"
    PARAM_GRID = {"sma_n": [20, 50], "adx_min": [20, 25, 30]}
    DEFAULTS = {"sma_n": 50, "adx_min": 25}

    def generate_signals(self, bars):
        b = self.cols(bars)
        c, s = b["close"], sma(b["close"], self.sma_n)
        a, pdi, mdi = adx(b, 14)
        cross = (c > s) & (c.shift(1) <= s.shift(1))
        return Signals(entries=cross & (a > self.adx_min) & (pdi > mdi), rank=a)


class High52(TrendStrategy):
    name = "high_52w"
    PARAM_GRID = {"proximity": [0.0, 0.02, 0.05], "lookback_days": [126, 252]}
    DEFAULTS = {"proximity": 0.0, "lookback_days": 252}

    def generate_signals(self, bars):
        c = self.cols(bars)["close"]
        top = c.rolling(self.lookback_days, min_periods=self.lookback_days).max()
        return Signals(entries=event(c >= (1 - self.proximity) * top), rank=momentum_rank(c))
