"""
Strategy interface.

A strategy is a small class: class attributes describe it, __init__ takes its
parameters (at most 3, each from PARAM_GRID's 3-5 values), and
generate_signals(bars) returns wide boolean/float frames (date x symbol) read
at each day's close. The engine fills them at the next day's open.

Every strategy must define rank: when more signals fire than capital allows,
the engine takes the highest-ranked first (ties broken by symbol name).
"""

from dataclasses import dataclass
from itertools import product
from typing import Optional

import pandas as pd


@dataclass
class Signals:
    entries: pd.DataFrame                # True = buy at next open
    rank: pd.DataFrame                   # higher = preferred when slots are short
    exits: Optional[pd.DataFrame] = None  # True = sell at next open
    eligible: Optional[pd.DataFrame] = None  # rebalance strategies: what could have been picked each day
    pool: Optional[pd.DataFrame] = None      # screened strategies: the day's screened universe


class Strategy:
    name: str = ""
    family: str = ""
    description: str = ""
    universe: list = []
    PARAM_GRID: dict = {}     # {"param": [values]}: at most 3 params, at most MAX_GRID combos
    DEFAULTS: dict = {}

    stop_pct: Optional[float] = None
    target_pct: Optional[float] = None
    max_hold_days: Optional[int] = None
    stop_atr_mult: Optional[float] = None    # stop at entry - mult x ATR (instead of stop_pct)
    stop_atr_period: int = 14
    use_signal_exits: bool = True            # False under the locked exit set
    rebalance: bool = False                  # rebalance-based strategies are exempt from the exit set
    own_exit: bool = False                   # exit is part of the definition (Donchian, Supertrend): exempt too
    screened: bool = False                   # entries only from the day's top-200 dollar-volume screen
    same_day_open: bool = False              # signal for day t uses only day t's open and earlier; fills at that open
    survivorship: str = ""                   # "clean" or "upper bound" — shown in family reports
    exit_label: str = "own"

    def __init__(self, **params):
        unknown = set(params) - set(self.DEFAULTS)
        if unknown:
            raise ValueError(f"{self.name}: unknown params {unknown}")
        self.params = {**self.DEFAULTS, **params}
        for k, v in self.params.items():
            setattr(self, k, v)

    MAX_GRID = 12             # DISCOVERY_PLAN.md: max 12 variants per strategy per exit set

    @classmethod
    def grid(cls):
        if len(cls.PARAM_GRID) > 3:
            raise ValueError(f"{cls.name}: more than 3 parameters")
        keys = list(cls.PARAM_GRID)
        combos = [dict(zip(keys, combo)) for combo in product(*(cls.PARAM_GRID[k] for k in keys))]
        if len(combos) > cls.MAX_GRID:
            raise ValueError(f"{cls.name}: {len(combos)} parameter combos (cap {cls.MAX_GRID})")
        return combos

    def generate_signals(self, bars: dict) -> Signals:
        raise NotImplementedError

    def signals(self, bars: dict) -> Signals:
        """generate_signals, restricted to the screened pool for screened strategies. Use this, not generate_signals."""
        sig = self.generate_signals(bars)
        if self.screened:
            from screen import dollar_volume_screen
            pool = dollar_volume_screen(bars).reindex(index=sig.entries.index, columns=sig.entries.columns)
            pool = pool.fillna(False).astype(bool)
            if self.same_day_open:                   # decided at day t's open: screen as of the previous close
                pool = pool.shift(1, fill_value=False)
            sig.entries = sig.entries & pool
            sig.pool = pool
        return sig


# ── shared indicators (wide frames) ──────────────────────────────────

def sma(df: pd.DataFrame, n: int) -> pd.DataFrame:
    return df.rolling(n, min_periods=n).mean()


def rsi(close: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    """
    Simple-average RSI. Unlike the live bot's compute_rsi (which returns 0 when the
    window has no down moves, because it divides by an infinite loss), a window with
    only gains reads 100 and a window with no moves at all reads 50.
    """
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(n).mean()
    loss = (-delta.clip(upper=0)).rolling(n).mean()
    out = 100 - 100 / (1 + gain / loss)
    out = out.mask((loss == 0) & (gain > 0), 100.0)
    return out.mask((loss == 0) & (gain == 0), 50.0)
