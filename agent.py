"""
agent.py — Multi-strategy swing trading agent v10

6 strategies. SMA200-baseline swing: A1 (sector), C1 (screener),
D1 (nasdaq100), Rocket (momentum breakout). Convergence swing: Mark.
Intraday: Earnings (volume-spike-on-gap proxy). Each strategy has its own
$2,000 virtual capital (tracked in the strategy_capital table). There is
no fixed position count, but a strategy can't open a position that would
push its deployed capital (open qty × entry price) past its current balance.

Daily 4:15 PM ET performance report + Friday 4:42 PM ET weekly recap sent
to Telegram.

BUY signal (all must be true, A1/C1/D1):
  1. Daily SMA 13 & 34 both ABOVE daily SMA 200
  2. 15-min RSI 14 above 50 AND rising
  3. 15-min volume 1.1x above rolling 20-bar 15-min average
  4. Sector ETF above its SMA 200
  5. Strategy has undeployed capital for one more position (deployed + size <= balance)
  6. Time: 10:00 AM - 3:45 PM ET

Rocket BUY: same as above but RSI >60, volume >=1.3x, plus price up 1.5%+
today vs previous close (see get_rocket_signal).

Mark BUY (all must be true, see get_mark_signal):
  1. SMA 13/34/200 within 2% of each other for 3 consecutive days ending
     today (sustained compression, not a one-day fluke)
  2. Today's daily close above all 3 SMAs (breakout confirmation)
  3. SMA13 > SMA34 > SMA200 (trending the right direction, not just
     converged with no order)
  4. Today's volume 1.5x+ the 20-day average daily volume

Earnings BUY (see run_earnings_scan, once at 9:46 AM ET only): opened 3%+
above previous close AND the 9:30-9:45 bar's volume is 5x+ the average
9:30-9:45 volume of the prior 20 sessions — a proxy for
"today is an earnings day" since Alpaca's corporate actions API has no
earnings-announcement type (see get_earnings_signal for details).

Exit logic (stop-loss/take-profit checked every minute by check_stops;
the rest each cycle by check_exits):
  Swing (A1/C1/D1/Mark/Rocket):
    - 1.8% stop loss (1.5% for Rocket, 2% for Mark)
    - 4% take profit (3% for Rocket, 6% for Mark)
    - SMA sell signal: daily SMA 13 & 34 both below SMA 200 for 2 days
      (Mark uses its own SMA 13/34/200 convergence check instead;
      Rocket and the SMA200 strategies share the same check)
    - No time-based exit

  Intraday (Earnings):
    - 3% stop loss, no take profit (see EARNINGS_STOP_LOSS_PCT)
    - Forced close at 3:55 PM ET — no signal-based exit
    - Also force-closed by main.py's dedicated 3:50 PM job as a backstop
"""

import os
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor
import pytz
from typing import TypedDict
from datetime import datetime, timedelta

import pandas as pd
from langgraph.graph import StateGraph, END
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockSnapshotRequest
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

import alpaca_client as alpaca
import notifier
from database import (
    get_session, Trade, AgentLog,
    get_strategy_capital, get_strategy_deployed_capital,
    update_strategy_capital, apply_exit_fill, get_performance_report, get_baseline_report,
    get_weekly_performance_report, STRATEGIES, STARTING_CAPITAL
)


# ── Constants ────────────────────────────────────────────────────────

STOP_LOSS_PCT      = 0.018  # 1.8% — tightened from 2% so 15-min cycle slippage still exits near -2%
TAKE_PROFIT_PCT    = 0.04   # 4%
POSITION_SIZE_PCT  = 0.15   # 15% of strategy's virtual capital per buy
SMA_CONFIRM_BARS   = 2
RSI_PERIOD         = 14
VOLUME_RATIO_MIN   = 1.1
VOL_ROLLING_BARS   = 20
MAX_CANDIDATES     = 60   # safety ceiling on candidates sent to Claude per cycle
ET                 = pytz.timezone("America/New_York")

MARKET_OPEN_HOUR   = 10
MARKET_OPEN_MIN    = 0
MARKET_CLOSE_HOUR  = 15
MARKET_CLOSE_MIN   = 45
REPORT_HOUR        = 16     # 4 PM ET daily report
REPORT_MIN         = 15

# Earnings scanner — volume-spike-on-gap proxy (see get_earnings_signal
# for why: Alpaca's corporate actions API has no earnings-announcement type)
EARNINGS_MIN_GAP_PCT      = 0.03   # 3% gap up: today's open vs prev close
EARNINGS_VOLUME_RATIO_MIN = 5.0    # opening 15-min bar volume vs its 20-day average
EARNINGS_VOL_LOOKBACK     = 20     # prior sessions' opening bars to average
# Exits from a backtest of 87 past signals (9:46 entry, checked each minute):
# a 1.5% stop was hit by normal earnings-day noise on 58% of trades, and a
# 5% take-profit capped the few big winners — so 3% stop, no take-profit,
# and the 3:50/3:55 end-of-day close is the exit.
EARNINGS_STOP_LOSS_PCT    = 0.03   # 3%
EARNINGS_TAKE_PROFIT_PCT  = None   # none — held to the end-of-day close
EARNINGS_SCAN_HOUR        = 9
EARNINGS_SCAN_MIN         = 46     # just after the 9:30-9:45 opening bar completes

# C1 screener universe — liquidity filter on the PREVIOUS full session.
# The volume is IEX-only (feed="iex"), which is a small slice of
# consolidated volume, so 100k IEX shares is roughly a few million
# consolidated shares a day.
C1_MIN_PRICE          = 10.0
C1_MIN_PREV_IEX_VOLUME = 100_000

# Rocket — momentum breakout: stricter RSI/volume than A1/C1/D1, plus a
# same-day price-change gate get_signal() doesn't check on its own
ROCKET_RSI_MIN              = 60
ROCKET_VOL_RATIO_MIN        = 1.3
ROCKET_PRICE_CHANGE_MIN_PCT = 1.5   # % vs previous close
ROCKET_STOP_LOSS_PCT        = 0.015 # 1.5%
ROCKET_TAKE_PROFIT_PCT      = 0.03  # 3%

# Mark — SMA 13/34/200 compression + breakout
MARK_CONVERGENCE_TOLERANCE = 0.02   # 2% (was 1%)
MARK_COMPRESSION_DAYS      = 3      # consecutive days, including today
MARK_VOLUME_RATIO_MIN      = 1.5    # vs 20-day average daily volume
MARK_STOP_LOSS_PCT         = 0.02   # 2%
MARK_TAKE_PROFIT_PCT       = 0.06   # 6% (was 4%)

# Exit style buckets — intraday strategies get an end-of-day forced close
# and no signal-based exit; everything else is a swing hold with no
# time-based exit but does get the SMA/convergence sell-signal check.
INTRADAY_STRATEGIES = {"Earnings"}

# Per-strategy stop-loss/take-profit overrides. Anything not listed here
# (A1/C1/D1) uses the global STOP_LOSS_PCT/TAKE_PROFIT_PCT below. A take-
# profit of None means no take-profit exit.
STRATEGY_STOP_LOSS_PCT = {
    "Earnings": EARNINGS_STOP_LOSS_PCT,
    "Rocket":   ROCKET_STOP_LOSS_PCT,
    "Mark":     MARK_STOP_LOSS_PCT,
}
STRATEGY_TAKE_PROFIT_PCT = {
    "Earnings": EARNINGS_TAKE_PROFIT_PCT,
    "Rocket":   ROCKET_TAKE_PROFIT_PCT,
    "Mark":     MARK_TAKE_PROFIT_PCT,
}


# ── Sector ETF holdings (Universe A) ────────────────────────────────

SECTOR_ETFS = {
    "XLK": ["AAPL","MSFT","NVDA","AVGO","AMD","QCOM","TXN","AMAT","LRCX","KLAC",
             "SNPS","CDNS","MCHP","NXPI","ON","ADI","MPWR","FTNT","PANW","CRWD"],
    "XLE": ["XOM","CVX","COP","EOG","SLB","MPC","PSX","VLO","PXD","OXY",
             "HAL","DVN","FANG","HES","BKR","APA","MRO","CTRA","EQT","RPM"],
    "XLF": ["JPM","BAC","WFC","GS","MS","BLK","SCHW","AXP","CB","MMC",
             "PGR","MET","PRU","TRV","USB","PNC","COF","AFL","ALL","MTB"],
    "XLV": ["UNH","LLY","JNJ","ABBV","MRK","TMO","ABT","DHR","BMY","AMGN",
             "ISRG","MDT","GILD","CVS","CI","ELV","HUM","VRTX","REGN","BIIB"],
    "XLI": ["GE","RTX","CAT","HON","UPS","BA","LMT","DE","EMR","ETN",
             "FDX","NSC","UNP","WM","GD","ITW","PH","ROK","CMI","CARR"],
}

SECTOR_STOCKS      = list(set(s for stocks in SECTOR_ETFS.values() for s in stocks))
SECTOR_ETF_TICKERS = list(SECTOR_ETFS.keys())

STOCK_TO_ETF = {}
for etf, stocks in SECTOR_ETFS.items():
    for s in stocks:
        STOCK_TO_ETF[s] = etf


