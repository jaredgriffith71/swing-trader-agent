# backtest/ — strategy research framework

Separate from the live bot: nothing here imports or changes agent.py's live code
(symbol lists are parsed from it), and nothing here deploys.

```
python -m venv .venv && .venv/bin/pip install -r requirements.txt
railway run -- .venv/bin/python -c "import universe, data; data.download(universe.ALL_SYMBOLS)"
.venv/bin/python -m pytest tests -q
railway run -- env PUB_DB_URL=... .venv/bin/python validate_live.py   # engine check vs live A1/D1
```

- `data.py` — adjusted SIP daily bars, cached and split into in-sample (60%) / validation (20%) /
  holdout (20%) of 2016-01 – 2026-06, plus the live era (2026-07 on). Discovery code reads only
  `load_discovery()`; the holdout and live files sit in their own folders.
- `holdout.py` — the only reader of holdout data; logs every access, one run per strategy.
- `engine.py` — fills and sizing (each strategy: $2,000, 15% per position, no buy past the balance).
- `strategies/` — strategy classes (max 3 params, 3–5 values each, explicit `rank`).
- `trials.py` — every variant run is logged to `results/trials.sqlite`.
- `reports/` — generated markdown reports.
