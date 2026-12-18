"""
The only way to read holdout data.

Every access outside discovery is appended to holdout_log.jsonl, which is
tracked in git. run_holdout() refuses to run a strategy that already has a
holdout run in the log, and before it reads any holdout data it:
  - checks the log is tracked in git and still contains every line of its
    committed version (so deleting or truncating it can't reset the guard)
  - appends the run and commits the log on its own
If any of that fails, the holdout isn't read.
"""

import json
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG  = ROOT / "holdout_log.jsonl"
REPO = ROOT.parent
LOG_REL = str(LOG.relative_to(REPO))


def _git(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True)


def _entries():
    if not LOG.exists():
        return []
    return [json.loads(line) for line in LOG.read_text().splitlines() if line.strip()]


def log_access(name: str, purpose: str, **extra):
    entry = {"at": datetime.now().isoformat(timespec="seconds"), "name": name, "purpose": purpose, **extra}
    with LOG.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def holdout_runs() -> list:
    return [e for e in _entries() if e["purpose"] == "holdout-run"]


def check_log_integrity():
    """Raise unless the log is tracked in git and no committed line has been removed."""
    if _git("ls-files", "--error-unmatch", LOG_REL).returncode != 0:
        raise PermissionError(f"{LOG_REL} is not tracked in git — commit it before any holdout run.")
    committed = _git("show", f"HEAD:{LOG_REL}")
    if committed.returncode != 0:
        raise PermissionError(f"{LOG_REL} is not in the last commit — commit it before any holdout run.")
    old = [l for l in committed.stdout.splitlines() if l.strip()]
    now = [l for l in (LOG.read_text().splitlines() if LOG.exists() else []) if l.strip()]
    if now[:len(old)] != old:
        raise PermissionError(f"{LOG_REL} no longer contains its committed history — refusing to run.")


def run_holdout(strategy, params: dict, run_fn):
    """
    Run `strategy` with `params` once on the holdout segment. `run_fn(bars, start)`
    receives discovery + holdout bars (discovery only as indicator warm-up) and the
    holdout start date, and returns the result. Refuses a second run per strategy.
    """
    import pandas as pd
    import data

    check_log_integrity()
    if any(e["name"] == strategy.name for e in holdout_runs()):
        raise PermissionError(f"Holdout already run for {strategy.name} — it can only be run once.")

    log_access(strategy.name, purpose="holdout-run", params=params)
    if _git("add", LOG_REL).returncode != 0 or \
       _git("commit", "-m", f"Holdout run: {strategy.name}", "--", LOG_REL).returncode != 0:
        raise PermissionError("Couldn't commit the holdout log — holdout not run.")

    bars = pd.concat([pd.read_parquet(data.DISCOVERY), pd.read_parquet(data.HOLDOUT_DIR / "holdout.parquet")])
    return run_fn(data.to_wide(bars), pd.Timestamp(data.splits()["holdout_start"]))
