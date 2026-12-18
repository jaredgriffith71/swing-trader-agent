"""Phase 4 (mean reversion): kill-test caps, upper-bound status, rules, no look-ahead."""

import numpy as np
import pandas as pd
import pytest

import exit_set
from strategies.mean_reversion import Rsi2, BollingerDip, DownDays, Ibs, GapDownFade

ALL = [Rsi2, BollingerDip, DownDays, Ibs, GapDownFade]


def bars_from(o, h, l, c):
    idx = pd.bdate_range("2017-01-02", periods=len(c))
    f = lambda x: pd.DataFrame({"A": np.asarray(x, float)}, index=idx)
    return {"open": f(o), "high": f(h), "low": f(l), "close": f(c), "volume": f(np.full(len(c), 1e6))}


def uptrend_then(tail_o, tail_h, tail_l, tail_c, n=220):
    base = np.linspace(50, 100, n)
    return bars_from(np.r_[base, tail_o], np.r_[base * 1.005, tail_h], np.r_[base * 0.995, tail_l], np.r_[base, tail_c])


def make(cls, **p):
    s = cls(**p)
    s.universe = ["A"]
    return s


def test_kill_test_caps_and_status():
    for cls in ALL:
        assert cls.survivorship == "upper bound" and not cls.screened
        assert exit_set.labels_for(cls) == ["A", "B"]
        assert len(cls.grid()) <= 6 and cls.MAX_GRID == 6
    assert sum(len(c.grid()) * 2 for c in ALL) == 60


def test_grid_over_6_is_refused():
    class Big(Rsi2):
        PARAM_GRID = {"threshold": [5, 10, 15, 20], "trend": [True, False]}
    with pytest.raises(ValueError, match="cap 6"):
        Big.grid()


@pytest.mark.parametrize("cls", ALL)
def test_no_look_ahead(cls):
    rng = np.random.default_rng(3)
    c = 100 * np.exp(np.cumsum(0.0003 + 0.02 * rng.standard_normal(500)))
    o = c * np.exp(0.01 * rng.standard_normal(500))
    b = bars_from(o, np.maximum(o, c) * 1.01, np.minimum(o, c) * 0.99, c)
    fut = {k: v.copy() for k, v in b.items()}
    for k in fut:
        fut[k].iloc[301:] *= 0.4
    p = cls.grid()[0]
    cut = b["close"].index[300]
    assert make(cls, **p).generate_signals(b).entries.loc[:cut].equals(make(cls, **p).generate_signals(fut).entries.loc[:cut])


def test_rsi2_fires_once_on_sharp_dip_in_uptrend():
    b = uptrend_then([99, 97], [99.5, 97.5], [96.5, 94], [97, 94.5])
    on = make(Rsi2, threshold=10, trend=True).generate_signals(b).entries["A"].to_numpy()
    assert on[220] and not on[221]                    # event: first oversold day only


def test_trend_filter_blocks_dips_below_sma200():
    b = bars_from(*(np.r_[np.linspace(100, 50, 220), [49, 47]] for _ in range(4)))
    assert not make(Rsi2, threshold=10, trend=True).generate_signals(b).entries["A"].any()


def test_bollinger_down_days_ibs_and_gap_rules():
    b = uptrend_then([99.5, 98.5, 97.5, 96.5], [99.8, 98.8, 97.8, 96.8], [98.8, 97.8, 96.8, 95.8], [99, 98, 97, 96])
    dd = make(DownDays, n_days=3, trend=True).generate_signals(b).entries["A"].to_numpy()
    assert dd[222] and not dd[221] and not dd[223]     # third straight down close; event
    ibs = make(Ibs, threshold=0.2, trend=True).generate_signals(
        uptrend_then([100], [101], [97], [97.3])).entries["A"].to_numpy()
    assert ibs[220]                                    # closed in the bottom 10% of the day's range
    gap = make(GapDownFade, gap=0.04, trend=True).generate_signals(
        uptrend_then([95], [96], [94], [95.5])).entries["A"].to_numpy()
    assert gap[220]                                    # opened 5% below the prior close
    no_gap = make(GapDownFade, gap=0.06, trend=True).generate_signals(
        uptrend_then([95], [96], [94], [95.5])).entries["A"].to_numpy()
    assert not no_gap[220]
    bb = make(BollingerDip, k=2.0, trend=True).generate_signals(
        uptrend_then([95], [95.5], [92], [92.5])).entries["A"].to_numpy()
    assert bb[220]                                     # closed below the lower band


def test_rsi_reads_100_with_no_losses_and_50_with_no_moves():
    from strategies.base import rsi
    up = pd.DataFrame({"A": np.linspace(10, 20, 30)})
    flat = pd.DataFrame({"A": np.full(30, 10.0)})
    mixed = pd.DataFrame({"A": [10, 11, 10, 11, 10, 11.0]})
    assert (rsi(up, 2).iloc[3:] == 100).all().all()
    assert (rsi(flat, 2).iloc[3:] == 50).all().all()
    assert rsi(mixed, 2).iloc[-1, 0] == pytest.approx(50.0)