# ── Nasdaq 100 (Universe D) ──────────────────────────────────────────

NASDAQ_100 = [
    "AAPL","MSFT","NVDA","AMZN","META","GOOGL","GOOG","TSLA","AVGO","COST",
    "NFLX","AMD","PEP","ADBE","CSCO","TMUS","QCOM","INTC","INTU","CMCSA",
    "TXN","AMGN","HON","AMAT","BKNG","SBUX","ISRG","VRTX","GILD","MU",
    "LRCX","ADP","MDLZ","REGN","PANW","KLAC","SNPS","MELI","CDNS","ASML",
    "ABNB","ORLY","MNST","CTAS","PYPL","FTNT","CPRT","NXPI","MCHP","KDP",
    "PAYX","ODFL","ROST","AEP","IDXX","PCAR","DXCM","BIIB","FANG","CTSH",
    "VRSK","FAST","DLTR","GEHC","ON","XEL","EXC","EA","ILMN","ALGN",
    "ANSS","ZS","CRWD","DDOG","TEAM","OKTA","DOCU","ZM","UBER","DASH",
    "RBLX","COIN","PLTR","SNOW","NET","MDB","TTD","BILL","AFRM","RIVN",
]

# ── S&P 500 Mid-caps (Universe E) ───────────────────────────────────

SP500_MIDCAP = [
    "DECK","PODD","TRMB","POOL","TECH","FDS","NDSN","RMD","STE","TDY",
    "WST","MKTX","BIO","IDXX","EPAM","CBOE","ICE","MPWR","ENPH","GNRC",
    "TER","AKAM","SWKS","QRVO","KEYS","ZBRA","TTWO","EA","MTCH","ETSY",
    "PENN","CZR","MGM","LVS","WYNN","RCL","CCL","DAL","UAL","AAL",
    "EXPD","JBHT","XPO","SAIA","LSTR","GXO","RXO","CHRW","MATX","HII",
    "LHX","TDG","HEI","AXON","LDOS","SAIC","BAH","CACI","MANT","FLR",
    "PWR","MTZ","PRIM","KBR","ACM","EME","MYR","AWK","SWX","NI",
    "OGE","EVRG","PNW","EHC","AMED","ENSG","ACAD","NTRA","CRSP","MRNA",
]

# ── S&P 500 Full (Mark strategy universe) ───────────────────────────

SP500_FULL = [
    "MMM","AOS","ABT","ABBV","ACN","ADBE","AMD","AES","AFL","A",
    "APD","ABNB","AKAM","ALB","ARE","ALGN","ALLE","LNT","ALL","GOOGL",
    "GOOG","MO","AMZN","AMCR","AEE","AEP","AXP","AIG","AMT","AWK",
    "AMP","AME","AMGN","APH","ADI","AON","APA","APO","AAPL","AMAT",
    "APP","APTV","ACGL","ADM","ARES","ANET","AJG","AIZ","T","ATO",
    "ADSK","ADP","AZO","AVB","AVY","AXON","BKR","BALL","BAC","BAX",
    "BDX","BRK.B","BBY","TECH","BIIB","BLK","BX","XYZ","BNY","BA",
    "BKNG","BSX","BMY","AVGO","BR","BRO","BF.B","BLDR","BG","BXP",
    "CHRW","CDNS","CPT","COF","CAH","CCL","CARR","CVNA","CASY","CAT",
    "CBOE","CBRE","CDW","COR","CNC","CNP","CF","CRL","SCHW","CHTR",
    "CVX","CMG","CB","CHD","CIEN","CI","CINF","CTAS","CSCO","C",
    "CFG","CLX","CME","CMS","KO","CTSH","COHR","COIN","CL","CMCSA",
    "FIX","COP","ED","STZ","CEG","COO","CPRT","GLW","CPAY","CTVA",
    "CSGP","COST","CRH","CRWD","CCI","CSX","CMI","CVS","DHR","DRI",
    "DDOG","DVA","DECK","DE","DELL","DAL","DVN","DXCM","FANG","DLR",
    "DG","DLTR","D","DPZ","DASH","DOV","DOW","DHI","DTE","DUK",
    "DD","ETN","EBAY","ECL","EIX","EW","EA","ELV","EME","EMR",
    "ETR","EOG","EQT","EFX","EQIX","EQR","ERIE","ESS","EL","EG",
    "EVRG","ES","EXC","EXE","EXPE","EXPD","EXR","XOM","FFIV","FDS",
    "FICO","FAST","FRT","FDX","FIS","FITB","FSLR","FE","FISV","FLEX",
    "F","FTNT","FTV","FOXA","FOX","BEN","FCX","GRMN","IT","GE",
    "GEHC","GEV","GEN","GNRC","GD","GIS","GM","GPC","GILD","GPN",
    "GL","GDDY","GS","HAL","HIG","HAS","HCA","DOC","HSIC","HSY",
    "HPE","HLT","HD","HON","HRL","HST","HWM","HPQ","HUBB","HUM",
    "HBAN","HII","IBM","IEX","IDXX","ITW","INCY","IR","PODD","INTC",
    "IBKR","ICE","IFF","IP","INTU","ISRG","IVZ","INVH","IQV","IRM",
    "JBHT","JBL","JKHY","J","JNJ","JCI","JPM","KVUE","KDP","KEY",
    "KEYS","KMB","KIM","KMI","KKR","KLAC","KHC","KR","LHX","LH",
    "LRCX","LVS","LDOS","LEN","LII","LLY","LIN","LYV","LMT","L",
    "LOW","LULU","LITE","LYB","MTB","MPC","MAR","MMC","MLM","MRVL",
    "MAS","MA","MKC","MCD","MCK","MDT","MRK","META","MET","MTD",
    "MGM","MCHP","MU","MSFT","MAA","MRNA","TAP","MDLZ","MPWR","MNST",
    "MCO","MS","MOS","MSI","MSCI","NDAQ","NTAP","NFLX","NEM","NWSA",
    "NWS","NEE","NKE","NI","NDSN","NSC","NTRS","NOC","NCLH","NRG",
    "NUE","NVDA","NVR","NXPI","ORLY","OXY","ODFL","OMC","ON","OKE",
    "ORCL","OTIS","PCAR","PKG","PLTR","PANW","PSKY","PH","PAYX","PYPL",
    "PNR","PEP","PFE","PCG","PM","PSX","PNW","PNC","PPG","PPL",
    "PFG","PG","PGR","PLD","PRU","PEG","PTC","PSA","PHM","PWR",
    "QCOM","DGX","RL","RJF","RTX","O","REG","REGN","RF","RSG",
    "RMD","RVTY","HOOD","ROK","ROL","ROP","ROST","RCL","SPGI","CRM",
    "SNDK","SBAC","SLB","STX","SRE","NOW","SHW","SPG","SWKS","SJM",
    "SW","SNA","SOLV","SO","LUV","SWK","SBUX","STT","STLD","STE",
    "SYK","SMCI","SYF","SNPS","SYY","TMUS","TROW","TTWO","TPR","TRGP",
    "TGT","TEL","TDY","TER","TSLA","TXN","TPL","TXT","TMO","TJX",
    "TKO","TTD","TSCO","TT","TDG","TRV","TRMB","TFC","TYL","TSN",
    "USB","UBER","UDR","ULTA","UNP","UAL","UPS","URI","UNH","UHS",
    "VLO","VEEV","VTR","VLTO","VRSN","VRSK","VZ","VRTX","VRT","VTRS",
    "VICI","V","VST","VMC","WRB","GWW","WAB","WMT","DIS","WBD",
    "WM","WAT","WEC","WFC","WELL","WST","WDC","WY","WSM","WMB",
    "WTW","WDAY","WYNN","XEL","XYL","YUM","ZBRA","ZBH","ZTS",
]


# ── LLM ─────────────────────────────────────────────────────────────

llm = ChatAnthropic(
    model="claude-sonnet-4-6",
    anthropic_api_key=os.environ["ANTHROPIC_API_KEY"],
    max_tokens=8000   # room for many picks per cycle
)


# ── Helpers ──────────────────────────────────────────────────────────

def get_data_client():
    return StockHistoricalDataClient(
        api_key=os.environ["ALPACA_API_KEY"],
        secret_key=os.environ["ALPACA_SECRET_KEY"]
    )


def is_valid_trading_time() -> bool:
    now   = datetime.now(ET)
    start = now.replace(hour=MARKET_OPEN_HOUR,  minute=MARKET_OPEN_MIN,  second=0)
    end   = now.replace(hour=MARKET_CLOSE_HOUR, minute=MARKET_CLOSE_MIN, second=0)
    return start <= now <= end


def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain  = delta.clip(lower=0).rolling(period).mean()
    loss  = (-delta.clip(upper=0)).rolling(period).mean()
    rs    = gain / loss.replace(0, float("inf"))
    return 100 - (100 / (1 + rs))


def fetch_daily_bars(symbols: list, days: int = 400) -> pd.DataFrame:
    if not symbols:
        return pd.DataFrame()
    try:
        client = get_data_client()
        end    = datetime.utcnow()
        start  = end - timedelta(days=days)
        req    = StockBarsRequest(
            symbol_or_symbols=symbols,
            timeframe=TimeFrame.Day,
            start=start,
            end=end,
            feed="iex"
        )
        return client.get_stock_bars(req).df
    except Exception as e:
        print(f"[agent] fetch_daily_bars error: {e}")
        return pd.DataFrame()


