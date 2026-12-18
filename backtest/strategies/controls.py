"""
Random entry with another strategy's exits: the luck baseline.

Wraps a strategy and keeps everything except how it picks entries: same
universe, same stop/target/time stop, same exit signals, same sizing and
capital limit in the engine. Entries fire at random, at the same average rate
as the wrapped strategy's own entry signals over the bars given, and are
ranked randomly. Any edge a strategy has over this distribution comes from
its entry rule, not from its exits or the market's drift.
"""

import numpy as np
import pandas as pd

from strategies.base import Strategy, Signals


class RandomEntry(Strategy):
    family = "control"
    DEFAULTS = {"seed": 0}

    def __init__(self, base: Strategy, seed: int = 0, base_signals: Signals = None, rate: float = None):
        super().__init__(seed=seed)
        self.base = base
        self.name = f"random_entry[{base.name}]"
        self.universe = base.universe
        # every exit rule comes from the wrapped strategy: its luck baseline has its own exit config
        self.stop_pct, self.target_pct = base.stop_pct, base.target_pct
        self.max_hold_days, self.stop_atr_mult = base.max_hold_days, base.stop_atr_mult
        self.stop_atr_period, self.use_signal_exits = base.stop_atr_period, base.use_signal_exits
        self.same_day_open = base.same_day_open
        self.exit_label = base.exit_label
        self._base_signals = base_signals
        self._rate = rate                      # fixed entry rate instead of matching base's signals

    def generate_signals(self, bars):
        base = self._base_signals or self.base.signals(bars)
        ent = base.entries.reindex(columns=self.universe).fillna(False)
        has_data = bars["close"].reindex(index=ent.index, columns=self.universe).notna()
        if base.pool is not None:                      # screened strategy: draw from the same pool each day
            has_data &= base.pool.reindex(index=ent.index, columns=self.universe).fillna(False).astype(bool)
        rate = self._rate if self._rate is not None else ent.to_numpy().sum() / max(has_data.to_numpy().sum(), 1)
        rng = np.random.default_rng(self.seed)
        draws = rng.random(ent.shape)
        entries = pd.DataFrame(draws < rate, index=ent.index, columns=ent.columns) & has_data
        rank = pd.DataFrame(rng.random(ent.shape), index=ent.index, columns=ent.columns)
        return Signals(entries=entries, rank=rank, exits=base.exits, pool=base.pool)


class RandomRebalance(Strategy):
    """
    The null for rebalance strategies: on the same month-end days, hold the same
    number of names the strategy holds that month, picked at random from the
    symbols the strategy could have picked (its eligible set). Same universe,
    sizing and monthly turnover rules; only the choice of names is random.
    """
    family = "control"
    rebalance = True
    DEFAULTS = {"seed": 0}

    def __init__(self, base: Strategy, seed: int = 0, base_signals: Signals = None):
        super().__init__(seed=seed)
        self.base = base
        self.name = f"random_rebalance[{base.name}]"
        self.universe = base.universe
        self.exit_label = base.exit_label
        self._base_signals = base_signals

    def generate_signals(self, bars):
        base = self._base_signals or self.base.signals(bars)
        ent = base.entries.reindex(columns=self.universe).fillna(False)
        elig = base.eligible.reindex(index=ent.index, columns=self.universe).fillna(False)
        rebal_days = (base.exits.reindex(columns=self.universe).fillna(False) | ent).any(axis=1)
        rng = np.random.default_rng(self.seed)
        picks = np.zeros(ent.shape, dtype=bool)
        cols = np.arange(ent.shape[1])
        counts = ent.sum(axis=1).to_numpy()
        for i in np.nonzero(rebal_days.to_numpy())[0]:
            pool = cols[elig.to_numpy()[i]]
            k = min(int(counts[i]), len(pool))
            if k:
                picks[i, rng.choice(pool, size=k, replace=False)] = True
        entries = pd.DataFrame(picks, index=ent.index, columns=ent.columns)
        exits = (~entries) & rebal_days.to_numpy()[:, None]
        rank = pd.DataFrame(rng.random(ent.shape), index=ent.index, columns=ent.columns)
        return Signals(entries=entries, rank=rank, exits=exits, eligible=elig)
