"""
Phase 5 — gap strategies (strength-based). Screened universe, A/B exit set.

  Gap-and-hold      same-day-open entry: buys at day t's open when it's at least `gap` above the prior
                    close; with trend=True only if the prior close was above its SMA50. Uses day t's open
                    and earlier data only (the screen is as of the prior close). Fills pay the 0.3%
                    gap-open slippage used for ranking.
  Gap continuation  next-open entry: a gap-up day (open at least `gap` above the prior close) that never
                    traded back to the prior close and closed in the top part of its range (close location
                    >= `close_location`, where 0 = the low and 1 = the high).

Rank for open slots: gap size.
"""

import universe as U
from strategies.base import Strategy, Signals, sma


class GapStrategy(Strategy):
    family = "gap"
    universe = U.STOCKS
    screened = True
    survivorship = "screened"

    def cols(self, bars):
        return {k: bars[k].reindex(columns=self.universe) for k in ("open", "high", "low", "close", "volume")}


class GapAndHold(GapStrategy):
    name = "gap_and_hold"
    same_day_open = True
    PARAM_GRID = {"gap": [0.02, 0.03, 0.05], "trend": [True, False]}
    DEFAULTS = {"gap": 0.03, "trend": True}

    def generate_signals(self, bars):
        b = self.cols(bars)
        prev_close = b["close"].shift(1)
        gap = b["open"] / prev_close - 1
        entries = gap >= self.gap
        if self.trend:
            entries &= prev_close > sma(b["close"], 50).shift(1)
        return Signals(entries=entries, rank=gap)


class GapContinuation(GapStrategy):
    name = "gap_continuation"
    PARAM_GRID = {"gap": [0.02, 0.03, 0.05], "close_location": [0.5, 0.75]}
    DEFAULTS = {"gap": 0.03, "close_location": 0.5}

    def generate_signals(self, bars):
        b = self.cols(bars)
        prev_close = b["close"].shift(1)
        gap = b["open"] / prev_close - 1
        rng = (b["high"] - b["low"])
        location = (b["close"] - b["low"]) / rng.where(rng > 0)
        entries = (gap >= self.gap) & (b["low"] > prev_close) & (location >= self.close_location)
        return Signals(entries=entries, rank=gap)
