"""Summary statistics for an engine Result."""

import numpy as np
import pandas as pd


def sharpe(equity: pd.Series) -> float:
    """Annualized Sharpe of daily equity changes (no risk-free rate)."""
    r = equity.pct_change().dropna()
    return float(r.mean() / r.std() * np.sqrt(252)) if len(r) > 1 and r.std() > 0 else np.nan


def equity_stats(equity: pd.Series) -> dict:
    """Return/drawdown stats for a plain equity curve (benchmarks)."""
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1e-9)
    tot = equity.iloc[-1] / equity.iloc[0] - 1
    return {"total_return": tot, "cagr": (1 + tot) ** (1 / years) - 1,
            "max_drawdown": (equity / equity.cummax() - 1).min(), "sharpe": sharpe(equity)}


def summarize(result) -> dict:
    t, eq, cap = result.trades, result.equity, result.config.capital
    n = len(t)
    wins, losses = t[t["pnl"] > 0], t[t["pnl"] <= 0]
    peak = eq.cummax()
    dd = (eq / peak - 1).min() if len(eq) else 0.0
    stops = t[t["reason"] == "stop"]
    years = max((result.end - result.start).days / 365.25, 1e-9)
    final = eq.iloc[-1] if len(eq) else cap
    out = {
        "trades": n,
        "trades_per_year": n / years,
        "win_rate": len(wins) / n if n else np.nan,
        "avg_win_pct": wins["pnl_pct"].mean() if len(wins) else np.nan,
        "avg_loss_pct": losses["pnl_pct"].mean() if len(losses) else np.nan,
        "win_loss_ratio": (wins["pnl_pct"].mean() / -losses["pnl_pct"].mean())
                          if len(wins) and len(losses) and losses["pnl_pct"].mean() < 0 else np.nan,
        "pnl_per_trade": t["pnl"].mean() if n else np.nan,
        "ret_per_trade_pct": t["pnl_pct"].mean() if n else np.nan,
        "total_pnl": t["pnl"].sum(),
        "total_return": final / cap - 1,
        "cagr": (final / cap) ** (1 / years) - 1 if final > 0 else -1.0,
        "max_drawdown": dd,
        "sharpe": sharpe(eq),
        "avg_hold_days": t["hold_days"].mean() if n else np.nan,
        "stop_gap_share": stops["gapped"].mean() if len(stops) else np.nan,
    }
    for reason in ("stop", "target", "signal", "time", "end"):
        out[f"exit_{reason}"] = (t["reason"] == reason).mean() if n else np.nan
    return out


def fmt_table(rows: dict) -> str:
    """{label: summarize() dict} -> markdown table of the main stats."""
    cols = [("trades", "Trades", "{:.0f}"), ("win_rate", "Win %", "{:.1%}"),
            ("avg_win_pct", "Avg win", "{:+.2%}"), ("avg_loss_pct", "Avg loss", "{:+.2%}"),
            ("ret_per_trade_pct", "Per trade", "{:+.2%}"), ("total_return", "Total return", "{:+.1%}"),
            ("max_drawdown", "Max DD", "{:.1%}"), ("avg_hold_days", "Avg hold (days)", "{:.1f}"),
            ("exit_stop", "Stop exits", "{:.0%}"), ("exit_target", "Target exits", "{:.0%}"),
            ("exit_signal", "Signal exits", "{:.0%}")]
    head = "| | " + " | ".join(c[1] for c in cols) + " |\n|---|" + "---:|" * len(cols) + "\n"
    body = ""
    for label, m in rows.items():
        cells = []
        for key, _, f in cols:
            v = m.get(key)
            cells.append("—" if v is None or (isinstance(v, float) and np.isnan(v)) else f.format(v))
        body += f"| {label} | " + " | ".join(cells) + " |\n"
    return head + body
