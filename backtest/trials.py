"""
Trial log: every strategy variant run, with its parameters and results, in
results/trials.sqlite. The running count is what the multiple-testing
adjustment is based on, so nothing gets run without being logged here.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np

DB = Path(__file__).resolve().parent / "results" / "trials.sqlite"

# DISCOVERY_PLAN.md — changing these means committing an edit to that plan
BUDGET = 650                 # total discovery trials, hard ceiling
PER_STRATEGY = 24            # trials per strategy
NON_TRIAL_FAMILIES = ("validation", "control", "reference")


class BudgetExceeded(RuntimeError):
    pass


def _conn():
    DB.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS trials (
        id INTEGER PRIMARY KEY, at TEXT, family TEXT, strategy TEXT,
        params TEXT, segment TEXT, metrics TEXT)""")
    return c


def _clean(d):
    return {k: (None if isinstance(v, float) and np.isnan(v) else
                float(v) if isinstance(v, (np.floating, np.integer)) else v) for k, v in d.items()}


def _key(params) -> str:
    return json.dumps(params, sort_keys=True)


def _existing(c, strategy=None):
    q, args = "SELECT DISTINCT strategy, params FROM trials WHERE family NOT IN (?,?,?)", list(NON_TRIAL_FAMILIES)
    if strategy:
        q += " AND strategy = ?"; args.append(strategy)
    return {(s, p) for s, p in c.execute(q, args).fetchall()}


def check_budget(planned) -> int:
    """
    planned: [(strategy, params), ...] about to run. Raises BudgetExceeded unless every
    new variant fits under BUDGET and PER_STRATEGY. Returns how many would be new.
    """
    with _conn() as c:
        have = _existing(c)
        new = {(s, _key(p)) for s, p in planned} - have
        if len(have) + len(new) > BUDGET:
            raise BudgetExceeded(f"{len(new)} new trials would take the total to {len(have) + len(new)} "
                                 f"(ceiling {BUDGET})")
        for strat in {s for s, _ in new}:
            n = len({k for k in have if k[0] == strat}) + len({k for k in new if k[0] == strat})
            if n > PER_STRATEGY:
                raise BudgetExceeded(f"{strat} would have {n} trials (cap {PER_STRATEGY})")
        return len(new)


def log(family, strategy, params, segment, metrics) -> int:
    if family not in NON_TRIAL_FAMILIES:
        check_budget([(strategy, params)])
    with _conn() as c:
        cur = c.execute("INSERT INTO trials (at, family, strategy, params, segment, metrics) VALUES (?,?,?,?,?,?)",
                        (datetime.now().isoformat(timespec="seconds"), family, strategy,
                         _key(params), segment, json.dumps(_clean(metrics))))
        return cur.lastrowid


def count(family=None, exclude_families=NON_TRIAL_FAMILIES) -> int:
    """Distinct (strategy, params) variants tried — engine-validation and control runs excluded by default."""
    q, args = "SELECT COUNT(DISTINCT strategy || params) FROM trials WHERE 1=1", []
    if family:
        q += " AND family = ?"; args.append(family)
    for f in exclude_families:
        q += " AND family != ?"; args.append(f)
    with _conn() as c:
        return c.execute(q, args).fetchone()[0]
