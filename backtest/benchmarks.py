"""
Fully-invested benchmarks (not engine strategies): buy-and-hold SPY and an
equal-weight portfolio of the stock universe, rebalanced monthly. Both pay
the ordinary 0.1% slippage on what they trade.
"""

import numpy as np
import pandas as pd

import universe as U


def spy_buy_hold(bars, start, end, capital=2000.0, slippage=0.001) -> pd.Series:
    o, c = bars["open"]["SPY"], bars["close"]["SPY"]
    days = c.index[(c.index >= pd.Timestamp(start)) & (c.index <= pd.Timestamp(end))]
    shares = capital / (o.loc[days[0]] * (1 + slippage))
    eq = shares * c.loc[days]
    eq.iloc[-1] = shares * c.loc[days[-1]] * (1 - slippage)
    return eq


def equal_weight(bars, start, end, capital=2000.0, slippage=0.001, symbols=None, pool=None) -> pd.Series:
    """
    Equal weight across every stock with a price, rebalanced on the first trading day of each month.
    With `pool` (date x symbol booleans), each rebalance holds only the stocks in the pool at the
    previous close — the screened universe, re-screened monthly.
    """
    symbols = symbols or sorted(set(U.SP500) | set(U.NASDAQ_100))
    c = bars["close"].reindex(columns=symbols)
    days = c.index[(c.index >= pd.Timestamp(start)) & (c.index <= pd.Timestamp(end))]
    c = c.loc[days]
    rets = c.pct_change().fillna(0.0)
    month = pd.Series(days.to_period("M"), index=days)
    rebalance = month != month.shift(1)

    # weights are the invested fractions; whatever isn't invested is cash at 0%
    value, weights, eq = capital, np.zeros(len(symbols)), {}
    for i, d in enumerate(days):
        if weights.sum() > 0:
            r = np.nan_to_num(rets.loc[d].to_numpy())
            growth = weights * (1 + r)
            port = growth.sum() + (1 - weights.sum())
            value *= port
            weights = growth / port
        if rebalance.loc[d]:
            live = c.loc[d].notna().to_numpy()
            if pool is not None:
                prev = pool.index[pool.index < d]
                live = live & (pool.loc[prev[-1]].reindex(symbols).fillna(False).to_numpy(bool)
                               if len(prev) else np.zeros(len(symbols), bool))
            # nothing eligible (e.g. the screen's 60-day warm-up): stay in cash
            target = live / live.sum() if live.sum() else np.zeros(len(symbols))
            value *= 1 - slippage * np.abs(target - weights).sum()
            weights = target
        eq[d] = value
    out = pd.Series(eq)
    out.iloc[-1] *= 1 - slippage * weights.sum()      # sell everything at the end
    return out
