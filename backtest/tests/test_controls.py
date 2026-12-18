"""The luck baseline must use the wrapped strategy's own exits, universe and signal rate."""

import numpy as np
import pandas as pd

from strategies.base import Strategy, Signals
from strategies.controls import RandomEntry


class Toy(Strategy):
    name, family = "toy", "test"
    universe = ["A", "B", "C", "D"]
    DEFAULTS = {"stop_pct": 0.03, "target_pct": 0.08, "max_hold_days": 10, "stop_atr_mult": None}

    def generate_signals(self, bars):
        idx = bars["close"].index
        ent = pd.DataFrame(False, index=idx, columns=self.universe)
        ent.iloc[::4, 0] = True                                   # 1 signal every 4 days on A
        ext = pd.DataFrame(False, index=idx, columns=self.universe)
        ext.iloc[5, 1] = True
        return Signals(entries=ent, rank=ent.astype(float), exits=ext)


def bars(n=400):
    idx = pd.bdate_range("2020-01-01", periods=n)
    df = pd.DataFrame(100.0, index=idx, columns=Toy.universe)
    return {f: df for f in ("open", "high", "low", "close", "volume")}


def test_random_entry_inherits_every_exit_rule():
    for params in ({}, {"stop_atr_mult": 1.5, "stop_pct": None, "max_hold_days": 5, "target_pct": None}):
        s = Toy(**params)
        r = RandomEntry(s, seed=1)
        assert (r.stop_pct, r.stop_atr_mult, r.target_pct, r.max_hold_days) == \
               (s.stop_pct, s.stop_atr_mult, s.target_pct, s.max_hold_days)
        assert r.universe == s.universe


def test_random_entry_uses_strategy_exit_signals_and_signal_rate():
    b, s = bars(), Toy()
    sig = RandomEntry(s, seed=3).generate_signals(b)
    own = s.generate_signals(b)
    assert sig.exits.equals(own.exits)
    own_rate = own.entries.to_numpy().mean()
    rand_rate = sig.entries.to_numpy().mean()
    assert abs(rand_rate - own_rate) < 0.02                      # 1/16 of symbol-days either way
    assert not sig.entries.equals(own.entries)                    # but the entries themselves are random
