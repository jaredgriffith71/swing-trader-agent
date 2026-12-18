"""Phase 1 (rebalance-based momentum): eligibility, cadence, the random-selection null."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import data
import engine
from strategies.controls import RandomRebalance
from strategies.momentum import (SectorRotation, DualMomentum, Momentum6, Momentum12_1, RelativeStrength,
                                 month_end_days)

ETFS = ["XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]


def etf_bars(n=400, late={"XLC": 250}, drift=None, seed=0, noise=0.01):
    """Random-walk ETF bars; symbols in `late` have no data before that row (not launched yet)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2017-01-02", periods=n)
    drift = drift or {e: 0.0003 * (i - 5) for i, e in enumerate(ETFS)}
    close = pd.DataFrame({e: 100 * np.exp(np.cumsum(drift[e] + noise * rng.standard_normal(n))) for e in ETFS}, index=idx)
    for sym, start in late.items():
        close.iloc[:start, close.columns.get_loc(sym)] = np.nan
    close["SPY"] = 100 * np.exp(np.cumsum(0.0002 + 0.01 * rng.standard_normal(n)))
    return {"open": close, "high": close, "low": close, "close": close, "volume": close * 0 + 1e6}


def test_month_end_days_are_last_trading_day_of_each_month():
    idx = pd.bdate_range("2020-01-01", "2020-04-30")
    me = month_end_days(idx)
    assert list(me) == [pd.Timestamp(d) for d in ("2020-01-31", "2020-02-28", "2020-03-31", "2020-04-30")]


@pytest.mark.parametrize("cls", [SectorRotation, DualMomentum])
def test_etf_strategies_only_use_etfs_that_existed(cls):
    """XLC has no bars before row 250: it can't be picked until it has a full lookback after launch."""
    bars = etf_bars(late={"XLC": 250}, drift={e: (0.002 if e == "XLC" else 0.0) for e in ETFS})
    s = cls(lookback_months=1, top_n=3)
    sig = s.generate_signals(bars)
    launch = bars["close"].index[250]
    first_ok = bars["close"].index[250 + 21]
    picked = sig.entries["XLC"]
    assert not picked[picked.index < first_ok].any()
    assert not sig.eligible["XLC"][sig.eligible.index < first_ok].any()
    assert picked[picked.index >= launch].any()          # once eligible, its strong drift gets it picked


def test_rebalance_signals_only_on_month_ends_and_exit_everything_else():
    bars = etf_bars(late={})
    s = SectorRotation(lookback_months=1, top_n=3)
    sig = s.generate_signals(bars)
    me = set(month_end_days(bars["close"].index))
    active = sig.entries.any(axis=1) | sig.exits.any(axis=1)
    assert set(active[active].index) <= me
    for d in sorted(me)[2:]:
        if sig.entries.loc[d].any():
            assert sig.entries.loc[d].sum() == 3
            assert (sig.entries.loc[d] ^ sig.exits.loc[d]).all()   # every ETF is either target or exit


def test_dual_momentum_holds_cash_when_nothing_is_up():
    bars = etf_bars(late={}, drift={e: -0.003 for e in ETFS}, noise=0.001)
    sig = DualMomentum(lookback_months=1, top_n=3).generate_signals(bars)
    late = sig.entries.index > sig.entries.index[100]
    assert not sig.entries[late].any().any()


def test_engine_holds_top_n_and_swaps_at_month_end():
    bars = etf_bars(late={}, drift={e: 0.0005 * i for i, e in enumerate(ETFS)}, noise=0.0005)  # XLY, XLV, XLU strongest
    s = SectorRotation(lookback_months=1, top_n=3)
    res = engine.run(s, bars, config=engine.Config(slippage=0, stop_slippage=0))
    assert set(res.trades["symbol"]) == {"XLY", "XLV", "XLU"}          # bought once, held while they stay on top
    assert (res.trades["reason"] == "end").all()


