"""
database.py — Trade logging + strategy capital tracking

Tables:
  - trades: every trade tagged with strategy
  - strategy_capital: virtual $2k per strategy, updated after every trade
  - strategy_baselines: snapshots of strategy_capital at a labeled point
    (e.g. "restart") so reports can show performance since then
  - agent_logs: cycle summaries
"""

import os
from datetime import datetime
from sqlalchemy import create_engine, Column, String, Float, DateTime, Text, Integer, UniqueConstraint, inspect, text, func
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


class Trade(Base):
    __tablename__ = "trades"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    order_id     = Column(String, unique=True, nullable=True)
    symbol       = Column(String, nullable=False)
    side         = Column(String, nullable=False)
    qty          = Column(Float, nullable=False)
    entry_price  = Column(Float, nullable=True)
    exit_price   = Column(Float, nullable=True)
    pnl          = Column(Float, nullable=True)
    pnl_pct      = Column(Float, nullable=True)
    status       = Column(String, default="open")       # open / closed
    strategy     = Column(String, nullable=True)        # e.g. A1_sector_sma200
    reason       = Column(Text, nullable=True)
    entry_at     = Column(DateTime, default=datetime.utcnow)
    exit_at      = Column(DateTime, nullable=True)
    # P&L is booked when the close is sent, at that moment's price; once the
    # close order fills, apply_exit_fill() corrects it to the real fill.
    exit_order_id  = Column(String, nullable=True)
    fill_reconciled = Column(Integer, nullable=True)    # 0 = awaiting fill, 1 = corrected


class StrategyCapital(Base):
    __tablename__ = "strategy_capital"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    strategy        = Column(String, unique=True, nullable=False)
    starting_capital = Column(Float, default=2000.0)
    current_capital  = Column(Float, default=2000.0)
    total_pnl        = Column(Float, default=0.0)
    daily_pnl        = Column(Float, default=0.0)       # reset to 0 at market open each day
    total_trades     = Column(Integer, default=0)
    winning_trades   = Column(Integer, default=0)
    losing_trades    = Column(Integer, default=0)
    updated_at       = Column(DateTime, default=datetime.utcnow)


class StrategyBaseline(Base):
    """strategy_capital as it stood at a labeled point in time — a reference
    to measure from, not a reset (strategy_capital keeps its all-time totals)."""
    __tablename__ = "strategy_baselines"
    __table_args__ = (UniqueConstraint("label", "strategy"),)

    id             = Column(Integer, primary_key=True, autoincrement=True)
    label          = Column(String, nullable=False)
    strategy       = Column(String, nullable=False)
    taken_at       = Column(DateTime, nullable=False)
    capital        = Column(Float, nullable=False)
    total_pnl      = Column(Float, nullable=False)
    total_trades   = Column(Integer, nullable=False)
    winning_trades = Column(Integer, nullable=False)
    losing_trades  = Column(Integer, nullable=False)


class AgentLog(Base):
    __tablename__ = "agent_logs"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    run_at     = Column(DateTime, default=datetime.utcnow)
    summary    = Column(Text, nullable=True)
    raw_output = Column(Text, nullable=True)


# ── All strategy tags ────────────────────────────────────────────────
STRATEGIES = [
    "A1_sector_sma200",
    "C1_screener_sma200",
    "D1_nasdaq100_sma200",
    "Mark",
    "Earnings",
    "Rocket",
]

STARTING_CAPITAL = 2000.0


def get_engine():
    url = os.environ.get("DATABASE_URL", "")
    # Name the driver explicitly: SQLAlchemy 2.1 changed the default for a bare
    # "postgresql://" URL from psycopg2 to psycopg (v3), which isn't installed
    # (requirements.txt pins nothing, so a fresh build picks up new versions).
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg2://" + url[len(prefix):]
            break
    return create_engine(url)


