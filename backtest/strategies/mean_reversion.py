"""
Phase 4 — mean reversion. KILL TEST ONLY (DISCOVERY_PLAN.md): unscreened stock
universe, status "upper bound" (not eligible as finalists — buying dips in
today's index members is the most survivorship-flattered case), at most 6
variants per strategy, A/B exit set, entries are one-day events.

Each strategy's second parameter is the trend filter: trend=True only buys
dips while the close is above its SMA200.

  RSI(2)        RSI2 below `threshold`
  Bollinger     close below the lower Bollinger band (20 days, k standard deviations)
  Down N days   `n_days` consecutive lower closes
  IBS           internal bar strength (close - low) / (high - low) below `threshold`
  Gap-down fade opened at least `gap` below the prior close; bought at the NEXT open (the daily engine
                fills signals at the next open; a same-day buy at the gap open is a Phase 5 question)

Rank for open slots: the deeper the dip, the earlier (lower RSI, further below the band, larger
cumulative drop, lower IBS, bigger gap).
"""

import pandas as pd

import universe as U
from strategies.base import Strategy, Signals, sma, rsi
from strategies.trend import event


class MeanReversion(Strategy):
    family = "mean_reversion"
    universe = U.STOCKS
    survivorship = "upper bound"
    MAX_GRID = 6

    def cols(self, bars):
        return {k: bars[k].reindex(columns=self.universe) for k in ("open", "high", "low", "close", "volume")}

    def gate(self, cond, close):
        return event(cond & (close > sma(close, 200)) if self.trend else cond)


class Rsi2(MeanReversion):
    name = "rsi2"
    PARAM_GRID = {"threshold": [5, 10, 20], "trend": [True, False]}
    DEFAULTS = {"threshold": 10, "trend": True}

    def generate_signals(self, bars):
        c = self.cols(bars)["close"]
        r = rsi(c, 2)
        return Signals(entries=self.gate(r < self.threshold, c), rank=-r)


class BollingerDip(MeanReversion):
    name = "bollinger_dip"
    PARAM_GRID = {"k": [1.5, 2.0, 2.5], "trend": [True, False]}
    DEFAULTS = {"k": 2.0, "trend": True}

    def generate_signals(self, bars):
        c = self.cols(bars)["close"]
        mid, sd = sma(c, 20), c.rolling(20, min_periods=20).std()
        lower = mid - self.k * sd
        return Signals(entries=self.gate(c < lower, c), rank=(lower - c) / sd)


class DownDays(MeanReversion):
    name = "down_days"
    PARAM_GRID = {"n_days": [3, 4, 5], "trend": [True, False]}
    DEFAULTS = {"n_days": 3, "trend": True}

    def generate_signals(self, bars):
        c = self.cols(bars)["close"]
        down = c < c.shift(1)
        streak = down.copy()
        for k in range(1, self.n_days):
            streak &= down.shift(k, fill_value=False)
        return Signals(entries=self.gate(streak, c), rank=-(c / c.shift(self.n_days) - 1))


class Ibs(MeanReversion):
    name = "ibs"
    PARAM_GRID = {"threshold": [0.1, 0.15, 0.2], "trend": [True, False]}
    DEFAULTS = {"threshold": 0.15, "trend": True}

    def generate_signals(self, bars):
        b = self.cols(bars)
        rng = b["high"] - b["low"]
        ibs = (b["close"] - b["low"]) / rng.where(rng > 0)
        return Signals(entries=self.gate(ibs < self.threshold, b["close"]), rank=-ibs)


class GapDownFade(MeanReversion):
    name = "gap_down_fade"
    PARAM_GRID = {"gap": [0.02, 0.04, 0.06], "trend": [True, False]}
    DEFAULTS = {"gap": 0.04, "trend": True}

    def generate_signals(self, bars):
        b = self.cols(bars)
        gap = 1 - b["open"] / b["close"].shift(1)
        return Signals(entries=self.gate(gap >= self.gap, b["close"]), rank=gap)