def test_stock_momentum_scores_skip_recent_month():
    idx = pd.bdate_range("2018-01-01", periods=300)
    close = pd.DataFrame({"A": np.linspace(100, 200, 300), "B": np.linspace(100, 150, 300)}, index=idx)
    bars = {"open": close, "high": close, "low": close, "close": close, "volume": close * 0 + 1e6}
    s = Momentum12_1(top_n=3); s.universe = ["A", "B"]
    score = s.score(bars)
    d = idx[-1]
    assert score.loc[d, "A"] == pytest.approx(close["A"].iloc[-1 - 21] / close["A"].iloc[-1 - 252] - 1)


def test_relative_strength_requires_beating_spy():
    bars = etf_bars(late={})
    s = RelativeStrength(lookback_months=3, top_n=3); s.universe = ETFS
    sig = s.generate_signals(bars)
    excess = s.score(bars)
    for d in sig.entries.index[sig.entries.any(axis=1)]:
        assert (excess.loc[d, sig.entries.loc[d]] > 0).all()


def test_random_null_matches_cadence_and_holdings_count():
    bars = etf_bars(late={"XLC": 250})
    base = DualMomentum(lookback_months=1, top_n=3)
    base_sig = base.generate_signals(bars)
    seen = []
    for seed in range(3):
        r = RandomRebalance(base, seed=seed, base_signals=base_sig).generate_signals(bars)
        assert (r.entries.sum(axis=1) == base_sig.entries.sum(axis=1)).all()      # same count every month
        assert not (r.entries & ~base_sig.eligible).any().any()                  # only eligible ETFs
        assert set(r.entries.index[r.entries.any(axis=1)]) <= set(month_end_days(bars["close"].index))
        seen.append(r.entries)
    assert not seen[0].equals(seen[1])


@pytest.mark.skipif(not data.DISCOVERY.exists(), reason="no data cache")
def test_launch_dates_in_data():
    b = pd.read_parquet(data.DISCOVERY, columns=["symbol", "date"])
    first = b.groupby("symbol")["date"].min()
    assert first["XLC"] == pd.Timestamp("2018-06-19")              # XLC began trading 2018-06-19
    assert first["XLRE"] == pd.Timestamp(data.splits()["first_day"])  # launched Oct 2015, before the data starts
    for e in ETFS:
        assert e in first.index


def test_engine_swaps_when_leadership_changes():
    """XLB leads for 200 days then collapses while XLY takes over: XLB is sold at a month-start open, XLY bought."""
    idx = pd.bdate_range("2017-01-02", periods=400)
    t = np.arange(400)
    close = pd.DataFrame({e: 100 + 0.01 * t for e in ETFS}, index=idx)
    close["XLB"] = np.where(t < 200, 100 + 0.5 * t, 200 - 0.5 * (t - 200))
    close["XLY"] = np.where(t < 200, 100.0, 100 + 0.5 * (t - 200))
    close["SPY"] = 100.0
    bars = {"open": close, "high": close, "low": close, "close": close, "volume": close * 0 + 1e6}
    res = engine.run(SectorRotation(lookback_months=1, top_n=1), bars, config=engine.Config(slippage=0, stop_slippage=0))
    xlb = res.trades[res.trades["symbol"] == "XLB"].iloc[0]
    assert xlb["reason"] == "signal" and xlb["exit_date"] > idx[200]
    assert xlb["exit_date"] == idx[idx.searchsorted(xlb["exit_date"])]
    assert xlb["exit_date"].month != idx[idx.get_loc(xlb["exit_date"]) - 1].month     # first trading day of a month
    xly = res.trades[res.trades["symbol"] == "XLY"].iloc[0]
    assert xly["entry_date"] == xlb["exit_date"]                                       # swapped at the same open


def test_report_uses_random_selection_null_for_rebalance(monkeypatch):
    import report
    used = []
    real = engine.run
    monkeypatch.setattr(report.engine, "run", lambda s, *a, **k: used.append(type(s).__name__) or real(s, *a, **k))
    bars = etf_bars(late={})
    df, _ = report.random_distribution(SectorRotation(lookback_months=1, top_n=3), bars, None, None,
                                       report.CONSERVATIVE, seeds=3)
    assert set(used) == {"RandomRebalance"} and len(df) == 3
