"""Phase 5 (gap): same-day-open entries, intraday no-look-ahead, screen timing, gap strategies."""

import numpy as np
import pandas as pd
import pytest

import engine
import exit_set
import screen
from strategies.base import Strategy, Signals
from strategies.controls import RandomEntry
from strategies.gap import GapAndHold, GapContinuation
from tests.test_engine import make_bars
from tests.test_screen import stock_bars, NAMES

ALL = [GapAndHold, GapContinuation]


class SameOpen(Strategy):
    name, family = "same_open", "test"
    universe = ["A"]
    same_day_open = True
    DEFAULTS = {"day": 2}

    def generate_signals(self, bars):
        e = pd.DataFrame(False, index=bars["close"].index, columns=self.universe)
        e.iloc[self.day, 0] = True
        return Signals(entries=e, rank=e.astype(float))


def test_same_day_open_fills_at_that_days_open_with_gap_slippage():
    bars = make_bars({"A": [(10, 10, 10, 10), (10, 10, 10, 10), (11, 12, 11, 12), (12, 12, 12, 12)]})
    t = engine.run(SameOpen(), bars, config=engine.Config(slippage=0.001, gap_entry_slippage=0.003)).trades.iloc[0]
    assert t["entry_date"] == bars["close"].index[2]                 # the signal day itself
    assert t["entry_price"] == pytest.approx(11 * 1.003)            # its open, plus 0.3%
    assert t["slip_cost"] == pytest.approx(t["qty"] * (11 * 0.003 + 12 * 0.001))


def _bars(seed=0, n=400):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(0.0005 + 0.02 * rng.standard_normal(n)))
    o = np.r_[c[0], c[:-1]] * np.exp(0.03 * rng.standard_normal(n))      # frequent gaps
    h, l = np.maximum(o, c) * 1.01, np.minimum(o, c) * 0.99
    idx = pd.bdate_range("2017-01-02", periods=n)
    f = lambda x: pd.DataFrame({"A": x}, index=idx)
    return {"open": f(o), "high": f(h), "low": f(l), "close": f(c), "volume": f(np.full(n, 1e6))}


def make(cls, **p):
    s = cls(**p)
    s.universe = ["A"]
    return s


def test_phase5_is_screened_ab_and_24_trials():
    for cls in ALL:
        assert cls.screened and cls.survivorship == "screened" and exit_set.labels_for(cls) == ["A", "B"]
    assert GapAndHold.same_day_open and not GapContinuation.same_day_open
    assert sum(len(c.grid()) * 2 for c in ALL) == 24


@pytest.mark.parametrize("cls", ALL)
def test_no_look_ahead_across_days(cls):
    b = _bars(1)
    fut = {k: v.copy() for k, v in b.items()}
    for k in fut:
        fut[k].iloc[301:] *= 1.7
    p, cut = cls.grid()[0], b["close"].index[300]
    assert make(cls, **p).generate_signals(b).entries.loc[:cut].equals(make(cls, **p).generate_signals(fut).entries.loc[:cut])


def test_gap_and_hold_uses_only_the_open_of_its_own_day():
    """Changing day t's close, high and low (unknown at the open) must not change day t's signal."""
    b = _bars(2)
    p = {"gap": 0.02, "trend": True}
    base = make(GapAndHold, **p).generate_signals(b).entries["A"]
    for t in range(250, 300):
        alt = {k: v.copy() for k, v in b.items()}
        for k, f in (("close", 0.5), ("high", 3.0), ("low", 0.2)):
            alt[k].iloc[t] *= f
        assert make(GapAndHold, **p).generate_signals(alt).entries["A"].iloc[t] == base.iloc[t]


def test_gap_and_hold_rule():
    c = np.r_[np.linspace(50, 100, 60), [100.0]]
    o = np.r_[np.linspace(50, 100, 60), [103.5]]
    idx = pd.bdate_range("2018-01-01", periods=61)
    f = lambda x: pd.DataFrame({"A": x}, index=idx)
    b = {"open": f(o), "high": f(np.maximum(o, c) * 1.01), "low": f(np.minimum(o, c) * 0.99), "close": f(c),
         "volume": f(np.full(61, 1e6))}
    assert make(GapAndHold, gap=0.03, trend=True).generate_signals(b).entries["A"].iloc[60]      # 3.5% gap
    assert not make(GapAndHold, gap=0.05, trend=True).generate_signals(b).entries["A"].iloc[60]


def test_gap_continuation_needs_unfilled_gap_and_strong_close():
    idx = pd.bdate_range("2018-01-01", periods=3)
    f = lambda x: pd.DataFrame({"A": x}, index=idx)
    def sig(o, h, l, c, q=0.5):
        b = {"open": f([100, o, 0]), "high": f([100, h, 0]), "low": f([100, l, 0]), "close": f([100, c, 0]),
             "volume": f([1e6] * 3)}
        return make(GapContinuation, gap=0.03, close_location=q).generate_signals(b).entries["A"].iloc[1]
    assert sig(104, 108, 103.5, 107)                 # gapped 4%, never filled, closed near the high
    assert not sig(104, 108, 99.5, 107)              # traded back below the prior close: gap filled
    assert not sig(104, 108, 103.5, 104.5)           # closed near the low of its range
    assert not sig(102, 108, 101.5, 107)             # only a 2% gap


def test_same_open_screen_is_previous_close_and_null_enters_same_day():
    b = stock_bars(n=120)
    s = GapAndHold(gap=0.0, trend=False)
    s.universe = NAMES
    sig = s.signals(b)
    raw = screen.dollar_volume_screen(b).reindex(columns=NAMES).fillna(False)
    assert sig.pool.equals(raw.shift(1, fill_value=False))
    r = RandomEntry(s, seed=0, base_signals=sig)
    assert r.same_day_open
    res = engine.run(r, b, config=engine.Config())
    entries = r.signals(b).entries
    for t in res.trades.itertuples():
        assert entries.at[t.entry_date, t.symbol]       # entered on the signal day itself


def test_overnight_intraday_split_adds_up_to_the_trade():
    import overnight
    bars = make_bars({"A": [(10, 10, 10, 10), (10, 10.5, 9.8, 10.2), (10.6, 11, 10.4, 10.8), (10.5, 11.2, 10.4, 11.0),
                            (11.3, 11.5, 11.1, 11.4)]})
    s = SameOpen(day=1)
    s.max_hold_days = 2
    res = engine.run(s, bars, config=engine.Config(slippage=0.001, gap_entry_slippage=0.003))
    t = res.trades.iloc[0]
    O, C = bars["open"].to_numpy(float), bars["close"].to_numpy(float)
    pos = {d: i for i, d in enumerate(bars["close"].index)}
    ov, intra = overnight.split_trade(next(res.trades.itertuples()), O, C, pos, 0)
    assert ov + intra == pytest.approx(np.log(t["exit_price"] / t["entry_price"]))
    assert ov == pytest.approx(np.log(10.6 / 10.2) + np.log(10.5 / 10.8))
