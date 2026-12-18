"""
Phase 1 — rebalance-based momentum (own exits, exempt from the A/B exit set).

At each month's last close, a strategy scores every symbol that has data, takes
the top_n by score (ties by symbol name) — optionally only those passing a
filter — and the engine trades to that list at the next open: anything held
that isn't on it is sold, anything on it that isn't held is bought. Sizing is
the normal rule (15% of balance per position), so top_n 6 is about fully
invested and top_n 2 about 30%.

A symbol is eligible only if it has a price on the signal day and on the day
`lookback` trading days earlier — so an ETF launched mid-sample (XLC, June
2018) can't be picked until it has a full lookback of its own data.
"""

import pandas as pd

import universe as U
from strategies.base import Strategy, Signals

DAYS_PER_MONTH = 21


def month_end_days(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Last trading day of each month in `index`."""
    s = pd.Series(index.to_period("M"), index=index)
    return index[(s != s.shift(-1)).to_numpy()]


def trailing_return(close: pd.DataFrame, months: int, skip_months: int = 0) -> pd.DataFrame:
    """Return from `months + skip` months ago to `skip` months ago; NaN unless both prices exist."""
    recent = close.shift(DAYS_PER_MONTH * skip_months)
    past = close.shift(DAYS_PER_MONTH * (months + skip_months))
    return recent / past - 1


class Rebalance(Strategy):
    family = "momentum"
    rebalance = True

    def score(self, bars) -> pd.DataFrame:
        raise NotImplementedError

    def passes(self, score: pd.DataFrame) -> pd.DataFrame:
        """Extra holding filter (True = may hold). Default: none."""
        return score.notna()

    def generate_signals(self, bars):
        close = bars["close"].reindex(columns=self.universe)
        score = self.score(bars).reindex(columns=self.universe)
        eligible = score.notna() & close.notna()
        score = score.where(eligible)
        rebal = pd.Series(False, index=close.index)
        rebal[month_end_days(close.index)] = True

        rank = score.rank(axis=1, ascending=False, method="first")      # columns are sorted: ties by name
        target = (rank <= self.top_n) & self.passes(score) & eligible
        target = target & rebal.to_numpy()[:, None]
        exits = (~target) & rebal.to_numpy()[:, None]
        return Signals(entries=target, rank=score, exits=exits, eligible=eligible & rebal.to_numpy()[:, None])


class SectorRotation(Rebalance):
    name = "sector_rotation"
    description = "Hold the top_n sector ETFs by trailing return, rebalanced monthly"
    universe = U.SECTOR_ETFS_ALL
    survivorship = "clean"
    PARAM_GRID = {"lookback_months": [1, 3, 6, 12], "top_n": [2, 3, 4]}
    DEFAULTS = {"lookback_months": 6, "top_n": 3}

    def score(self, bars):
        return trailing_return(bars["close"].reindex(columns=self.universe), self.lookback_months)


class DualMomentum(SectorRotation):
    name = "dual_momentum"
    description = "Sector rotation, but only ETFs whose trailing return is positive (else cash)"
    PARAM_GRID = {"lookback_months": [3, 6, 12], "top_n": [2, 3, 4]}

    def passes(self, score):
        return score > 0


class Momentum6(Rebalance):
    name = "momentum_6m"
    description = "Hold the top_n stocks by 6-month return (optionally skipping the latest month), monthly"
    universe = U.STOCKS
    survivorship = "upper bound"
    PARAM_GRID = {"skip_months": [0, 1], "top_n": [3, 4, 6]}
    DEFAULTS = {"skip_months": 1, "top_n": 6}

    def score(self, bars):
        return trailing_return(bars["close"].reindex(columns=self.universe), 6, self.skip_months)


class Momentum12_1(Rebalance):
    name = "momentum_12_1"
    description = "Hold the top_n stocks by 12-month return excluding the latest month, monthly"
    universe = U.STOCKS
    survivorship = "upper bound"
    PARAM_GRID = {"top_n": [3, 4, 6]}
    DEFAULTS = {"top_n": 6}

    def score(self, bars):
        return trailing_return(bars["close"].reindex(columns=self.universe), 11, 1)


class RelativeStrength(Rebalance):
    name = "relative_strength"
    description = "Hold the top_n stocks by return in excess of SPY's, only if they beat SPY, monthly"
    universe = U.STOCKS
    survivorship = "upper bound"
    PARAM_GRID = {"lookback_months": [3, 6, 12], "top_n": [3, 4, 6]}
    DEFAULTS = {"lookback_months": 6, "top_n": 6}

    def score(self, bars):
        r = trailing_return(bars["close"].reindex(columns=self.universe), self.lookback_months)
        spy = trailing_return(bars["close"][["SPY"]], self.lookback_months)["SPY"]
        return r.sub(spy, axis=0)

    def passes(self, score):
        return score > 0