def fetch_15min_bars(symbols: list) -> pd.DataFrame:
    if not symbols:
        return pd.DataFrame()
    try:
        client = get_data_client()
        end    = datetime.utcnow()
        start  = end - timedelta(days=3)
        req    = StockBarsRequest(
            symbol_or_symbols=symbols,
            timeframe=TimeFrame.Minute,
            start=start,
            end=end,
            feed="iex"
        )
        bars = client.get_stock_bars(req).df
        if bars.empty:
            return pd.DataFrame()
        if isinstance(bars.index, pd.MultiIndex):
            resampled = (
                bars.groupby(level=0)
                .resample("15min", level=1)
                .agg({"open": "first", "high": "max", "low": "min",
                      "close": "last", "volume": "sum"})
            )
        else:
            resampled = bars.resample("15min").agg(
                {"open": "first", "high": "max", "low": "min",
                 "close": "last", "volume": "sum"}
            )
        return resampled.dropna(subset=["close"])
    except Exception as e:
        print(f"[agent] fetch_15min_bars error: {e}")
        return pd.DataFrame()


def get_daily_bars_for_symbol(symbol: str, daily_bars: pd.DataFrame) -> pd.DataFrame:
    try:
        if isinstance(daily_bars.index, pd.MultiIndex):
            if symbol not in daily_bars.index.get_level_values(0):
                return pd.DataFrame()
            return daily_bars.loc[symbol].sort_index()
        return daily_bars.sort_index()
    except:
        return pd.DataFrame()


def get_15min_bars_for_symbol(symbol: str, bars_15min: pd.DataFrame) -> pd.DataFrame:
    try:
        if isinstance(bars_15min.index, pd.MultiIndex):
            if symbol not in bars_15min.index.get_level_values(0):
                return pd.DataFrame()
            return bars_15min.loc[symbol].sort_index()
        return bars_15min.sort_index()
    except:
        return pd.DataFrame()


def fetch_sector_sma(etf_symbols: list, daily_bars: pd.DataFrame, baseline: int) -> dict:
    result = {e: True for e in etf_symbols}
    for etf in etf_symbols:
        try:
            b = get_daily_bars_for_symbol(etf, daily_bars)
            if b.empty or len(b) < baseline:
                continue
            close = b["close"]
            sma   = close.rolling(baseline).mean()
            result[etf] = float(close.iloc[-1]) > float(sma.iloc[-1])
        except:
            continue
    return result


def get_signal(symbol: str, daily_bars: pd.DataFrame, bars_15min: pd.DataFrame,
               sector_above: dict, sma_baseline: int, strategy_tag: str,
               rsi_min: float = 50, vol_ratio_min: float = VOLUME_RATIO_MIN) -> dict:
    try:
        daily = get_daily_bars_for_symbol(symbol, daily_bars)
        if daily.empty or len(daily) < sma_baseline:
            return {"symbol": symbol, "signal": "none",
                    "error": f"only {len(daily)} daily bars (need {sma_baseline})"}

        d_close   = daily["close"]
        d_sma13   = d_close.rolling(13).mean()
        d_sma34   = d_close.rolling(34).mean()
        d_smaBase = d_close.rolling(sma_baseline).mean()

        ds13   = float(d_sma13.iloc[-1])
        ds34   = float(d_sma34.iloc[-1])
        dsBase = float(d_smaBase.iloc[-1])
        price  = float(d_close.iloc[-1])

        sma_above   = ds13 > dsBase and ds34 > dsBase
        sell_signal = (
            all(d_sma13.iloc[-SMA_CONFIRM_BARS:] < d_smaBase.iloc[-SMA_CONFIRM_BARS:]) and
            all(d_sma34.iloc[-SMA_CONFIRM_BARS:] < d_smaBase.iloc[-SMA_CONFIRM_BARS:])
        )

        intraday  = get_15min_bars_for_symbol(symbol, bars_15min)
        rsi_ok    = False
        vol_ok    = False
        rsi_curr  = 0.0
        vol_ratio = 0.0

        if not intraday.empty and len(intraday) >= RSI_PERIOD + 2:
            i_close  = intraday["close"]
            i_volume = intraday["volume"]
            rsi_series = compute_rsi(i_close, RSI_PERIOD)
            rsi_curr   = float(rsi_series.iloc[-1])
            rsi_prev   = float(rsi_series.iloc[-2])
            rsi_ok     = rsi_curr > rsi_min and rsi_curr > rsi_prev
            vol_avg    = i_volume.rolling(VOL_ROLLING_BARS).mean().iloc[-1]
            curr_vol   = float(i_volume.iloc[-1])
            vol_ratio  = (curr_vol / vol_avg) if vol_avg > 0 else 0
            vol_ok     = vol_ratio >= vol_ratio_min

        etf       = STOCK_TO_ETF.get(symbol)
        sector_ok = sector_above.get(etf, True) if etf else True
        buy_signal = sma_above and rsi_ok and vol_ok and sector_ok

        return {
            "symbol":      symbol,
            "strategy":    strategy_tag,
            "price":       round(price, 2),
            "d_sma13":     round(ds13, 2),
            "d_sma34":     round(ds34, 2),
            "d_sma_base":  round(dsBase, 2),
            "sma_period":  sma_baseline,
            "rsi":         round(rsi_curr, 1),
            "vol_ratio":   round(vol_ratio, 2),
            "sector_etf":  etf or "none",
            "sector_ok":   str(sector_ok),
            "sma_above":   str(sma_above),
            "rsi_ok":      str(rsi_ok),
            "vol_ok":      str(vol_ok),
            "buy_signal":  str(buy_signal),
            "sell_signal": str(sell_signal),
            "signal":      "buy" if buy_signal else ("sell" if sell_signal else "hold"),
        }
    except Exception as e:
        return {"symbol": symbol, "signal": "none", "error": str(e)}


def get_rocket_signal(symbol: str, daily_bars: pd.DataFrame, bars_15min: pd.DataFrame,
                       sector_above: dict) -> dict:
    """
    Rocket: momentum breakout. Reuses get_signal()'s SMA200/RSI/volume/sector
    check via its rsi_min/vol_ratio_min parameters (RSI >60, volume >=1.3x
    instead of A1/C1/D1's >50/>=1.1x), then layers on an additional same-day
    price-change gate (+1.5%+ vs previous close) that get_signal() has no
    concept of on its own.
    """
    sig = get_signal(symbol, daily_bars, bars_15min, sector_above, 200, "Rocket",
                      rsi_min=ROCKET_RSI_MIN, vol_ratio_min=ROCKET_VOL_RATIO_MIN)
    if "error" in sig:
        return sig

    daily = get_daily_bars_for_symbol(symbol, daily_bars)
    price_change_pct = 0.0
    price_change_ok  = False
    if len(daily) >= 2:
        d_close     = daily["close"]
        today_close = float(d_close.iloc[-1])
        prev_close  = float(d_close.iloc[-2])
        if prev_close > 0:
            price_change_pct = (today_close - prev_close) / prev_close * 100
            price_change_ok  = price_change_pct >= ROCKET_PRICE_CHANGE_MIN_PCT

    sig["price_change_pct"] = round(price_change_pct, 2)
    sig["price_change_ok"]  = str(price_change_ok)

    buy_signal = sig.get("buy_signal") == "True" and price_change_ok
    sig["buy_signal"] = str(buy_signal)
    sig["signal"]     = "buy" if buy_signal else sig.get("signal", "hold")
    return sig


