"""The screened universe, its null and baseline, and the ex-top-5 disqualifying check."""

import numpy as np
import pandas as pd
import pytest

import benchmarks
import report
import screen
import universe as U
from strategies.base import Strategy, Signals
from strategies.controls import RandomEntry

NAMES = U.STOCKS[:300]


def stock_bars(n=120, dv_order=None, seed=0):
    """300 real stock names; dollar volume rises with column position unless dv_order says otherwise."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2019-01-01", periods=n)
    close = pd.DataFrame(100 * np.exp(np.cumsum(0.01 * rng.standard_normal((n, len(NAMES))), axis=0)),
                         index=idx, columns=NAMES)
    vol = pd.DataFrame(np.tile(np.arange(1, len(NAMES) + 1, dtype=float) * 1e4, (n, 1)), index=idx, columns=NAMES)
    screen._cache.clear()
    return {"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": vol}


class Every(Strategy):
    name, family = "every", "test"
    universe = NAMES
    screened = True

    def generate_signals(self, bars):
        e = pd.DataFrame(True, index=bars["close"].index, columns=self.universe)
        return Signals(entries=e, rank=e.astype(float))


def test_screen_is_top_200_by_60_day_dollar_volume_and_needs_60_days():
    b = stock_bars()
    s = screen.dollar_volume_screen(b)
    assert not s.iloc[:59].any().any()                     # needs a full 60-day window
    assert s.iloc[-1].sum() == 200
    # dollar volume = price x volume; volume rises with column position, so the top 200 are mostly the last columns
    assert s.iloc[-1][NAMES[-50:]].all() and not s.iloc[-1][NAMES[:50]].any()


def test_screen_has_no_look_ahead():
    b = stock_bars()
    before = screen.dollar_volume_screen(b).iloc[:80].copy()
    b2 = {k: v.copy() for k, v in b.items()}
    b2["volume"].iloc[81:, :100] *= 1000                   # future volume spike in the smallest names
    screen._cache.clear()
    assert screen.dollar_volume_screen(b2).iloc[:80].equals(before)


def test_screened_entries_and_random_null_use_the_pool():
    b = stock_bars()
    s = Every()
    sig = s.signals(b)
    assert (sig.entries == sig.pool).all().all()             # everything signals, only the pool survives
    r = RandomEntry(s, seed=0, base_signals=sig).signals(b)
    assert not (r.entries & ~sig.pool).any().any()           # random entries drawn only from the day's pool
    assert r.entries.any().any()


def test_equal_weight_with_pool_holds_only_pool_names():
    b = stock_bars(n=200)
    pool = screen.dollar_volume_screen(b)
    # crash every stock that's never in the pool: the screened equal weight mustn't notice
    out = [c for c in NAMES if not pool[c].any()]
    crashed = {k: v.copy() for k, v in b.items()}
    crashed["close"].loc[crashed["close"].index[100:], out] *= 0.1
    start, end = b["close"].index[70], b["close"].index[-1]
    a = benchmarks.equal_weight(b, start, end, symbols=NAMES, pool=pool)
    c = benchmarks.equal_weight(crashed, start, end, symbols=NAMES, pool=pool)
    assert np.allclose(a.to_numpy(), c.to_numpy())
    plain = benchmarks.equal_weight(crashed, start, end, symbols=NAMES)
    assert plain.iloc[-1] < a.iloc[-1] * 0.9


def _res(pnls):
    return type("R", (), {"trades": pd.DataFrame({"pnl": pnls})})()


def test_ex_top5_pnl():
    assert report.ex_top5_pnl(_res([100, 50, 40, 30, 20, -5, -6])) == -11
    assert report.ex_top5_pnl(_res([])) == 0


def test_ex_top5_check_applies_to_stock_strategies_only():
    class C:
        survivorship, name = "screened", "s"
        def __init__(self, universe): self.universe = universe
    eq = pd.Series(np.linspace(2000, 3000, 600), index=pd.bdate_range("2016-01-01", periods=600))
    m = {"ret_per_trade_pct": 0.05, "trades": 500, "sharpe": 3.0}
    def ev(universe):
        lumpy = type("R", (), {"equity": eq, "trades": pd.DataFrame({"pnl": [500.0] * 5 + [-1.0] * 50})})()
        return {"cls": C(universe), "variants": [{"in_sample_m": m}], "neighbours": [0.04],
                "random": pd.DataFrame({"ret_per_trade_pct": np.zeros(50) + 0.0001}),
                "best": {"in_sample_m": m, "validation_m": {"ret_per_trade_pct": 0.03, "sharpe": 1.0},
                         "in_sample": lumpy, "validation": lumpy}}
    bench = {"in_sample": {"ew": {"sharpe": 1.0}, "spy": {"sharpe": 0.9}}}
    stock = report.judge(ev([NAMES[0]]), bench, 10)
    etf = report.judge(ev(["XLK"]), bench, 10)
    assert not stock["checks"]["ex_top5"] and stock["verdict"] == "needs work"
    assert etf["checks"]["ex_top5"] and etf["verdict"] == "advance"


def test_equal_weight_holds_cash_while_pool_is_empty():
    """The screen needs 60 days: until then the screened baseline must sit in cash, not go NaN."""
    b = stock_bars(n=200)
    pool = screen.dollar_volume_screen(b)
    start, end = b["close"].index[0], b["close"].index[-1]
    eq = benchmarks.equal_weight(b, start, end, symbols=NAMES, pool=pool)
    assert eq.notna().all()
    first_invested = pool.any(axis=1).idxmax()
    assert (eq[eq.index <= first_invested] == eq.iloc[0]).all()      # flat (cash) through the warm-up
    assert eq.iloc[-1] != eq.iloc[0]


def test_unscreened_equal_weight_unchanged_by_cash_handling():
    b = stock_bars(n=150)
    start, end = b["close"].index[0], b["close"].index[-1]
    eq = benchmarks.equal_weight(b, start, end, symbols=NAMES)
    r = b["close"].pct_change().fillna(0.0)
    # first month: fully invested equal weight, minus 0.1% entry cost
    month1 = b["close"].index[b["close"].index.to_period("M") == b["close"].index[0].to_period("M")]
    expected = 2000 * 0.999 * (b["close"].loc[month1[-1]] / b["close"].loc[month1[0]]).mean()
    assert eq.loc[month1[-1]] == pytest.approx(expected, rel=1e-9)
