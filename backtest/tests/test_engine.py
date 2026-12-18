"""Engine fill rules, each checked on a tiny hand-built price series."""

import pandas as pd
import pytest

import engine
from strategies.base import Strategy, Signals

NO_SLIP = engine.Config(slippage=0.0, stop_slippage=0.0)


def make_bars(rows: dict) -> dict:
    """rows: {symbol: [(open, high, low, close), ...]} -> wide bars, one row per business day."""
    n = len(next(iter(rows.values())))
    dates = pd.bdate_range("2020-01-01", periods=n)
    out = {}
    for i, field in enumerate(("open", "high", "low", "close")):
        out[field] = pd.DataFrame({s: [r[i] for r in v] for s, v in rows.items()}, index=dates)
    out["volume"] = pd.DataFrame(1_000.0, index=dates, columns=list(rows))
    return out


class Scripted(Strategy):
    """Buys `buy` symbols on the days given, exits on the days given, ranks as given."""
    name, family = "scripted", "test"
    DEFAULTS = {"buy": {}, "sell": {}, "ranks": {}, "stop_pct": None, "target_pct": None, "max_hold_days": None}

    def generate_signals(self, bars):
        idx, cols = bars["close"].index, bars["close"].columns
        ent = pd.DataFrame(False, index=idx, columns=cols)
        ext = pd.DataFrame(False, index=idx, columns=cols)
        rank = pd.DataFrame(0.0, index=idx, columns=cols)
        for sym, days in self.buy.items():
            for d in days:
                ent.iloc[d, cols.get_loc(sym)] = True
        for sym, days in self.sell.items():
            for d in days:
                ext.iloc[d, cols.get_loc(sym)] = True
        for sym, r in self.ranks.items():
            rank[sym] = r
        return Signals(entries=ent, rank=rank, exits=ext)


def run(bars, **params):
    s = Scripted(**params)
    s.universe = list(bars["close"].columns)
    return engine.run(s, bars, config=NO_SLIP)


def test_signal_fills_at_next_open():
    bars = make_bars({"A": [(10, 10, 10, 10), (11, 12, 10.5, 11.5), (12, 12, 12, 12)]})
    t = run(bars, buy={"A": [0]}).trades
    assert t.iloc[0]["entry_date"] == bars["close"].index[1]
    assert t.iloc[0]["entry_price"] == 11          # day-1 open, not day-0 close


def test_stop_fills_at_stop_price_intraday():
    bars = make_bars({"A": [(100, 100, 100, 100), (100, 101, 99, 100), (99.5, 100, 97, 98)]})
    t = run(bars, buy={"A": [0]}, stop_pct=0.02).trades.iloc[0]
    assert t["reason"] == "stop" and not t["gapped"]
    assert t["exit_price"] == pytest.approx(98.0)   # stop level, not the 97 low


def test_gap_through_stop_fills_at_open():
    bars = make_bars({"A": [(100, 100, 100, 100), (100, 101, 99, 100), (90, 92, 89, 91)]})
    t = run(bars, buy={"A": [0]}, stop_pct=0.02).trades.iloc[0]
    assert t["reason"] == "stop" and t["gapped"]
    assert t["exit_price"] == 90                    # the gapped open, worse than the 98 stop


def test_gap_through_target_fills_at_open():
    bars = make_bars({"A": [(100, 100, 100, 100), (100, 101, 99, 100), (110, 112, 109, 111)]})
    t = run(bars, buy={"A": [0]}, target_pct=0.04).trades.iloc[0]
    assert t["reason"] == "target" and t["gapped"] and t["exit_price"] == 110


def test_stop_and_target_same_bar_assumes_stop_first():
    bars = make_bars({"A": [(100, 100, 100, 100), (100, 100, 100, 100), (100, 105, 97, 101)]})
    t = run(bars, buy={"A": [0]}, stop_pct=0.02, target_pct=0.04).trades.iloc[0]
    assert t["reason"] == "stop" and t["exit_price"] == pytest.approx(98.0)


def test_entry_day_range_counts_for_stop():
    bars = make_bars({"A": [(100, 100, 100, 100), (100, 100.5, 97, 99), (99, 99, 99, 99)]})
    t = run(bars, buy={"A": [0]}, stop_pct=0.02).trades.iloc[0]
    assert t["exit_date"] == bars["close"].index[1] and t["reason"] == "stop"


def test_signal_exit_fills_at_next_open():
    bars = make_bars({"A": [(10, 10, 10, 10), (10, 10, 10, 10), (10, 10, 10, 10), (12, 13, 11, 12)]})
    t = run(bars, buy={"A": [0]}, sell={"A": [2]}).trades.iloc[0]
    assert t["reason"] == "signal" and t["exit_price"] == 12 and t["exit_date"] == bars["close"].index[3]