def get_mark_signal(symbol: str, daily_bars: pd.DataFrame) -> dict:
    """
    Mark strategy: daily SMA 13/34/200 compression + breakout.
    Daily bars only — no RSI or sector filter, no time-of-day check beyond
    the shared market-hours window in scan_market().

    BUY (all must be true):
      1. All 3 SMAs within MARK_CONVERGENCE_TOLERANCE (2%) of each other
         for MARK_COMPRESSION_DAYS (3) consecutive days ending today — a
         sustained squeeze, not a one-day fluke.
      2. Today's daily close is above all 3 SMAs (breakout confirmation —
         the closing price, not an intraday touch).
      3. SMA13 > SMA34 > SMA200 (trending in the right direction, not just
         converged with no clear order).
      4. Today's volume is MARK_VOLUME_RATIO_MIN (1.5x)+ the 20-day
         average daily volume.
    SELL: price closes below all 3 SMAs.
    """
    try:
        daily = get_daily_bars_for_symbol(symbol, daily_bars)
        # SMA200 needs 200 bars; the 3-day compression check needs 2 more
        # days of history before that so all 3 lookback days have a valid
        # (non-NaN) SMA200 value.
        if daily.empty or len(daily) < 200 + MARK_COMPRESSION_DAYS - 1:
            return {"symbol": symbol, "signal": "none",
                    "error": f"only {len(daily)} daily bars (need {200 + MARK_COMPRESSION_DAYS - 1})"}

        d_close  = daily["close"]
        d_volume = daily["volume"]
        sma13    = d_close.rolling(13).mean()
        sma34    = d_close.rolling(34).mean()
        sma200   = d_close.rolling(200).mean()

        price = float(d_close.iloc[-1])
        s13, s34, s200 = float(sma13.iloc[-1]), float(sma34.iloc[-1]), float(sma200.iloc[-1])

        # 1. Compression duration — walk back from today, counting
        # consecutive days where all 3 SMAs are within tolerance.
        compressed_days = 0
        for i in range(1, MARK_COMPRESSION_DAYS + 1):
            smas_i = [float(sma13.iloc[-i]), float(sma34.iloc[-i]), float(sma200.iloc[-i])]
            if min(smas_i) <= 0:
                break
            convergence_i = (max(smas_i) - min(smas_i)) / min(smas_i)
            if convergence_i > MARK_CONVERGENCE_TOLERANCE:
                break
            compressed_days += 1
        compression_ok = compressed_days >= MARK_COMPRESSION_DAYS

        # 2. Breakout confirmation (today's close)
        price_above_all = price > s13 and price > s34 and price > s200
        price_below_all = price < s13 and price < s34 and price < s200

        # 3. SMA order
        sma_order_ok = s13 > s34 > s200

        # 4. Volume vs 20-day average (excluding today)
        avg_volume  = float(d_volume.iloc[-21:-1].mean())
        curr_volume = float(d_volume.iloc[-1])
        vol_ratio   = (curr_volume / avg_volume) if avg_volume > 0 else 0
        volume_ok   = vol_ratio >= MARK_VOLUME_RATIO_MIN

        smas = [s13, s34, s200]
        convergence_pct = (max(smas) - min(smas)) / min(smas) * 100 if min(smas) > 0 else 0.0

        buy_signal  = compression_ok and price_above_all and sma_order_ok and volume_ok
        sell_signal = price_below_all

        return {
            "symbol":           symbol,
            "strategy":         "Mark",
            "price":            round(price, 2),
            "d_sma13":          round(s13, 2),
            "d_sma34":          round(s34, 2),
            "d_sma200":         round(s200, 2),
            "convergence_pct":  round(convergence_pct, 2),
            "compressed_days":  compressed_days,
            "compression_ok":   str(compression_ok),
            "sma_order_ok":     str(sma_order_ok),
            "vol_ratio":        round(vol_ratio, 2),
            "volume_ok":        str(volume_ok),
            "price_above_all":  str(price_above_all),
            "buy_signal":       str(buy_signal),
            "sell_signal":      str(sell_signal),
            "signal":           "buy" if buy_signal else ("sell" if sell_signal else "hold"),
        }
    except Exception as e:
        return {"symbol": symbol, "signal": "none", "error": str(e)}


