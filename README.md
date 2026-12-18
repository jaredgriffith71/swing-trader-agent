# Swing Trading Agent

An automated **paper-trading** system and strategy research framework, built as a personal project. It trades an Alpaca paper account only. No real money is involved.

## What it does

- **Live bot** (`agent.py`, `main.py`): a LangGraph agent with Claude that scans stock universes on a schedule, ranks candidates, places paper orders on Alpaca, manages stops and targets, and sends Telegram alerts and daily/weekly reports.
- **Multiple strategies, tracked separately:** each strategy has its own virtual capital and position limits, stored in Postgres, so results can be compared fairly.
- **Research framework** (`backtest/`): a backtester with next-open fills, slippage measured from live fills, a train/validation/holdout split, a trial budget, and random-entry controls to guard against overfitting.

## Stack

Python, LangGraph, Anthropic Claude, Alpaca API (`alpaca-py`), APScheduler, SQLAlchemy, Postgres, python-telegram-bot, pandas. Deployed as a worker on Railway.

## Research result

Across 21 strategies and 219 trials, none beat holding the index after costs and an adjustment for the number of ideas tried. The holdout set was never touched. Details are in `backtest/DISCOVERY_SUMMARY.md`.

## Setup

1. Copy `.env.example` to `.env` and fill in each `*INSERT VALUE HERE*` value (Alpaca paper keys, Anthropic key, Telegram bot token and chat ID, `DATABASE_URL`).
2. `pip install -r requirements.txt`
3. `python main.py`

To deploy, create a Railway project with a Postgres database and set the same variables there. The `Procfile` runs the worker.

## Disclaimer

For education and research only. Not financial advice.
