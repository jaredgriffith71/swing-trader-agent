# Discovery plan

Committed before any discovery trial runs (cumulative discovery trials at commit: **0**).
Changes to this plan are made by committing an edit to this file — never silently in code.

## Fixed inputs (already locked)

- **Data:** Alpaca SIP daily bars, split/dividend adjusted, 2016-01 → 2026-06, split 60/20/20 into in-sample,
  validation and holdout. Holdout is locked (`holdout.py`, one run per strategy, log tracked in git).
- **Sizing:** as the live bot — $2,000 per strategy, 15% of realized balance per position, no buy past the balance.
- **Costs for ranking:** 0.1% per fill, 0.3% on intraday stop fills; gapped stops fill at the open.
  Information only, never used to rank or change anything: 0.1%-stop and low-cost (0.03% / 0.15%) runs.
- **Exit set** (`exit_set.json`, locked at `ebd6ad8`): **A** = 10-trading-day time exit;
  **B** = A + 1.5× ATR14 stop fixed at entry from signal-day data, never trailed. Applies to every strategy
  except the own-exit exemptions below. The live 1.8% / 4% bracket appears in every report as a reference to
  beat — never a candidate, never a trial.
- **Judging rules** (`report.py`): baselines (own random-entry distribution, equal weight, SPY), robustness
  (100+ trades, 60% of 6-month windows, half of parameter combos, neighbours, validation), luck bar from the
  cumulative trial count.

## Budget and caps

| | Limit | Enforced in |
|---|---|---|
| Total discovery trials | **650 hard ceiling** (22 strategies × 24 + 100 reserve) | `trials.log` refuses trial 651 |
| Per strategy | **24 trials** | `trials.log` refuses the 25th distinct variant of a strategy |
| Grid per strategy per exit set | **12 variants** (e.g. 2 params × 3 values, or 3 × 4) | `Strategy.grid()` refuses more |
| A/B strategies | ≤ 12 parameter combos × 2 exit configs = ≤ 24 trials | |
| Own-exit strategies | ≤ 12 variants, exit parameters included | |
| Reserve | 100 trials — Phase 6 overlays on finalists, and any re-runs | |

A trial is one distinct (strategy, parameters, exit config). In-sample and validation runs of the same variant
are one trial. Controls, engine-validation runs and the live-bracket reference are logged but never counted.
Every family report shows the running total against the 650 ceiling.

## Phase order (lowest turnover first)

### Phase 1 — Momentum (rebalance-based; own exits, exempt from A/B)

| Strategy | Universe | Status |
|---|---|---|
| Sector rotation | 11 sector ETFs | **clean test** (survivorship-free) |
| Dual momentum | 11 sector ETFs + cash | **clean test** (survivorship-free) |
| 6-month momentum | S&P 500 + Nasdaq-100 stocks | **upper bound** (survivorship) |
| 12-1 momentum | S&P 500 + Nasdaq-100 stocks | **upper bound** (survivorship) |
| Relative strength vs SPY | S&P 500 + Nasdaq-100 stocks | **upper bound** (survivorship) |

Monthly rebalance into the top N by the strategy's rank, sized by the normal rules (about 6 holdings). Expected
turnover ~15–50 trades a year. Survivorship flag on every stock-universe result: today's index members are
the ones that went up, so stock momentum results are reported as upper bounds. The ETF versions are the clean
tests. Needs before starting: the 6 missing sector ETFs (XLY, XLP, XLU, XLB, XLRE, XLC — XLC and XLRE start
in 2018 and 2015) and a rebalance helper in the engine.

### Phase 2 — Trend

| Strategy | Exits |
|---|---|
| Donchian breakout | **own exit** (channel exit is part of the definition; exit params counted as trials) |
| Supertrend | **own exit** (flip exit is part of the definition; exit params counted as trials) |
| SMA pullback | A / B |
| ADX filter (trend strength gate on an SMA trend entry) | A / B |
| 52-week high | A / B |

## Screened stock universe (from Phase 3 on)

Added after Phase 2 review; Phases 1 and 2 are **not** rerun on it.

- **Definition (fixed, never tuned):** on each signal day, the **top 200 of the 515 stocks by trailing 60-day
  average SIP dollar volume** (close × volume), measured as of that day's close. A stock can only be entered on a
  day it's in the screen. Positions already held aren't forced out when a stock leaves the screen.
- **Applies to:** every Phase 3 strategy, and the Phase 5 strength-based strategies (gap-and-hold, gap
  continuation).
- **Baselines use the same pool, date by date:** the random-entry null draws only from that day's screened
  stocks, and the equal-weight baseline holds that month's screened stocks (re-screened at each monthly
  rebalance).