def test_slippage_charged_on_both_sides():
    bars = make_bars({"A": [(100, 100, 100, 100), (100, 100, 100, 100), (110, 110, 110, 110)]})
    s = Scripted(buy={"A": [0]}, sell={"A": [1]})
    s.universe = ["A"]
    t = engine.run(s, bars, config=engine.Config(slippage=0.001)).trades.iloc[0]
    assert t["entry_price"] == pytest.approx(100.1) and t["exit_price"] == pytest.approx(109.89)
    assert t["slip_cost"] == pytest.approx(t["qty"] * (0.1 + 0.11))   # $0.10 in + $0.11 out per share


def test_intraday_stop_uses_stop_slippage_gapped_stop_uses_normal():
    cfg = engine.Config(slippage=0.001, stop_slippage=0.003)
    def stop_fill(day2):
        bars = make_bars({"A": [(100, 100, 100, 100), (100, 100, 100, 100), day2]})
        s = Scripted(buy={"A": [0]}, stop_pct=0.02)
        s.universe = ["A"]
        return engine.run(s, bars, config=cfg).trades.iloc[0]
    intraday = stop_fill((99.5, 100, 97, 98))
    gapped = stop_fill((90, 92, 89, 91))
    stop_level = 100.1 * 0.98                                   # entry 100 + 0.1% slippage
    assert intraday["exit_price"] == pytest.approx(stop_level * 0.997)
    assert gapped["exit_price"] == pytest.approx(90 * 0.999)   # gap already priced in at the open


def test_target_first_ordering_is_a_sensitivity_switch():
    bars = make_bars({"A": [(100, 100, 100, 100), (100, 100, 100, 100), (100, 105, 97, 101)]})
    s = Scripted(buy={"A": [0]}, stop_pct=0.02, target_pct=0.04)
    s.universe = ["A"]
    cfg = engine.Config(slippage=0.0, stop_slippage=0.0, same_bar_order="target_first")
    t = engine.run(s, bars, config=cfg).trades.iloc[0]
    assert t["reason"] == "target" and t["exit_price"] == pytest.approx(104.0)


def test_atr_stop_placed_from_signal_day_atr():
    # 15 days of 2-point ranges -> ATR14 = 2 at the signal day; 1.5x ATR stop = entry - 3
    flat = [(100, 101, 99, 100)] * 15
    bars = make_bars({"A": flat + [(100, 100.5, 98, 99), (99, 99, 96.5, 97)]})
    s = Scripted(buy={"A": [14]})
    s.universe = ["A"]
    s.stop_atr_mult = 1.5
    t = engine.run(s, bars, config=NO_SLIP).trades.iloc[0]
    assert t["reason"] == "stop" and t["exit_price"] == pytest.approx(97.0)   # 100 - 3, hit on day 16


def test_sizing_and_capital_limit_match_live_bot():
    """15% of a $2,000 balance = $300 each; the 7th buy would push deployed past $2,000."""
    syms = [f"S{i}" for i in range(8)]
    bars = make_bars({s: [(10, 10, 10, 10)] * 3 for s in syms})
    t = run(bars, buy={s: [0] for s in syms}).trades
    assert len(t) == 6
    assert t["cost"].round(2).eq(300.0).all()


def test_slots_go_to_highest_rank_then_symbol_name():
    syms = [f"S{i}" for i in range(8)]
    bars = make_bars({s: [(10, 10, 10, 10)] * 3 for s in syms})
    ranks = {"S7": 9, "S6": 8}                       # rest rank 0 -> tie, broken by name
    t = run(bars, buy={s: [0] for s in syms}, ranks=ranks).trades
    assert sorted(t["symbol"]) == ["S0", "S1", "S2", "S3", "S6", "S7"]


def test_size_tracks_realized_balance():
    """After a $300 position doubles, the next buy is 15% of $2,300."""
    bars = make_bars({"A": [(10, 10, 10, 10), (10, 10, 10, 10), (20, 20, 20, 20), (20, 20, 20, 20)],
                      "B": [(10, 10, 10, 10)] * 4})
    t = run(bars, buy={"A": [0], "B": [2]}, sell={"A": [1]}).trades.set_index("symbol")
    assert t.loc["A", "pnl"] == pytest.approx(300.0)
    assert t.loc["B", "cost"] == pytest.approx(0.15 * 2300)


def test_time_stop_exits_at_close():
    bars = make_bars({"A": [(10, 10, 10, 10)] * 2 + [(10, 11, 9.9, 10.5)] * 4})
    t = run(bars, buy={"A": [0]}, max_hold_days=2).trades.iloc[0]
    assert t["reason"] == "time" and t["hold_days"] == 2 and t["exit_price"] == 10.5


def test_open_positions_close_at_end():
    bars = make_bars({"A": [(10, 10, 10, 10), (10, 10, 10, 10), (11, 11, 11, 11)]})
    t = run(bars, buy={"A": [0]}).trades.iloc[0]
    assert t["reason"] == "end" and t["exit_price"] == 11