def fetch_opening_bars(symbols: list, start: datetime, end: datetime) -> pd.DataFrame:
    """
    The 9:30-9:45 ET 15-minute bar for each symbol, for each session between
    `start` and `end`. Indexed by (symbol, ET session date), columns
    open/high/low/close/volume.

    Alpaca can't filter bars by time of day, so this pulls every 15-min bar
    (extended hours included) and keeps the opening one — fetched in
    parallel chunks, since a month of them for ~500 symbols is a lot of
    pages.
    """
    if not symbols:
        return pd.DataFrame()
    client = get_data_client()

    def fetch_chunk(chunk):
        req = StockBarsRequest(
            symbol_or_symbols=chunk,
            timeframe=TimeFrame(15, TimeFrameUnit.Minute),
            start=start,
            end=end,
            feed="iex"
        )
        for attempt in range(3):
            try:
                return client.get_stock_bars(req).df
            except Exception as e:
                # Alpaca's rate limit is shared with the main cycle; back off and retry
                if "too many requests" in str(e).lower() and attempt < 2:
                    time.sleep(5 * (attempt + 1))
                    continue
                print(f"[agent] fetch_opening_bars chunk error: {e}")
                return pd.DataFrame()

    chunks = [symbols[i:i + 50] for i in range(0, len(symbols), 50)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        frames = [f for f in pool.map(fetch_chunk, chunks) if not f.empty]
    if not frames:
        return pd.DataFrame()

    bars = pd.concat(frames).reset_index()
    ts   = pd.to_datetime(bars["timestamp"], utc=True).dt.tz_convert(ET)
    keep = (ts.dt.hour == 9) & (ts.dt.minute == 30)
    bars = bars[keep].copy()
    bars["date"] = ts[keep].dt.date
    return bars.set_index(["symbol", "date"]).sort_index()


# Prior sessions' opening bars don't change during the day, so they're
# fetched once (pre-market, by main.py's prefetch job) and reused by the
# 9:46 scan, which then only has to fetch today's bar.
_opening_history = {"date": None, "bars": pd.DataFrame()}


def prefetch_earnings_history(days: int = 35) -> pd.DataFrame:
    """Fetch and cache prior sessions' opening bars for the Earnings universe."""
    today = datetime.now(ET).date()
    if _opening_history["date"] == today:
        return _opening_history["bars"]
    end = ET.localize(datetime.combine(today, datetime.min.time()))
    t0  = datetime.utcnow()
    bars = fetch_opening_bars(sorted(set(SP500_FULL + NASDAQ_100)), end - timedelta(days=days), end)
    if not bars.empty:
        _opening_history.update(date=today, bars=bars)
    print(f"[agent] Earnings history prefetch: {len(bars)} opening bars "
          f"in {(datetime.utcnow() - t0).total_seconds():.0f}s")
    return bars


def get_earnings_signal(symbol: str, snap, opening_bars: pd.DataFrame) -> dict:
    """
    Earnings-gap strategy: opening gap + opening-bar volume spike.

    NOTE — proxy, not a real earnings calendar: Alpaca's corporate actions
    API (CorporateActionsType) only covers splits, dividends, mergers,
    spin-offs, redemptions, name changes, and rights distributions — there
    is no earnings-announcement type, so there's no direct way to confirm
    "today is an earnings day" for a symbol via Alpaca. As a stand-in, this
    treats a 3%+ gap up on 5x+ normal opening volume as an earnings
    reaction. It will also catch other high-volume gap events (M&A news,
    guidance changes, analyst actions) that have nothing to do with
    earnings — there's no way to distinguish those from this data alone.

    Volume is compared like-for-like: today's 9:30-9:45 bar against the
    average 9:30-9:45 bar of the prior EARNINGS_VOL_LOOKBACK sessions. (The
    old check compared ~1 minute of today's volume against a full day's
    average, which can essentially never reach 5x.)

    BUY: today's open is 3%+ above previous close AND today's opening-bar
    volume is 5x+ its 20-session average.
    """
    try:
        prev   = getattr(snap, "previous_daily_bar", None) or getattr(snap, "prev_daily_bar", None)
        latest = snap.latest_trade
        if not prev:
            return {"symbol": symbol, "signal": "none", "error": "no previous daily bar"}
        if opening_bars.empty or symbol not in opening_bars.index.get_level_values(0):
            return {"symbol": symbol, "signal": "none", "error": "no opening bars"}

        bars  = opening_bars.loc[symbol].sort_index()
        today = datetime.now(ET).date()
        if today not in bars.index:
            return {"symbol": symbol, "signal": "none", "error": "no opening bar today"}
        today_bar = bars.loc[today]
        history   = bars[bars.index < today]["volume"].iloc[-EARNINGS_VOL_LOOKBACK:]
        if len(history) < EARNINGS_VOL_LOOKBACK:
            return {"symbol": symbol, "signal": "none",
                    "error": f"only {len(history)} prior opening bars (need {EARNINGS_VOL_LOOKBACK})"}

        prev_close = float(prev.close)
        if prev_close <= 0:
            return {"symbol": symbol, "signal": "none", "error": "invalid prev close"}

        open_price = float(today_bar["open"])
        price      = float(latest.price) if latest else float(today_bar["close"])
        gap_pct    = (open_price - prev_close) / prev_close

        avg_volume  = float(history.mean())
        curr_volume = float(today_bar["volume"])
        vol_ratio   = (curr_volume / avg_volume) if avg_volume > 0 else 0

        gapped_up  = gap_pct >= EARNINGS_MIN_GAP_PCT
        volume_ok  = vol_ratio >= EARNINGS_VOLUME_RATIO_MIN
        buy_signal = gapped_up and volume_ok

        return {
            "symbol":     symbol,
            "strategy":   "Earnings",
            "price":      round(price, 2),
            "open":       round(open_price, 2),
            "prev_close": round(prev_close, 2),
            "gap_pct":    round(gap_pct * 100, 2),
            "vol_ratio":  round(vol_ratio, 2),
            "gapped_up":  str(gapped_up),
            "volume_ok":  str(volume_ok),
            "buy_signal": str(buy_signal),
            "signal":     "buy" if buy_signal else "none",
        }
    except Exception as e:
        return {"symbol": symbol, "signal": "none", "error": str(e)}


def is_earnings_scan_time() -> bool:
    now   = datetime.now(ET)
    start = now.replace(hour=EARNINGS_SCAN_HOUR, minute=EARNINGS_SCAN_MIN, second=0, microsecond=0)
    end   = start + timedelta(minutes=1)
    return start <= now < end


# The scan can be triggered by both main.py's cron job and run_cycle() in the
# same minute (on separate scheduler threads), and now takes long enough that
# the two would overlap — so it runs at most once per day.
_earnings_scan_lock = threading.Lock()
_earnings_scan_date = None


def run_earnings_scan():
    """
    Earnings-gap scanner: runs once at 9:46 AM ET, scans S&P 500 + Nasdaq 100,
    and buys directly on a signal — no Claude analysis step. See
    get_earnings_signal for why this is a volume-spike proxy, not a real
    earnings calendar check.
    """
    global _earnings_scan_date
    if not is_earnings_scan_time():
        return
    today = datetime.now(ET).date()
    with _earnings_scan_lock:
        if _earnings_scan_date == today:
            return
        _earnings_scan_date = today

    print("[agent] Running earnings scan...")

    capital       = get_strategy_capital("Earnings")
    position_size = capital * POSITION_SIZE_PCT
    if position_size < 100:
        print(f"[agent] Earnings insufficient capital (${capital:.2f})")
        return

    held    = {p["symbol"] for p in alpaca.get_open_positions()}
    symbols = [s for s in set(SP500_FULL + NASDAQ_100) if s not in held]

    try:
        client = get_data_client()
        req    = StockSnapshotRequest(symbol_or_symbols=symbols, feed="iex")
        snaps  = client.get_stock_snapshot(req)
    except Exception as e:
        print(f"[agent] Earnings scan snapshot error: {e}")
        return

    history = prefetch_earnings_history()   # cached unless the prefetch job didn't run
    now     = datetime.now(ET)
    today   = fetch_opening_bars(symbols, now.replace(hour=9, minute=30, second=0, microsecond=0), now)
    opening_bars = pd.concat([history, today]).sort_index() if not today.empty else history

    candidates = []
    scanned = no_data = gapped = vol_spike = 0
    for sym in symbols:
        snap = snaps.get(sym)
        if not snap:
            no_data += 1
            continue
        sig = get_earnings_signal(sym, snap, opening_bars)
        if "error" in sig:
            no_data += 1
            continue
        scanned += 1
        gapped    += sig["gapped_up"] == "True"
        vol_spike += sig["volume_ok"] == "True"
        if sig.get("buy_signal") == "True":
            candidates.append(sig)
    print(
        f"[scan] Earnings universe={len(symbols)} scanned={scanned} no_data={no_data} | "
        f"passed: gap>={EARNINGS_MIN_GAP_PCT:.0%}={gapped} "
        f"open_vol>={EARNINGS_VOLUME_RATIO_MIN:g}x={vol_spike} | BUY signals={len(candidates)}"
    )

    candidates = sorted(candidates, key=lambda x: -x["gap_pct"])

    deployed = get_strategy_deployed_capital("Earnings")
    bought   = []
    for c in candidates:
        symbol = c["symbol"]
        price  = c["price"]
        reason = f"Gap {c['gap_pct']}%, {c['vol_ratio']}x opening volume (earnings-proxy volume spike)"

        if deployed + position_size > capital:
            print(f"[agent] Earnings skipping {symbol}: capital limit "
                  f"(deployed ${deployed:,.2f} + ${position_size:,.2f} > balance ${capital:,.2f})")
            continue

        result = alpaca.place_buy_order(symbol, notional=position_size)
        if result:
            deployed += position_size
            bought.append(symbol)
            full_reason = f"[Earnings] {reason}"
            notifier.notify_buy(symbol, price, position_size, full_reason)

            db = get_session()
            db.add(Trade(
                order_id=result["order_id"],
                symbol=symbol,
                side="buy",
                qty=round(position_size / price, 4) if price else 0,
                entry_price=price,
                status="open",
                strategy="Earnings",
                reason=full_reason,
                entry_at=datetime.utcnow()
            ))
            db.commit()
            db.close()

    print(f"[agent] Earnings scan signals: {[c['symbol'] for c in candidates]} bought: {bought}")


def reconcile_stale_rows(dry_run: bool = False) -> list:
    """
    Close out "stale" trade rows: rows still marked open in the database whose
    symbol is no longer held in Alpaca (closed outside the bot, or orphaned by
    a merged same-symbol position). Left alone they keep counting as open
    positions and hide the real state.

    Stale rows get status "stale" — not "closed" — so they don't show up as
    trades in the win-rate / trade-count stats, and no P&L is booked to the
    strategy's capital (the real P&L, if any, was already booked on whichever
    row closed the position). Raises if Alpaca can't be reached, so a failed
    API call can never cause live rows to be wrongly closed.
    """
    positions = alpaca.get_open_positions()   # let this raise on failure
    held = {p["symbol"] for p in positions}

    db = get_session()
    try:
        open_rows = db.query(Trade).filter_by(status="open").all()

        by_symbol = {}
        for t in open_rows:
            by_symbol.setdefault(t.symbol, []).append(t)
        for sym, rows in by_symbol.items():
            if sym in held and len(rows) > 1:
                print(f"[reconcile] WARNING: {sym} is held once in Alpaca but has "
                      f"{len(rows)} open rows ({[r.strategy for r in rows]}) — left as-is")

        stale = [t for t in open_rows if t.symbol not in held]
        result = [
            {"id": t.id, "symbol": t.symbol, "strategy": t.strategy,
             "entry_at": t.entry_at, "entry_price": t.entry_price}
            for t in stale
        ]

        if stale and not dry_run:
            now = datetime.utcnow()
            for t in stale:
                t.status  = "stale"
                t.exit_at = now
                t.pnl     = 0.0
                t.pnl_pct = 0.0
                t.reason  = "Stale row closed by reconciliation: position not held in Alpaca"
            db.commit()
    finally:
        db.close()

    print(f"[reconcile] {'Would close' if dry_run else 'Closed'} {len(result)} stale row(s): "
          f"{[(r['strategy'], r['symbol']) for r in result]}")
    return result


def _fmt_money(x: float) -> str:
    return f"+${x:.2f}" if x >= 0 else f"-${abs(x):.2f}"


def _fmt_total_pnl(pnl: float, balance: float, base: float) -> str:
    """'+$119.68 (5.98%)' — return is (balance - base) / base."""
    pct = (balance - base) / base * 100 if base else 0.0
    return f"{_fmt_money(pnl)} ({pct:.2f}%)"


def send_daily_report():
    """Send strategy performance report to Telegram at market close."""
    data = get_performance_report()
    if not data:
        return

    lines = ["📊 *Strategy Performance Report*\n"]
    lines.append(f"{'Strategy':<22} | {'Balance':>9} | {'Trades':>6} | {'Win%':>6} | {'Total P&L':>17} | {'Today':>8}")
    lines.append("─" * 88)

    total_balance = total_pnl = total_today = 0.0
    total_trades = total_wins = 0
    for r in data:
        lines.append(
            f"{r['strategy']:<22} | ${r['current_capital']:>8.2f} | "
            f"{r['total_trades']:>6} | {r['win_rate']:>5.1f}% | "
            f"{_fmt_total_pnl(r['total_pnl'], r['current_capital'], STARTING_CAPITAL):>17} | "
            f"{_fmt_money(r['daily_pnl']):>8}"
        )
        total_balance += r["current_capital"]
        total_pnl     += r["total_pnl"]
        total_today   += r["daily_pnl"]
        total_trades  += r["total_trades"]
        total_wins    += r["winning_trades"]

    total_win_rate = (total_wins / total_trades * 100) if total_trades else 0.0
    lines.append("─" * 88)
    lines.append(
        f"{'TOTAL':<22} | ${total_balance:>8.2f} | "
        f"{total_trades:>6} | {total_win_rate:>5.1f}% | "
        f"{_fmt_total_pnl(total_pnl, total_balance, STARTING_CAPITAL * len(data)):>17} | "
        f"{_fmt_money(total_today):>8}"
    )

    # Find leader
    leader = data[0]
    lines.append(f"\n🏆 Leader: *{leader['strategy']}* ({_fmt_money(leader['total_pnl'])})")

    lines += _since_restart_lines()

    notifier.notify("\n".join(lines))
    print("[agent] Daily report sent.")


def _since_restart_lines() -> list:
    """'Since restart' section for the daily report — empty until the restart baseline is recorded."""
    since = get_baseline_report()
    if not since:
        return []
    rows = since["rows"]
    lines = [f"\n🔄 *Since restart* ({since['taken_at']:%b %d})"]
    lines.append(f"{'Strategy':<22} | {'Balance':>9} | {'Trades':>6} | {'Win%':>6} | {'P&L':>17}")
    lines.append("─" * 71)
    for r in rows:
        lines.append(
            f"{r['strategy']:<22} | ${r['capital']:>8.2f} | {r['trades']:>6} | "
            f"{r['win_rate']:>5.1f}% | {_fmt_total_pnl(r['pnl'], r['capital'], r['base_capital']):>17}"
        )
    base   = sum(r["base_capital"] for r in rows)
    pnl    = sum(r["pnl"] for r in rows)
    trades = sum(r["trades"] for r in rows)
    wins   = sum(r["wins"] for r in rows)
    lines.append("─" * 71)
    lines.append(
        f"{'TOTAL':<22} | ${base + pnl:>8.2f} | {trades:>6} | "
        f"{(wins / trades * 100 if trades else 0):>5.1f}% | "
        f"{_fmt_total_pnl(pnl, base + pnl, base):>17}"
    )
    return lines


def send_weekly_report():
    """Send weekly strategy performance recap to Telegram — Friday ~4:42 PM ET."""
    now_et = datetime.now(ET)
    week_start_et = (now_et - timedelta(days=now_et.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start_utc = week_start_et.astimezone(pytz.utc).replace(tzinfo=None)
    end_utc   = now_et.astimezone(pytz.utc).replace(tzinfo=None)

    data = get_weekly_performance_report(start_utc, end_utc)
    if not data:
        return

    # Total P&L (all-time, with % return) is shown alongside Week P&L so the
    # % return uses the same (balance - starting capital) formula as the daily report.
    total_pnl_by_strategy = {r["strategy"]: r["total_pnl"] for r in get_performance_report()}

    lines = [f"📅 *Weekly Recap* ({week_start_et.strftime('%b %d')} - {now_et.strftime('%b %d')})\n"]
    lines.append(f"{'Strategy':<22} | {'Balance':>9} | {'Trades':>6} | {'Win%':>6} | {'Week P&L':>9} | {'Total P&L':>17}")
    lines.append("─" * 92)

    total_balance = total_week_pnl = total_all_pnl = 0.0
    total_trades = total_wins = 0
    for r in data:
        all_pnl = total_pnl_by_strategy.get(r["strategy"], r["current_capital"] - STARTING_CAPITAL)
        lines.append(
            f"{r['strategy']:<22} | ${r['current_capital']:>8.2f} | "
            f"{r['trades']:>6} | {r['win_rate']:>5.1f}% | {_fmt_money(r['week_pnl']):>9} | "
            f"{_fmt_total_pnl(all_pnl, r['current_capital'], STARTING_CAPITAL):>17}"
        )
        total_balance  += r["current_capital"]
        total_week_pnl += r["week_pnl"]
        total_all_pnl  += all_pnl
        total_trades   += r["trades"]
        total_wins     += r["wins"]

    total_win_rate = (total_wins / total_trades * 100) if total_trades else 0.0
    lines.append("─" * 92)
    lines.append(
        f"{'TOTAL':<22} | ${total_balance:>8.2f} | "
        f"{total_trades:>6} | {total_win_rate:>5.1f}% | {_fmt_money(total_week_pnl):>9} | "
        f"{_fmt_total_pnl(total_all_pnl, total_balance, STARTING_CAPITAL * len(data)):>17}"
    )

    traded = [r for r in data if r["trades"] > 0]
    if traded:
        leader = max(traded, key=lambda r: r["week_pnl"])
        lines.append(
            f"\n🏆 Best this week: *{leader['strategy']}* "
            f"({_fmt_money(leader['week_pnl'])}, {leader['trades']} trades)"
        )

    notifier.notify("\n".join(lines))
    print("[agent] Weekly report sent.")


# ── Universe Builders ────────────────────────────────────────────────

def get_universe_c() -> list:
    """
    C1 screener universe: Nasdaq 100 + midcaps priced above C1_MIN_PRICE with
    at least C1_MIN_PREV_IEX_VOLUME shares traded on IEX in the previous
    session.

    Screens on the previous full day's bar, not today's: today's bar is
    partial during market hours, so a fixed volume floor on it lets almost
    nothing through in the morning and more as the day goes on (the old
    1M-share floor on today's IEX volume left C1 with 1-9 symbols a cycle).
    """
    try:
        client     = get_data_client()
        candidates = list(set(NASDAQ_100 + SP500_MIDCAP))
        req        = StockSnapshotRequest(symbol_or_symbols=candidates, feed="iex")
        snaps      = client.get_stock_snapshot(req)
        screened   = []
        no_prev = price_fail = volume_fail = 0
        for sym, snap in snaps.items():
            prev = getattr(snap, "previous_daily_bar", None)
            if not prev:
                no_prev += 1
            elif prev.close <= C1_MIN_PRICE:
                price_fail += 1
            elif prev.volume < C1_MIN_PREV_IEX_VOLUME:
                volume_fail += 1
            else:
                screened.append(sym)
        print(
            f"[scan] C1 universe: candidates={len(candidates)} snapshots={len(snaps)} "
            f"no_prev_bar={no_prev} | rejected: price<=${C1_MIN_PRICE:g}={price_fail} "
            f"prev_iex_vol<{C1_MIN_PREV_IEX_VOLUME:,}={volume_fail} | universe={len(screened)}"
        )
        return screened
    except Exception as e:
        print(f"[agent] Universe C error: {e}")
        return NASDAQ_100[:20]


# ── State ────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    account:     dict
    positions:   list
    candidates:  list
    exits_taken: list
    buys_taken:  list
    cycle_notes: str


# ── Node 1: Check exits ──────────────────────────────────────────────

# check_stops() (every minute), check_exits() (each cycle) and main.py's
# end-of-day close all close positions and book P&L, on separate scheduler
# threads — this keeps two of them from closing and booking the same one.
EXIT_LOCK = threading.Lock()


def stop_or_target_hit(pos: dict, strategy: str):
    """Exit reason if `pos` is past its strategy's stop-loss or take-profit, else None."""
    pnl_pct         = pos["pnl_pct"] / 100
    stop_loss_pct   = STRATEGY_STOP_LOSS_PCT.get(strategy, STOP_LOSS_PCT)
    take_profit_pct = STRATEGY_TAKE_PROFIT_PCT.get(strategy, TAKE_PROFIT_PCT)
    if pnl_pct <= -stop_loss_pct:
        return f"Stop loss hit ({pos['pnl_pct']:.1f}%)"
    if take_profit_pct is not None and pnl_pct >= take_profit_pct:
        return f"Take profit hit ({pos['pnl_pct']:.1f}%)"
    return None


def close_and_record(pos: dict, strategy: str, reason: str) -> bool:
    """Close `pos` at Alpaca, then mark its trade closed and book the P&L."""
    symbol = pos["symbol"]
    result = alpaca.close_position(symbol)
    if not result:
        return False

    pnl_dollar = pos["pnl"]
    notifier.notify_sell(
        symbol=symbol,
        price=pos["current"],
        qty=pos["qty"],
        pnl=pnl_dollar,
        reason=f"[{strategy}] {reason}"
    )

    db    = get_session()
    trade = db.query(Trade).filter_by(symbol=symbol, status="open").first()
    if trade:
        pnl_pct_val = (pos["current"] - trade.entry_price) / trade.entry_price * 100 if trade.entry_price else 0
        trade.status     = "closed"
        trade.exit_price = pos["current"]
        trade.pnl        = pnl_dollar
        trade.pnl_pct    = round(pnl_pct_val, 2)
        trade.exit_at    = datetime.utcnow()
        trade.reason     = reason
        trade.exit_order_id   = result["order_id"]
        trade.fill_reconciled = 0
        db.commit()
    db.close()

    update_strategy_capital(strategy, pnl_dollar)
    return True


TERMINAL_ORDER_STATUSES = {"filled", "canceled", "expired", "rejected", "done_for_day"}


def reconcile_exit_fills() -> float:
    """
    Correct trades closed at their booked price to their actual fill once the
    close order is done. Booking at the price when the close is sent ran
    about $0.30-0.55 per trade better than the real fills.
    """
    db = get_session()
    pending = [(t.id, t.symbol, t.strategy, t.exit_order_id) for t in
               db.query(Trade).filter(Trade.exit_order_id.isnot(None), Trade.fill_reconciled == 0).all()]
    db.close()

    total = 0.0
    for trade_id, symbol, strategy, order_id in pending:
        fill = alpaca.get_order_fill(order_id)
        if not fill or fill["status"] not in TERMINAL_ORDER_STATUSES:
            continue
        if fill["filled_qty"] > 0 and fill["filled_avg_price"]:
            delta = apply_exit_fill(trade_id, fill["filled_avg_price"], fill["filled_qty"])
            total += delta
            print(f"[fills] {symbol} [{strategy}] filled at ${fill['filled_avg_price']:.2f}: P&L adjusted {delta:+.2f}")
        else:
            # Close never filled — stop polling it; the position is still held
            # and the stale-row cleanup / next exit check will see it.
            db = get_session()
            db.query(Trade).filter_by(id=trade_id).update({Trade.fill_reconciled: 1})
            db.commit()
            db.close()
            print(f"[fills] WARNING: close order for {symbol} [{strategy}] ended {fill['status']} with no fill")
    return total


def book_delisted_positions() -> list:
    """
    Close the books on positions Alpaca lists as inactive / not tradable (e.g. a stock
    delisted after a cash buyout): the shares can't be sold, so their open trade rows
    are closed at the last price Alpaca marks them at, and the P&L is booked to the
    strategy. Alpaca's paper account may keep showing the shares until it pays out the
    cash; the exit checks skip them meanwhile. Run once a day after the close.
    """
    with EXIT_LOCK:
        positions = alpaca.get_open_positions()
        untradable = alpaca.get_untradable_symbols([p["symbol"] for p in positions])
        booked = []
        for pos in positions:
            if pos["symbol"] not in untradable:
                continue
            db = get_session()
            rows = db.query(Trade).filter_by(symbol=pos["symbol"], status="open").all()
            total_qty = sum((t.qty or 0) for t in rows) or 1.0
            for t in rows:
                price = pos["current"]
                pnl = pos["pnl"] * (t.qty or 0) / total_qty      # Alpaca's own P&L, split if several rows
                t.status, t.exit_price, t.exit_at = "closed", price, datetime.utcnow()
                t.pnl = pnl
                t.pnl_pct = round((price - t.entry_price) / t.entry_price * 100, 2) if t.entry_price else 0
                t.reason = (f"Delisted — not tradable at the broker; booked at its last price ${price:.2f} "
                            "(cash payout pending at Alpaca)")
                booked.append({"symbol": t.symbol, "strategy": t.strategy, "pnl": pnl, "price": price})
            db.commit()
            db.close()
            for b in booked[len(booked) - len(rows):]:
                update_strategy_capital(b["strategy"], b["pnl"])
        return booked


def check_stops() -> list:
    """
    Stop-loss / take-profit check only, run every minute by main.py. The
    full cycle (check_exits) only runs every 15 minutes, which let stops
    fill well past their level (1.8% stops closing at -2.5% to -4%).
    Signal-based and end-of-day exits stay in the full cycle. No Claude
    calls — one Alpaca positions call plus one DB read.
    """
    with EXIT_LOCK:
        reconcile_exit_fills()
        positions = alpaca.get_exitable_positions()   # skips working closes and untradable (delisted) shares
        if not positions:
            return []

        db   = get_session()
        rows = db.query(Trade.symbol, Trade.strategy).filter(
            Trade.status == "open",
            Trade.symbol.in_([p["symbol"] for p in positions])
        ).all()
        db.close()
        strategy_by_symbol = dict(rows)

        exits = []
        for pos in positions:
            strategy = strategy_by_symbol.get(pos["symbol"], "unknown")
            reason   = stop_or_target_hit(pos, strategy)
            if reason and close_and_record(pos, strategy, reason):
                print(f"[stops] Closed {pos['symbol']} [{strategy}]: {reason}")
                exits.append({**pos, "reason": reason, "strategy": strategy})
        return exits


def check_exits(state: AgentState) -> AgentState:
    with EXIT_LOCK:
        return _check_exits(state)


def _check_exits(state: AgentState) -> AgentState:
    positions    = alpaca.get_exitable_positions()   # skips working closes and untradable (delisted) shares
    exits        = []
    held_symbols = [p["symbol"] for p in positions]

    if held_symbols:
        daily_bars = fetch_daily_bars(held_symbols)
        bars_15min = fetch_15min_bars(held_symbols)
        sector_map = {e: True for e in SECTOR_ETF_TICKERS}
    else:
        daily_bars = pd.DataFrame()
        bars_15min = pd.DataFrame()
        sector_map = {}

    now_et  = datetime.now(ET)
    is_eod  = now_et.hour > 15 or (now_et.hour == 15 and now_et.minute >= 55)

    for pos in positions:
        symbol  = pos["symbol"]
        reason  = None

        # Look up trade in DB for strategy tag
        db    = get_session()
        trade = db.query(Trade).filter_by(symbol=symbol, status="open").first()
        strategy = trade.strategy if trade else "unknown"
        db.close()

        is_intraday = strategy in INTRADAY_STRATEGIES
        stop_reason = stop_or_target_hit(pos, strategy)

        # End of day forced close — intraday strategies only
        if is_intraday and is_eod:
            reason = "End of day exit"

        # Stop loss / take profit (also checked every minute by check_stops)
        elif stop_reason:
            reason = stop_reason

        # Intraday strategies (Earnings): no signal-based exit
        elif is_intraday:
            pass

        # Mark: SMA convergence sell signal
        elif strategy == "Mark":
            sig = get_mark_signal(symbol, daily_bars)
            if sig.get("sell_signal") == "True":
                reason = (
                    f"Mark sell: price below SMA13({sig.get('d_sma13')}), "
                    f"SMA34({sig.get('d_sma34')}), SMA200({sig.get('d_sma200')})"
                )

        # A1/C1/D1/Rocket (and anything else swing): standard SMA200 sell signal
        else:
            sig = get_signal(symbol, daily_bars, bars_15min, sector_map, 200, "exit_check")
            if sig.get("sell_signal") == "True":
                reason = (
                    f"SMA sell: daily 13({sig.get('d_sma13')}) & "
                    f"34({sig.get('d_sma34')}) below SMA200({sig.get('d_sma_base')})"
                )

        if reason and close_and_record(pos, strategy, reason):
            exits.append({**pos, "reason": reason, "strategy": strategy})

    state["positions"]   = alpaca.get_open_positions()
    state["account"]     = alpaca.get_account_summary()
    state["exits_taken"] = exits
    return state


# ── Node 2: Scan all strategies ───────────────────────────────────────

def scan_market(state: AgentState) -> AgentState:
    if not is_valid_trading_time():
        now = datetime.now(ET).strftime("%H:%M ET")
        state["candidates"]  = []
        state["cycle_notes"] = f"Outside trading window ({now}) — no scan."
        print(f"[agent] Outside trading window at {now}, skipping scan.")
        return state

    held = {p["symbol"] for p in state["positions"]}

    universe_c = get_universe_c()

    # All SMA200-baseline strategies scanned the same way: universe + tag.
    base_universes = {
        "sector":    (SECTOR_STOCKS, "A1_sector_sma200"),
        "screener":  (universe_c,    "C1_screener_sma200"),
        "nasdaq100": (list(set(NASDAQ_100)), "D1_nasdaq100_sma200"),
    }

    # Rocket scans the same broad universe as the (now-retired) Gap scanner.
    rocket_universe = list(set(SP500_FULL + NASDAQ_100))

    all_symbols = list(set(
        s for syms, _ in base_universes.values() for s in syms if s not in held
    ) | set(rocket_universe))
    mark_symbols = [s for s in SP500_FULL if s not in held]

    print(f"[agent] Fetching daily bars for {len(all_symbols)} symbols + ETFs...")
    all_fetch  = list(set(all_symbols + mark_symbols + SECTOR_ETF_TICKERS))
    daily_bars = fetch_daily_bars(all_fetch, days=400)
    bars_15min = fetch_15min_bars(all_symbols)

    sector_above_200 = fetch_sector_sma(SECTOR_ETF_TICKERS, daily_bars, 200)
    print(f"[agent] Above SMA200: {[e for e,v in sector_above_200.items() if v]}")

    print(f"[agent] Scanning {len(all_symbols)} symbols across {len(STRATEGIES)} strategies")

    candidates = []

    def scan_strategy(strategy_tag, symbols, signal_fn, checks):
        """
        Scan `symbols` for one strategy, append buy signals to `candidates`,
        and log a per-strategy diagnostic: how many symbols passed each
        filter independently, and which filter rejected each symbol first
        (in `checks` order). Strategies out of capital are skipped before
        scanning, and say so — including when one more position would push
        capital deployed in open positions past the strategy's balance.
        """
        capital = get_strategy_capital(strategy_tag)
        position_size = capital * POSITION_SIZE_PCT
        if position_size < 100:  # minimum $100 per trade
            print(f"[scan] {strategy_tag} SKIPPED: insufficient capital (${capital:.2f})")
            return
        deployed = get_strategy_deployed_capital(strategy_tag)
        if deployed + position_size > capital:
            print(f"[scan] {strategy_tag} SKIPPED: at capital limit "
                  f"(deployed ${deployed:,.2f} + ${position_size:,.2f} > balance ${capital:,.2f})")
            return

        scanned = no_data = no_intraday = buys = 0
        passed   = {label: 0 for label, _ in checks}
        rejected = {label: 0 for label, _ in checks}
        seen = set()
        for sym in symbols:
            if sym in held or sym in seen:
                continue
            sig = signal_fn(sym)
            if "error" in sig:
                no_data += 1
                continue
            scanned += 1
            # get_signal reports rsi/vol_ratio as 0.0 when there are no 15-min bars
            if "rsi" in sig and sig.get("rsi") == 0.0 and sig.get("vol_ratio") == 0.0:
                no_intraday += 1

            first_fail = None
            for label, key in checks:
                if sig.get(key) == "True":
                    passed[label] += 1
                elif first_fail is None:
                    first_fail = label
            if first_fail:
                rejected[first_fail] += 1

            if sig.get("buy_signal") == "True":
                buys += 1
                seen.add(sym)
                sig["position_size"] = round(position_size, 2)
                sig["strategy_capital"] = round(capital, 2)
                candidates.append(sig)

        extra = f" no_15min_data={no_intraday}" if no_intraday else ""
        print(
            f"[scan] {strategy_tag} universe={len(symbols)} scanned={scanned} "
            f"no_data={no_data}{extra} | "
            f"passed: {' '.join(f'{k}={v}' for k, v in passed.items())} | "
            f"rejected first by: {' '.join(f'{k}={v}' for k, v in rejected.items())} | "
            f"BUY signals={buys}"
        )

    sma200_checks = [
        ("sma200",                 "sma_above"),
        ("rsi>50",                 "rsi_ok"),
        (f"vol>={VOLUME_RATIO_MIN}x", "vol_ok"),
        ("sector",                 "sector_ok"),
    ]
    rocket_checks = [
        ("sma200",                 "sma_above"),
        (f"rsi>{ROCKET_RSI_MIN}",  "rsi_ok"),
        (f"vol>={ROCKET_VOL_RATIO_MIN}x", "vol_ok"),
        ("sector",                 "sector_ok"),
        (f"up>={ROCKET_PRICE_CHANGE_MIN_PCT}%", "price_change_ok"),
    ]
    mark_checks = [
        (f"compressed_{MARK_COMPRESSION_DAYS}d", "compression_ok"),
        ("sma13>34>200",           "sma_order_ok"),
        ("close>all_smas",         "price_above_all"),
        (f"vol>={MARK_VOLUME_RATIO_MIN}x", "volume_ok"),
    ]

    # A1 / C1 / D1: standard SMA200 signal over their own universe
    for symbols, strategy_tag in base_universes.values():
        scan_strategy(
            strategy_tag, symbols,
            lambda sym, tag=strategy_tag: get_signal(sym, daily_bars, bars_15min, sector_above_200, 200, tag),
            sma200_checks,
        )

    # Rocket: momentum breakout — stricter RSI/volume + same-day price move
    scan_strategy(
        "Rocket", rocket_universe,
        lambda sym: get_rocket_signal(sym, daily_bars, bars_15min, sector_above_200),
        rocket_checks,
    )

    # Mark: SMA 13/34/200 compression + breakout, full S&P 500
    scan_strategy(
        "Mark", mark_symbols,
        lambda sym: get_mark_signal(sym, daily_bars),
        mark_checks,
    )

    pre_claude = {}
    for c in candidates:
        pre_claude[c["strategy"]] = pre_claude.get(c["strategy"], 0) + 1
    print(f"[scan] BEFORE Claude: {len(candidates)} buy signals across strategies {pre_claude or '{}'}")

    # Mark signals first (no RSI/volume to rank by), then the rest sorted
    # by volume ratio, cap at top 20
    candidates = sorted(
        candidates,
        key=lambda x: (0 if x.get("strategy") == "Mark" else 1, -x.get("vol_ratio", 0))
    )[:MAX_CANDIDATES]
    state["candidates"] = candidates
    print(f"[agent] Found {len(candidates)} signals (after top-{MAX_CANDIDATES} cap): {[c['symbol'] for c in candidates]}")
    return state


# ── Node 3: Claude analysis ──────────────────────────────────────────

def analyze(state: AgentState) -> AgentState:
    if state.get("cycle_notes", "").startswith("Outside trading window"):
        state["buys_taken"] = []
        return state

    if not state["candidates"]:
        state["cycle_notes"] = "No signals this cycle."
        return state

    account    = state["account"]
    candidates = state["candidates"]
    positions  = state["positions"]

    system_prompt = """You are a swing trading agent managing 5 parallel strategies (a 6th, Earnings, trades on its own without your input).

Each stock in the list has passed all technical filters AND its strategy has available capital and position slots.

Your job is to SELECT which to buy. Buy as many as qualify. Rules:
1. There is no limit on positions per strategy or on buys per cycle — select every candidate that fits these guidelines
2. Always select candidates tagged strategy "Mark" (Mark has no RSI or volume filter, that's expected, not a red flag)
3. For non-Mark candidates: skip any with RSI > 75 (overbought); select the rest. RSI 52-68 and a higher volume ratio are the strongest setups, so list those first
4. YOU MUST SELECT at least 1 stock if the list is non-empty, unless every non-Mark stock has RSI > 75 and there are no Mark candidates
5. Keep each "reason" under 12 words so the response stays compact

Each candidate shows its strategy tag and position_size — use those exactly in your response.

Respond ONLY with JSON:
[{"symbol": "NVDA", "reason": "RSI 61, 1.4x volume, strong uptrend", "strategy": "D1_nasdaq100_sma200", "position_size": 300.0}]
If every candidate has RSI > 75 and none are tagged Mark: []"""

    user_msg = f"""
Total account: ${account['portfolio_value']:,.2f} | Cash: ${account['cash']:,.2f}
Total open positions: {len(positions)}

Candidates (all passed filters, sorted by volume ratio):
{json.dumps(candidates, indent=2)}

Select every candidate that fits the guidelines. Return JSON only.
"""

    try:
        response = llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_msg)
        ])

        picks = []
        raw = (response.content or "").strip()
        if raw:
            try:
                if "```" in raw:
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                raw = raw.strip()
                if raw:
                    parsed = json.loads(raw)
                    picks = parsed if isinstance(parsed, list) else []
            except Exception as e:
                print(f"[agent] Could not parse LLM response as JSON: {e}")
                picks = []

        state["buys_taken"] = picks

        strategy_counts = {}
        for p in picks:
            s = p.get("strategy", "unknown")
            strategy_counts[s] = strategy_counts.get(s, 0) + 1
        state["cycle_notes"] = (
            f"Signals: {len(candidates)} | Buys: {len(picks)} | {strategy_counts}"
        )

        db = get_session()
        db.add(AgentLog(summary=state["cycle_notes"], raw_output=response.content))
        db.commit()
        db.close()

    except Exception as e:
        state["cycle_notes"] = f"Analysis error: {e}"
        state["buys_taken"]  = []
        notifier.notify_error(f"Analysis failed: {e}")

    return state