def _migrate_schema(engine):
    """Add model columns missing from already-existing tables.

    create_all() only creates tables that don't exist yet — it never alters
    a table that's already there, so columns added to a model after the
    table was first created must be patched in here.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing_cols:
                    continue
                col_type = column.type.compile(dialect=engine.dialect)
                conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {column.name} {col_type}"))
                print(f"[database] Migrated: added {table.name}.{column.name} ({col_type})")


def init_db():
    engine = get_engine()
    Base.metadata.create_all(engine)
    _migrate_schema(engine)

    # Seed strategy capital table if empty
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        for strat in STRATEGIES:
            existing = db.query(StrategyCapital).filter_by(strategy=strat).first()
            if not existing:
                db.add(StrategyCapital(
                    strategy=strat,
                    starting_capital=STARTING_CAPITAL,
                    current_capital=STARTING_CAPITAL,
                ))
        db.commit()
    finally:
        db.close()

    return engine


def get_session():
    engine = get_engine()
    Session = sessionmaker(bind=engine)
    return Session()


def get_strategy_capital(strategy: str) -> float:
    """Get current virtual capital for a strategy."""
    db = get_session()
    try:
        row = db.query(StrategyCapital).filter_by(strategy=strategy).first()
        return row.current_capital if row else STARTING_CAPITAL
    finally:
        db.close()


def get_strategy_position_count(strategy: str) -> int:
    """Count open positions for a strategy."""
    db = get_session()
    try:
        return db.query(Trade).filter_by(strategy=strategy, status="open").count()
    finally:
        db.close()


def get_strategy_deployed_capital(strategy: str) -> float:
    """Capital tied up in a strategy's open positions (qty × entry price)."""
    db = get_session()
    try:
        rows = db.query(Trade.qty, Trade.entry_price).filter_by(strategy=strategy, status="open").all()
        return sum((qty or 0) * (price or 0) for qty, price in rows)
    finally:
        db.close()


def update_strategy_capital(strategy: str, pnl: float):
    """Update strategy capital and stats after a trade closes."""
    db = get_session()
    try:
        row = db.query(StrategyCapital).filter_by(strategy=strategy).first()
        if row:
            row.current_capital += pnl
            row.total_pnl       += pnl
            row.daily_pnl        = (row.daily_pnl or 0.0) + pnl
            row.total_trades    += 1
            if pnl >= 0:
                row.winning_trades += 1
            else:
                row.losing_trades += 1
            row.updated_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()


def apply_exit_fill(trade_id: int, fill_price: float, filled_qty: float) -> float:
    """
    Correct a closed trade's booked exit to its actual fill and carry the
    difference into the strategy's capital and P&L (and its win/loss count
    if the trade's sign flips). Returns the dollar adjustment. Capital is
    adjusted with in-database increments so it can't race another update.
    """
    db = get_session()
    try:
        t = db.query(Trade).filter_by(id=trade_id).first()
        if not t or t.fill_reconciled == 1 or t.exit_price is None:
            return 0.0
        old_pnl = t.pnl or 0.0
        delta   = (fill_price - t.exit_price) * filled_qty
        new_pnl = old_pnl + delta

        t.exit_price      = fill_price
        t.pnl             = new_pnl
        if t.entry_price:
            t.pnl_pct     = round((fill_price - t.entry_price) / t.entry_price * 100, 2)
        t.fill_reconciled = 1

        changes = {
            StrategyCapital.current_capital: StrategyCapital.current_capital + delta,
            StrategyCapital.total_pnl:       StrategyCapital.total_pnl + delta,
            StrategyCapital.daily_pnl:       func.coalesce(StrategyCapital.daily_pnl, 0.0) + delta,
        }
        if old_pnl >= 0 and new_pnl < 0:
            changes[StrategyCapital.winning_trades] = StrategyCapital.winning_trades - 1
            changes[StrategyCapital.losing_trades]  = StrategyCapital.losing_trades + 1
        elif old_pnl < 0 and new_pnl >= 0:
            changes[StrategyCapital.winning_trades] = StrategyCapital.winning_trades + 1
            changes[StrategyCapital.losing_trades]  = StrategyCapital.losing_trades - 1
        db.query(StrategyCapital).filter_by(strategy=t.strategy).update(changes, synchronize_session=False)
        db.commit()
        return delta
    finally:
        db.close()


def reset_daily_pnl():
    """Reset every strategy's daily_pnl to 0 — called at market open each day."""
    db = get_session()
    try:
        db.query(StrategyCapital).update({StrategyCapital.daily_pnl: 0.0})
        db.commit()
    finally:
        db.close()


def get_performance_report() -> list:
    """
    Returns performance data for all strategies.
    Used for daily Telegram report.
    """
    db = get_session()
    try:
        rows = db.query(StrategyCapital).order_by(
            StrategyCapital.total_pnl.desc()
        ).all()
        result = []
        for r in rows:
            win_rate = (
                round(r.winning_trades / r.total_trades * 100, 1)
                if r.total_trades > 0 else 0
            )
            result.append({
                "strategy":        r.strategy,
                "current_capital": round(r.current_capital, 2),
                "total_pnl":       round(r.total_pnl, 2),
                "daily_pnl":       round(r.daily_pnl or 0.0, 2),
                "total_trades":    r.total_trades,
                "winning_trades":  r.winning_trades,
                "losing_trades":   r.losing_trades,
                "win_rate":        win_rate,
            })
        return result
    finally:
        db.close()


