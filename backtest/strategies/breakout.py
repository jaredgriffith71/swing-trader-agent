"""
Phase 3 — breakout / volatility. Screened universe (top 200 by 60-day dollar
volume on the signal day), A/B exit set, entries are one-day events.

  Volatility contraction  ATR14 as % of price was in the bottom `quantile` of its own trailing
                          `lookback`-day range yesterday, and today closes above the prior 20-day high
  Inside day              `inside_days` inside bars in a row, then a close above the mother bar's high;
                          optional trend filter close > SMA(trend_sma)
  Squeeze                 Bollinger(20, 2) inside Keltner(20, kc_mult x ATR20) for at least `min_days`,
                          released today with close above SMA20
  Volume surge            volume >= vol_mult x prior 50-day average, close up >= min_up on the day,
                          close in the upper half of the day's range

Rank for open slots: volume ratio for volume surge, tightness for contraction,
distance above SMA20 for squeeze, 63-day return for inside day.
"""

import numpy as np
import pandas as pd

import engine
import universe as U
from strategies.base import Strategy, Signals, sma
from strategies.trend import momentum_rank


class BreakoutStrategy(Strategy):
    family = "breakout"
    universe = U.STOCKS
    screened = True
    survivorship = "screened"

    def cols(self, bars):
        return {k: bars[k].reindex(columns=self.universe) for k in ("open", "high", "low", "close", "volume")}


class VolContraction(BreakoutStrategy):
    name = "vol_contraction"
    PARAM_GRID = {"lookback": [60, 120], "quantile": [0.10, 0.20, 0.30]}
    DEFAULTS = {"lookback": 120, "quantile": 0.20}

    def generate_signals(self, bars):
        b = self.cols(bars)
        atr_pct = engine.atr(b, 14) / b["close"]
        pct_rank = atr_pct.rolling(self.lookback, min_periods=self.lookback).rank(pct=True)
        contracted = pct_rank.shift(1) <= self.quantile
        breakout = b["close"] > b["high"].rolling(20, min_periods=20).max().shift(1)
        return Signals(entries=contracted & breakout, rank=1 - pct_rank.shift(1))


class InsideDay(BreakoutStrategy):
    name = "inside_day"
    PARAM_GRID = {"trend_sma": [0, 50, 200], "inside_days": [1, 2]}
    DEFAULTS = {"trend_sma": 50, "inside_days": 1}

    def generate_signals(self, bars):
        b = self.cols(bars)
        h, l, c = b["high"], b["low"], b["close"]
        inside = (h < h.shift(1)) & (l > l.shift(1))
        run = inside.shift(1, fill_value=False)
        for k in range(2, self.inside_days + 1):
            run = run & inside.shift(k, fill_value=False)
        mother_high = h.shift(self.inside_days + 1)
        entries = run & (c > mother_high)
        if self.trend_sma:
            entries &= c > sma(c, self.trend_sma)
        return Signals(entries=entries, rank=momentum_rank(c))


class Squeeze(BreakoutStrategy):
    name = "squeeze"
    PARAM_GRID = {"kc_mult": [1.5, 2.0], "min_days": [3, 5, 10]}
    DEFAULTS = {"kc_mult": 1.5, "min_days": 5}

    def generate_signals(self, bars):
        b = self.cols(bars)
        c = b["close"]
        mid, sd = sma(c, 20), c.rolling(20, min_periods=20).std()
        a = engine.atr(b, 20)
        in_squeeze = ((mid + 2 * sd) < (mid + self.kc_mult * a)) & ((mid - 2 * sd) > (mid - self.kc_mult * a))
        held = in_squeeze.astype(float).rolling(self.min_days, min_periods=self.min_days).sum().shift(1) == self.min_days
        entries = held & ~in_squeeze & (c > mid)
        return Signals(entries=entries, rank=c / mid - 1)


class VolumeSurge(BreakoutStrategy):
    name = "volume_surge"
    PARAM_GRID = {"vol_mult": [2, 3, 5], "min_up": [0.02, 0.04]}
    DEFAULTS = {"vol_mult": 3, "min_up": 0.02}

    def generate_signals(self, bars):
        b = self.cols(bars)
        c, h, l, v = b["close"], b["high"], b["low"], b["volume"]
        ratio = v / v.rolling(50, min_periods=50).mean().shift(1)
        up = c / c.shift(1) - 1
        strong_close = (c - l) >= 0.5 * (h - l)
        entries = (ratio >= self.vol_mult) & (up >= self.min_up) & strong_close
        return Signals(entries=entries, rank=ratio)