# ── Node 4: Execute buys ─────────────────────────────────────────────

def execute(state: AgentState) -> AgentState:
    picks = state.get("buys_taken", [])

    # Alpaca merges same-symbol buys into one position, so a stock that qualifies
    # for two strategies must only be bought once (first pick wins) — otherwise
    # the database ends up with two open rows for one position, and only one of
    # them ever gets closed.
    owned = {p["symbol"] for p in state.get("positions", [])}

    # Capital enforcement: several picks for one strategy can land in the same
    # cycle, so track deployed capital as we buy — a strategy can't open a
    # position that would push deployed capital past its current balance.
    deployed = {}

    for pick in picks:
        symbol        = pick["symbol"]
        strategy      = pick.get("strategy", "unknown")
        reason        = pick.get("reason", "Signal")

        if symbol in owned:
            print(f"[execute] Skipping {symbol} [{strategy}]: already held or bought this cycle")
            continue

        candidate = next((c for c in state["candidates"]
                         if c["symbol"] == symbol and c.get("strategy") == strategy), None)
        if not candidate:
            candidate = next((c for c in state["candidates"] if c["symbol"] == symbol), None)
        price = candidate["price"] if candidate else 0
        # Use the size computed at scan time (POSITION_SIZE_PCT of the strategy's
        # capital), never a figure echoed back by the model, so 15% holds.
        if candidate and "position_size" in candidate:
            position_size = float(candidate["position_size"])
        else:
            position_size = float(pick.get("position_size", 0))
        if position_size <= 0:
            continue

        if strategy not in deployed:
            deployed[strategy] = get_strategy_deployed_capital(strategy)
        capital = get_strategy_capital(strategy)
        if deployed[strategy] + position_size > capital:
            print(f"[execute] Skipping {symbol} [{strategy}]: capital limit "
                  f"(deployed ${deployed[strategy]:,.2f} + ${position_size:,.2f} > balance ${capital:,.2f})")
            continue

        result = alpaca.place_buy_order(symbol, notional=position_size)
        if result:
            owned.add(symbol)
            deployed[strategy] += position_size
            full_reason = f"[{strategy}] {reason}"
            notifier.notify_buy(symbol, price, position_size, full_reason)

            db = get_session()
            db.add(Trade(
                order_id=result["order_id"],
                symbol=symbol,
                side="buy",
                qty=round(position_size / price, 4) if price else 0,
                entry_price=price,
                status="open",
                strategy=strategy,
                reason=full_reason,
                entry_at=datetime.utcnow()
            ))
            db.commit()
            db.close()

    return state


