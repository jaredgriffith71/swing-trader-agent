"""
Symbol lists, read from the live bot's agent.py without importing it (importing
agent.py needs the bot's API keys and its Claude/LangGraph stack). Parsing the
literals keeps the backtest on exactly the lists the live bot trades.
"""

import ast
from pathlib import Path

_AGENT = Path(__file__).resolve().parent.parent / "agent.py"
_NAMES = ("SP500_FULL", "NASDAQ_100", "SECTOR_ETFS")


def _load():
    found = {}
    for node in ast.parse(_AGENT.read_text()).body:
        if (isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id in _NAMES):
            found[node.targets[0].id] = ast.literal_eval(node.value)
    missing = set(_NAMES) - set(found)
    if missing:
        raise RuntimeError(f"agent.py no longer defines {missing}")
    return found


_lists = _load()
SP500       = sorted(set(_lists["SP500_FULL"]))
NASDAQ_100  = sorted(set(_lists["NASDAQ_100"]))
SECTOR_ETFS = _lists["SECTOR_ETFS"]                       # {"XLK": [...], ...}
SECTOR_STOCKS = sorted({s for v in SECTOR_ETFS.values() for s in v})
STOCK_TO_ETF  = {s: etf for etf, v in SECTOR_ETFS.items() for s in v}

# All 11 SPDR sector ETFs, for the survivorship-free rotation tests. XLRE and XLC
# launched later than the others; strategies only use an ETF once it has data.
SECTOR_ETFS_ALL = ["XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]

BENCHMARK = "SPY"
STOCKS = sorted((set(SP500) | set(NASDAQ_100)) - set(SECTOR_ETFS_ALL) - {BENCHMARK})
ALL_SYMBOLS = sorted(set(SP500) | set(NASDAQ_100) | set(SECTOR_STOCKS)
                     | set(SECTOR_ETFS_ALL) | {BENCHMARK})
