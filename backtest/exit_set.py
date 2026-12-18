"""
The locked exit set (exit_set.json). Family runs get their exits only from
here: apply() returns a copy of a strategy with the set's exit rules and its
own signal exits switched off. Rebalance-based strategies are exempt.
"""

import copy
import json
from pathlib import Path

SET = json.loads((Path(__file__).resolve().parent / "exit_set.json").read_text())
if not SET.get("locked"):
    raise RuntimeError("exit_set.json is not locked")

LABELS = list(SET["configs"])                      # ["A", "B"]
OWN = "own"                                        # rebalance strategies keep their exits


def exempt(s) -> bool:
    """Rebalance strategies and strategies whose exit is part of their definition keep their own exits."""
    return bool(getattr(s, "rebalance", False) or getattr(s, "own_exit", False))


def labels_for(strategy_cls) -> list:
    return [OWN] if exempt(strategy_cls) else LABELS


def apply(strategy, label: str):
    """Copy of `strategy` with exit config `label` from the locked set (or unchanged for OWN)."""
    if label == OWN:
        if not exempt(strategy):
            raise ValueError(f"{strategy.name} isn't exempt; it must use the exit set")
        return strategy
    if exempt(strategy):
        raise ValueError(f"{strategy.name} keeps its own exits and is exempt from the exit set")
    cfg = SET["configs"][label]
    s = copy.copy(strategy)
    s.stop_pct = None
    s.target_pct = None
    s.max_hold_days = cfg["time_exit"]["trading_days"]
    stop = cfg["stop"]
    s.stop_atr_mult = stop["multiplier"] if stop else None
    s.stop_atr_period = stop["atr_period"] if stop else 14
    s.use_signal_exits = False
    s.exit_label = label
    return s


def live_bracket(strategy):
    """Reference only (never a candidate): the strategy's entries with the live bot's 1.8% / 4% bracket."""
    ref = SET["reference_not_candidate"]
    s = copy.copy(strategy)
    s.stop_pct, s.target_pct = ref["stop_pct"], ref["target_pct"]
    s.max_hold_days, s.stop_atr_mult = None, None
    s.use_signal_exits = False
    s.exit_label = "live bracket"
    return s
