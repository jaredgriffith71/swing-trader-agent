"""Phase 3 (breakout / volatility): rules, screened universe, A/B exits, no look-ahead."""

import numpy as np
import pandas as pd
import pytest

import exit_set
from strategies.breakout import VolContraction, InsideDay, Squeeze, VolumeSurge

ALL = [VolContraction, InsideDay, Squeeze, VolumeSurge]


def bars_from(o, h, l, c, v=None):
    idx = pd.bdate_range("2018-01-01", periods=len(c))
    f = lambda x: pd.DataFrame({"A": np.asarray(x, float)}, index=idx)
    return {"open": f(o), "high": f(h), "low": f(l), "close": f(c), "volume": f(v if v is not None else np.full(len(c), 1e6))}


def walk(n=500, seed=0):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(0.0005 + 0.015 * rng.standard_normal(n)))
    v = 1e6 * np.exp(0.3 * rng.standard_normal(n))
    return bars_from(c, c * 1.01, c * 0.99, c, v)


def make(cls, **p):
    s = cls(**p)
    s.universe = ["A"]
    return s


def test_phase3_is_screened_ab_and_48_trials():
    for cls in ALL:
        assert cls.screened and cls.survivorship == "screened" and exit_set.labels_for(cls) == ["A", "B"]
        assert len(cls.grid()) == 6
    assert sum(len(c.grid()) * len(exit_set.labels_for(c)) for c in ALL) == 48


@pytest.mark.parametrize("cls", ALL)
def test_no_look_ahead(cls):
    base = walk(seed=2)
    fut = {k: v.copy() for k, v in base.items()}
    for k in fut:
        fut[k].iloc[301:] *= 2.5
    p = cls.grid()[0]
    a, b = make(cls, **p).generate_signals(base), make(cls, **p).generate_signals(fut)
    cut = base["close"].index[300]
    assert a.entries.loc[:cut].equals(b.entries.loc[:cut])


def test_vol_contraction_breakout():
    n = 200
    c = np.r_[100 + 5 * np.sin(np.arange(150) / 3), np.full(40, 100.0), [103.0], np.full(9, 103.0)]
    spread = np.r_[np.full(150, 0.03), np.linspace(0.004, 0.001, 40), np.full(10, 0.002)]   # ever quieter: no ties
    b = bars_from(c, c * (1 + spread), c * (1 - spread), c)
    sig = make(VolContraction, lookback=60, quantile=0.2).generate_signals(b)
    days = np.nonzero(sig.entries["A"].to_numpy())[0]
    assert list(days) == [190]                       # first close above the prior 20-day high, after the squeeze


def test_inside_day_breakout_above_mother_bar():
    h = [10, 12, 11.5, 13, 13]; l = [9, 8, 8.5, 10, 10]; c = [9.5, 10, 11, 12.5, 12.5]
    pre = 210
    up = np.linspace(5, 9, pre)
    b = bars_from(np.r_[up, c], np.r_[up * 1.01, h], np.r_[up * 0.99, l], np.r_[up, c])
    sig = make(InsideDay, trend_sma=0, inside_days=1).generate_signals(b)
    # bar pre+2 (11.5/8.5) is inside bar pre+1 (12/8); bar pre+3 closes 12.5 > mother high 12
    assert sig.entries["A"].iloc[pre + 3] and not sig.entries["A"].iloc[pre + 2]
    sig2 = make(InsideDay, trend_sma=0, inside_days=2).generate_signals(b)
    assert not sig2.entries["A"].iloc[pre + 3]       # needs two inside days in a row


def test_squeeze_release_upward():
    n = 160
    c = np.r_[100 + 8 * np.sin(np.arange(80) / 2), 100 + 0.05 * np.sin(np.arange(60)), np.linspace(100, 125, 20)]
    spread = np.r_[np.full(80, 0.02), np.full(60, 0.02), np.full(20, 0.02)]
    b = bars_from(c, c * (1 + spread), c * (1 - spread), c)
    sig = make(Squeeze, kc_mult=1.5, min_days=5).generate_signals(b)
    days = np.nonzero(sig.entries["A"].to_numpy())[0]
    assert len(days) >= 1 and all(d >= 140 for d in days)   # fires on the release, not during the squeeze


def test_volume_surge_needs_volume_price_and_strong_close():
    n = 80
    c = np.r_[np.full(60, 100.0), [104.0], np.full(19, 104.0)]
    v = np.r_[np.full(60, 1e6), [4e6], np.full(19, 1e6)]
    h, l = c * 1.005, c * 0.995
    b = bars_from(c, h, l, c, v)
    assert make(VolumeSurge, vol_mult=3, min_up=0.03).generate_signals(b).entries["A"].iloc[60]
    assert not make(VolumeSurge, vol_mult=5, min_up=0.03).generate_signals(b).entries["A"].iloc[60]
    weak = {k: x.copy() for k, x in b.items()}
    weak["high"].iloc[60] = 110.0                     # closed near the low of a wide day
    assert not make(VolumeSurge, vol_mult=3, min_up=0.03).generate_signals(weak).entries["A"].iloc[60]