- **Status:** results are labelled **"screened"** — eligible as finalists, but flagged: the screen removes most
  index-membership look-ahead, not all (a stock that traded heavily before joining an index still passes, as CVNA
  did in the Phase 1 diagnostic).

## Disqualifying check for every stock strategy

**P&L excluding the top 5 trades must be positive in both in-sample and validation.** Failing it means the
strategy can't advance. It was added after Phase 2 and applied to Phases 1–2 retroactively as **disqualify-only**:
it can turn a verdict down, never up. ETF strategies aren't subject to it.

### Phase 3 — Breakout / volatility (screened universe)

| Strategy | Exits |
|---|---|
| Volatility contraction | A / B |
| Inside day | A / B |
| Squeeze (Bollinger inside Keltner) | A / B |
| Volume surge | A / B |

Any breakout variant whose definition includes a trailing exit uses the own-exit exemption, with its exit
parameters counted as trials, inside the same 12-variant cap.

### Phase 4 — Mean reversion (A / B) — upper bound, kill test only

RSI(2), Bollinger band, down-N-days, IBS (internal bar strength), gap-down fade.
**Marked "upper bound" — not eligible as finalists.** Buying weakness in today's index members is the most
flattered case, and the screen doesn't fix it (survivors are exactly the stocks whose dips recovered). Run as a
**kill test only**: grids of **at most 6 variants per strategy** (so at most 12 trials with A/B). If even the
upper bound fails, the idea is dead.

### Phase 5 — Gap / event (A / B)

| Strategy | Notes |
|---|---|
| Gap-and-hold | buys at the gap day's open (same-day-open entry); screened universe |
| Gap continuation | buys at the next open after a gap-up day that closed strong; its own trials; screened universe |

**Gap fade dropped** (after Phase 4): for a long-only bot it means buying a gap-down, the same idea as Phase 4's
gap-down fade with only the entry moved from the next open to the gap open, and Phase 4 already failed it as an
upper bound. Its up-to-12 trials are saved.

Gap-day open fills use **0.3% slippage for ranking** (opening auctions are wide); the normal 0.1% stays as
information. A same-day-open strategy may use only that day's open and earlier data; its screen is as of the
previous close. Overnight vs intraday is a **descriptive split only** (where the returns come from), not a
strategy and not a trial. Needs before starting: same-day-open entries in the engine.

### Phase 6 — Overlays on finalists only (from the reserve)

Vol-scaled position sizing and the SPY regime gate (trade only when SPY is above its SMA200), applied to
strategies that advanced. Each overlay on each finalist is a trial.

Dropped from the original exit-variants family: ATR stop and time stop (now the locked set), trailing stops
(conflict with the locked no-trailing rule).

## Finalists

- **At most 3 finalists**, chosen **after Phase 5**, not phase by phase.
- Chosen from `reports/leaderboard.md` by its pre-set ranking only: survivors of every baseline and robustness
  check **and the luck (multiple-testing) check**, ordered by share of profitable 6-month windows, then share of
  profitable parameter combos, then validation per-trade return. No judgment calls, no re-ranking. (The luck
  check was added to the survivor rule after Phase 3, when inside_day topped the leaderboard while failing it.)
- Unscreened stock-universe results (Phases 1–2, Phase 4, gap fade) are upper bounds and labelled as such;
  screened-universe results are labelled "screened" and are eligible.
- **Strategies marked "upper bound" are not eligible as finalists.** Their verdict reads
  "not eligible (upper bound)" — never "advance" — with the underlying result shown alongside. They stay in the
  leaderboard, marked, but are excluded from the finalist ranking.
- **Post-hoc validity checks** (e.g. concentration in a few trades, index-membership look-ahead, data
  artifacts) **may disqualify a strategy but never rescue one.** A strategy that failed a pre-set check stays
  failed whatever a later check shows.
- **"No survivors" is an acceptable outcome.** If nothing passes, nothing advances to the holdout, and the
  conclusion is that none of these ideas beat the baselines under these costs.
- Phase 6 overlays are tried only on finalists, and each finalist gets exactly one holdout run.

## Phase 1 null

Rebalance strategies are judged against a **random-selection null**: on the same month-end days, hold the
same number of names the strategy holds that month, picked at random from the same eligible set (50 seeds).
This is used for both the random baseline and the luck bar. ETFs are eligible only once they have their own
data for the full lookback (XLC from its 2018-06-19 launch; XLRE predates the data).

## Skipped — need an earnings calendar

Post-earnings drift, pre-earnings run-up, earnings-gap continuation tied to actual report dates.

## Process per phase

1. Implement the family's strategies (grids within caps) and any engine support it needs; tests first.
2. Run the family once: in-sample + validation, all variants logged.
3. Generate `reports/family_<name>.md` and `reports/leaderboard.md`; stop and review before the next phase.
4. The holdout runs only when explicitly triggered, once per finalist.
