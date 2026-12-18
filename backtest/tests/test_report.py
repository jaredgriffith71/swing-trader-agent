"""Finalist eligibility: upper-bound strategies never advance and are never ranked."""

import json

import numpy as np
import pandas as pd

import report


class Cls:
    def __init__(self, surv, universe=("XLK",)):
        self.survivorship, self.name, self.universe = surv, "s", list(universe)


def fake_eval(surv):
    eq = pd.Series(np.linspace(2000, 4000, 600), index=pd.bdate_range("2016-01-01", periods=600))
    res = type("R", (), {"equity": eq})()
    good = {"ret_per_trade_pct": 0.05, "trades": 500, "sharpe": 3.0}
    return {"cls": Cls(surv), "variants": [{"in_sample_m": good}], "neighbours": [0.04],
            "random": pd.DataFrame({"ret_per_trade_pct": np.random.default_rng(0).normal(0, 0.001, 50)}),
            "best": {"in_sample_m": good, "validation_m": {"ret_per_trade_pct": 0.03, "sharpe": 1.0}, "in_sample": res}}


BENCH = {"in_sample": {"ew": {"sharpe": 1.0}, "spy": {"sharpe": 0.9}}}


def test_upper_bound_never_advances():
    clean, upper = report.judge(fake_eval("clean"), BENCH, 10), report.judge(fake_eval("upper bound"), BENCH, 10)
    assert clean["verdict"] == "advance"
    assert upper["verdict"] == report.NOT_ELIGIBLE and upper["underlying"] == "advance"


def test_leaderboard_ranks_only_eligible(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "RESULTS", tmp_path)
    monkeypatch.setattr(report, "REPORTS", tmp_path)
    checks = {k: True for k in ("beats_random", "beats_ew", "beats_spy", "min_trades", "rolling_windows",
                                "param_share", "neighbours", "validation", "survives_luck")}
    m = {"ret_per_trade_pct": 0.01}
    rows = [{"strategy": n, "params": {}, "checks": checks, "win_share": w, "share_profitable": 1.0,
             "in_sample": m, "validation": m, "survivorship": s}
            for n, w, s in (("etf_a", 0.7, "clean"), ("stock_b", 0.9, "upper bound"), ("plain_c", 0.6, ""))]
    (tmp_path / "family_x.json").write_text(json.dumps(rows))
    report.leaderboard()
    md = (tmp_path / "leaderboard.md").read_text()
    ranked, rest = md.split("## Passed the checks but not eligible")
    assert "| 1 | x | etf_a" in ranked and "| 2 | x | plain_c" in ranked and "stock_b" not in ranked
    assert "| — | x | stock_b" in rest


def test_leaderboard_requires_luck_check(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "RESULTS", tmp_path)
    monkeypatch.setattr(report, "REPORTS", tmp_path)
    checks = {k: True for k in ("beats_random", "beats_ew", "beats_spy", "min_trades", "rolling_windows",
                                "param_share", "neighbours", "validation", "survives_luck", "ex_top5")}
    m = {"ret_per_trade_pct": 0.01}
    rows = [{"strategy": "lucky", "params": {}, "checks": {**checks, "survives_luck": False}, "win_share": 0.9,
             "share_profitable": 1.0, "in_sample": m, "validation": m, "survivorship": "screened"},
            {"strategy": "real", "params": {}, "checks": checks, "win_share": 0.6,
             "share_profitable": 1.0, "in_sample": m, "validation": m, "survivorship": "screened"}]
    (tmp_path / "family_x.json").write_text(json.dumps(rows))
    report.leaderboard()
    md = (tmp_path / "leaderboard.md").read_text()
    assert "| 1 | x | real" in md and "lucky" not in md
