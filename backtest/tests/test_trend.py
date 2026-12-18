"""Phase 2 (trend): signal rules, own-exit exemption, no look-ahead."""

import numpy as np
import pandas as pd
import pytest

import exit_set
from strategies.trend import Donchian, Supertrend, SmaPullback, AdxTrend, High52, supertrend_direction, adx

ALL = [Donchian, Supertrend, SmaPullback, AdxTrend, High52]


def bars_from(close: dict, spread=0.005):
    idx = pd.bdate_range("2018-01-01", periods=len(next(iter(close.values()))))
    c = pd.DataFrame(close, index=idx)
    return {"open": c.shift(1).fillna(c), "high": c * (1 + spread), "low": c * (1 - spread), "close": c,
            "volume": c * 0 + 1e6}


def make(cls, **params):
    s = cls(**params)
    s.universe = ["A"]
    return s


def random_walk(n=500, seed=0, drift=0.0005):
    rng = np.random.default_rng(seed)
    return 100 * np.exp(np.cumsum(drift + 0.015 * rng.standard_normal(n)))


def test_own_exit_strategies_are_exempt_and_others_use_ab():
    assert exit_set.labels_for(Donchian) == ["own"] and exit_set.labels_for(Supertrend) == ["own"]
    for cls in (SmaPullback, AdxTrend, High52):
        assert exit_set.labels_for(cls) == ["A", "B"]
    assert sum(len(c.grid()) * len(exit_set.labels_for(c)) for c in ALL) == 48


@pytest.mark.parametrize("cls", ALL)
def test_no_look_ahead(cls):
    """Changing bars after day 300 must not change any signal on or before day 300."""
    base = bars_from({"A": random_walk(seed=1)})
    future = {k: v.copy() for k, v in base.items()}
    for k in future:
        future[k].iloc[301:] = future[k].iloc[301:] * 3.0
    params = cls.grid()[0]
    a, b = make(cls, **params).generate_signals(base), make(cls, **params).generate_signals(future)
    cut = base["close"].index[300]
    assert a.entries.loc[:cut].equals(b.entries.loc[:cut])
    if a.exits is not None:
        assert a.exits.loc[:cut].equals(b.exits.loc[:cut])


def test_donchian_breaks_above_prior_high_and_exits_below_prior_low():
    c = np.r_[np.full(30, 100.0), 103.0, np.full(10, 104.0), 90.0]
    sig = make(Donchian, entry_n=20, exit_n=10).generate_signals(bars_from({"A": c}, spread=0.0))
    ent, ext = sig.entries["A"].to_numpy(), sig.exits["A"].to_numpy()
    assert not ent[:30].any() and ent[30]          # first close above the prior 20-day high
    assert ext[-1] and not ext[:-1].any()          # first close below the prior 10-day low


def test_supertrend_flips_up_then_down():
    c = np.r_[np.linspace(100, 80, 60), np.linspace(80, 130, 80), np.linspace(130, 90, 60)]
    b = bars_from({"A": c}, spread=0.01)
    d = supertrend_direction(b, atr_period=10, mult=3)["A"].to_numpy()
    up_start = np.argmax(d[60:] == 1) + 60
    assert 60 < up_start < 100 and (d[up_start:140] == 1).all()
    assert (d[-10:] == -1).all()
    sig = make(Supertrend, atr_period=10, mult=3).generate_signals(b)
    assert sig.entries["A"].sum() >= 1 and sig.entries["A"].iloc[up_start]
    assert sig.exits["A"].iloc[140:].any()


def test_sma_pullback_fires_once_on_the_dip():
    c = np.r_[np.linspace(50, 100, 260), np.linspace(100, 92, 5), np.full(10, 92.0)]
    sig = make(SmaPullback, pullback_sma=20, depth=0.05).generate_signals(bars_from({"A": c}))
    days = np.nonzero(sig.entries["A"].to_numpy())[0]
    assert len(days) == 1 and 260 <= days[0] < 265     # one event, on the way down


def test_adx_high_in_steady_trend_low_in_chop():
    trend = bars_from({"A": np.linspace(100, 200, 200)})
    chop = bars_from({"A": 100 + np.tile([0.0, 1.0], 100)}, spread=0.01)
    a_trend, pdi, mdi = adx(trend, 14)
    a_chop, _, _ = adx(chop, 14)
    assert a_trend["A"].iloc[-1] > 40 and pdi["A"].iloc[-1] > mdi["A"].iloc[-1]
    assert a_chop["A"].iloc[-1] < 20


def test_52_week_high_is_an_event_on_new_closing_highs():
    c = np.r_[np.linspace(100, 120, 260), np.full(5, 110.0), np.linspace(110, 125, 10)]
    sig = make(High52, proximity=0.0, lookback_days=252).generate_signals(bars_from({"A": c}))
    days = np.nonzero(sig.entries["A"].to_numpy())[0]
    assert any(d >= 265 for d in days)                      # the new high after the pause
    assert not sig.entries["A"].iloc[260:265].any()         # nothing while below the old high
    assert all(not (sig.entries["A"].iloc[d] and sig.entries["A"].iloc[d - 1]) for d in days if d > 0)