# ── Node 5: Notify summary ───────────────────────────────────────────

def notify_summary(state: AgentState) -> AgentState:
    account = alpaca.get_account_summary()
    notifier.notify_cycle_summary(
        positions=len(state["positions"]),
        cash=account["cash"],
        pnl_today=account["pnl_today"],
        notes=state.get("cycle_notes", "Cycle complete.")
    )
    return state


# ── Build the graph ──────────────────────────────────────────────────

def build_agent():
    graph = StateGraph(AgentState)
    graph.add_node("check_exits",    check_exits)
    graph.add_node("scan_market",    scan_market)
    graph.add_node("analyze",        analyze)
    graph.add_node("execute",        execute)
    graph.add_node("notify_summary", notify_summary)
    graph.set_entry_point("check_exits")
    graph.add_edge("check_exits",    "scan_market")
    graph.add_edge("scan_market",    "analyze")
    graph.add_edge("analyze",        "execute")
    graph.add_edge("execute",        "notify_summary")
    graph.add_edge("notify_summary", END)
    return graph.compile()


# ── Run one cycle ────────────────────────────────────────────────────

def run_cycle():
    print(f"[agent] Starting cycle at {datetime.utcnow().isoformat()}")
    run_earnings_scan()
    agent = build_agent()
    initial_state: AgentState = {
        "account":     alpaca.get_account_summary(),
        "positions":   alpaca.get_open_positions(),
        "candidates":  [],
        "exits_taken": [],
        "buys_taken":  [],
        "cycle_notes": "",
    }
    agent.invoke(initial_state)
    print(f"[agent] Cycle complete at {datetime.utcnow().isoformat()}")