def get_weekly_performance_report(start_utc: datetime, end_utc: datetime) -> list:
    """
    Per-strategy performance for trades closed within [start_utc, end_utc).
    Used for the Friday weekly Telegram recap — includes every strategy,
    even ones with zero trades in the window, so idle strategies still show.
    """
    db = get_session()
    try:
        trades = db.query(Trade).filter(
            Trade.status == "closed",
            Trade.exit_at >= start_utc,
            Trade.exit_at < end_utc
        ).all()

        stats = {}
        for t in trades:
            s = stats.setdefault(t.strategy or "unknown",
                                  {"trades": 0, "wins": 0, "losses": 0, "pnl": 0.0})
            pnl = t.pnl or 0.0
            s["trades"] += 1
            s["pnl"]    += pnl
            if pnl >= 0:
                s["wins"] += 1
            else:
                s["losses"] += 1

        capital_by_strategy = {r.strategy: r.current_capital for r in db.query(StrategyCapital).all()}

        result = []
        for strategy in STRATEGIES:
            s = stats.get(strategy, {"trades": 0, "wins": 0, "losses": 0, "pnl": 0.0})
            win_rate = round(s["wins"] / s["trades"] * 100, 1) if s["trades"] else 0
            result.append({
                "strategy":        strategy,
                "current_capital": round(capital_by_strategy.get(strategy, STARTING_CAPITAL), 2),
                "trades":          s["trades"],
                "wins":            s["wins"],
                "losses":          s["losses"],
                "win_rate":        win_rate,
                "week_pnl":        round(s["pnl"], 2),
            })

        result.sort(key=lambda r: -r["week_pnl"])
        return result
    finally:
        db.close()


RESTART_LABEL = "restart"


def record_baseline(label: str = RESTART_LABEL) -> datetime:
    """
    Snapshot every strategy's capital and stats under `label`. Refuses if
    that label already exists, so the reference point can't silently move.
    """
    engine = get_engine()
    Base.metadata.create_all(engine, tables=[StrategyBaseline.__table__])
    db = sessionmaker(bind=engine)()
    try:
        if db.query(StrategyBaseline).filter_by(label=label).first():
            raise ValueError(f"Baseline '{label}' already exists")
        now = datetime.utcnow()
        for r in db.query(StrategyCapital).all():
            db.add(StrategyBaseline(
                label=label, strategy=r.strategy, taken_at=now,
                capital=r.current_capital, total_pnl=r.total_pnl,
                total_trades=r.total_trades, winning_trades=r.winning_trades,
                losing_trades=r.losing_trades,
            ))
        db.commit()
        return now
    finally:
        db.close()


def get_baseline_report(label: str = RESTART_LABEL) -> dict:
    """
    Per-strategy performance since baseline `label`, or None if it doesn't
    exist. P&L is the balance change since the snapshot, so it includes
    positions that were already open then and closed afterwards.
    """
    db = get_session()
    try:
        if "strategy_baselines" not in inspect(db.get_bind()).get_table_names():
            return None
        base = {b.strategy: b for b in db.query(StrategyBaseline).filter_by(label=label).all()}
        if not base:
            return None
        rows = []
        for r in db.query(StrategyCapital).all():
            b = base.get(r.strategy)
            if not b:
                continue
            trades = r.total_trades - b.total_trades
            wins   = r.winning_trades - b.winning_trades
            rows.append({
                "strategy":     r.strategy,
                "base_capital": round(b.capital, 2),
                "capital":      round(r.current_capital, 2),
                "pnl":          round(r.current_capital - b.capital, 2),
                "return_pct":   round((r.current_capital - b.capital) / b.capital * 100, 2) if b.capital else 0.0,
                "trades":       trades,
                "wins":         wins,
                "losses":       r.losing_trades - b.losing_trades,
                "win_rate":     round(wins / trades * 100, 1) if trades else 0,
            })
        rows.sort(key=lambda x: -x["pnl"])
        return {"label": label, "taken_at": next(iter(base.values())).taken_at, "rows": rows}
    finally:
        db.close()
