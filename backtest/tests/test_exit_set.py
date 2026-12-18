"""The locked exit set: definitions, exemption for rebalance strategies, trial counting."""

import pandas as pd
import pytest

import engine
import exit_set
import trials
from strategies.base import Strategy, Signals
from tests.test_engine import make_bars


class Sig(Strategy):
    name, family = "sig", "test"
    universe = ["A"]
    DEFAULTS = {"stop_pct": 0.02, "target_pct": 0.05, "max_hold_days": None}

    def generate_signals(self, bars):
        idx = bars["close"].index
        ent = pd.DataFrame(False, index=idx, columns=self.universe); ent.iloc[14, 0] = True
        ext = pd.DataFrame(False, index=idx, columns=self.universe); ext.iloc[16, 0] = True
        return Signals(entries=ent, rank=ent.astype(float), exits=ext)


class Rebal(Sig):
    name = "rebal"
    rebalance = True


def test_set_matches_locked_json():
    a, b = exit_set.apply(Sig(), "A"), exit_set.apply(Sig(), "B")
    for s in (a, b):
        assert s.max_hold_days == 10 and s.stop_pct is None and s.target_pct is None and not s.use_signal_exits
    assert a.stop_atr_mult is None
    assert (b.stop_atr_mult, b.stop_atr_period) == (1.5, 14)
    assert exit_set.labels_for(Sig) == ["A", "B"]


def test_set_overrides_strategy_exits_and_signal_exits():
    """Under A the strategy's own 2% stop, 5% target and day-16 exit signal are ignored: out on day 10."""
    bars = make_bars({"A": [(100, 101, 99, 100)] * 15 + [(100, 106, 97, 100)] * 15})
    t = engine.run(exit_set.apply(Sig(), "A"), bars, config=engine.Config(slippage=0, stop_slippage=0)).trades.iloc[0]
    assert t["reason"] == "time" and t["hold_days"] == 10


def test_stop_fixed_at_entry_never_trails():
    """B's stop is set once from signal-day ATR; a later rally doesn't move it."""
    rows = [(100, 101, 99, 100)] * 15 + [(100, 104, 99.9, 104), (104, 110, 103, 110), (110, 110, 96.9, 97)]
    t = engine.run(exit_set.apply(Sig(), "B"), make_bars({"A": rows}),
                   config=engine.Config(slippage=0, stop_slippage=0)).trades.iloc[0]
    assert t["reason"] == "stop" and t["exit_price"] == pytest.approx(100 - 1.5 * 2)


def test_rebalance_strategies_are_exempt():
    assert exit_set.labels_for(Rebal) == ["own"]
    with pytest.raises(ValueError):
        exit_set.apply(Rebal(), "A")
    with pytest.raises(ValueError):
        exit_set.apply(Sig(), "own")


def test_live_bracket_is_reference_with_live_levels():
    r = exit_set.live_bracket(Sig())
    assert (r.stop_pct, r.target_pct, r.max_hold_days, r.use_signal_exits) == (0.018, 0.04, None, False)


def test_each_variant_counts_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(trials, "DB", tmp_path / "t.sqlite")
    for params in ({"n": 10}, {"n": 20}):
        for label in exit_set.LABELS:
            for seg in ("in_sample", "validation"):        # segments don't add trials
                trials.log("trend", "donchian", {**params, "exit": label}, seg, {})
    trials.log("control", "random", {"seed": 1}, "in_sample", {})   # controls never count
    assert trials.count() == 4


def test_budget_ceiling_and_per_strategy_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(trials, "DB", tmp_path / "t.sqlite")
    monkeypatch.setattr(trials, "BUDGET", 30)
    for i in range(24):
        trials.log("trend", "s1", {"n": i}, "in_sample", {})
    trials.log("trend", "s1", {"n": 0}, "validation", {})        # same variant, other segment: not new
    with pytest.raises(trials.BudgetExceeded, match="cap 24"):
        trials.log("trend", "s1", {"n": 24}, "in_sample", {})
    for i in range(6):
        trials.log("trend", "s2", {"n": i}, "in_sample", {})
    with pytest.raises(trials.BudgetExceeded, match="ceiling 30"):
        trials.log("trend", "s3", {"n": 0}, "in_sample", {})
    trials.log("control", "random", {"seed": 99}, "in_sample", {})  # controls never blocked or counted
    assert trials.count() == 30
    with pytest.raises(trials.BudgetExceeded):                       # a whole family is checked up front
        trials.check_budget([("s4", {"n": 0})])


def test_grid_cap_is_12():
    class Big(Strategy):
        name = "big"
        PARAM_GRID = {"a": [1, 2, 3, 4], "b": [1, 2, 3, 4]}
    class Ok(Strategy):
        name = "ok"
        PARAM_GRID = {"a": [1, 2, 3], "b": [1, 2, 3, 4]}
    assert len(Ok.grid()) == 12
    with pytest.raises(ValueError, match="cap 12"):
        Big.grid()
