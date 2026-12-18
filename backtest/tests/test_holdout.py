"""The holdout guard: tracked log, no truncation, one run per strategy, commit before reading."""

import json
import subprocess

import pandas as pd
import pytest

import data
import holdout


class Strat:
    name = "toy"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    git = lambda *a: subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)
    git("init", "-q"); git("config", "user.email", "t@t"); git("config", "user.name", "t")
    log = tmp_path / "holdout_log.jsonl"
    log.write_text("")
    monkeypatch.setattr(holdout, "REPO", tmp_path)
    monkeypatch.setattr(holdout, "LOG", log)
    monkeypatch.setattr(holdout, "LOG_REL", "holdout_log.jsonl")
    bars = pd.DataFrame({"symbol": ["SPY"], "date": [pd.Timestamp("2024-06-03")], "open": [1.0],
                         "high": [1.0], "low": [1.0], "close": [1.0], "volume": [1.0]})
    (tmp_path / "h").mkdir()
    bars.assign(date=pd.Timestamp("2024-05-01")).to_parquet(tmp_path / "d.parquet")
    bars.to_parquet(tmp_path / "h" / "holdout.parquet")
    (tmp_path / "s.json").write_text(json.dumps({"holdout_start": "2024-05-21"}))
    monkeypatch.setattr(data, "DISCOVERY", tmp_path / "d.parquet")
    monkeypatch.setattr(data, "HOLDOUT_DIR", tmp_path / "h")
    monkeypatch.setattr(data, "SPLITS", tmp_path / "s.json")
    return tmp_path, git


def test_refuses_when_log_untracked(repo):
    with pytest.raises(PermissionError, match="not tracked"):
        holdout.run_holdout(Strat(), {}, lambda b, s: "ran")


def test_runs_once_and_commits_before_reading(repo):
    path, git = repo
    git("add", "holdout_log.jsonl"); git("commit", "-qm", "log")
    seen = {}
    def run_fn(bars, start):
        # by the time holdout data is handed over, the run is already committed
        seen["committed"] = "toy" in subprocess.run(["git", "-C", str(path), "show", "HEAD:holdout_log.jsonl"],
                                                    capture_output=True, text=True).stdout
        return "ran"
    assert holdout.run_holdout(Strat(), {"p": 1}, run_fn) == "ran"
    assert seen["committed"]
    with pytest.raises(PermissionError, match="already run"):
        holdout.run_holdout(Strat(), {"p": 1}, run_fn)


def test_refuses_when_log_truncated(repo):
    path, git = repo
    holdout.log_access("toy", purpose="holdout-run")
    git("add", "holdout_log.jsonl"); git("commit", "-qm", "log")
    (path / "holdout_log.jsonl").write_text("")          # wipe it to "reset" the guard
    with pytest.raises(PermissionError, match="committed history"):
        holdout.run_holdout(Strat(), {}, lambda b, s: "ran")
