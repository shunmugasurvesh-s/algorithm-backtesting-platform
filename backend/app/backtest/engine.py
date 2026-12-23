"""Long-only, daily or intraday backtest engine. Run once per currency (NSE or US).

Order of events on each bar:
  1. Positions exit at the Open (SELL signal from the previous bar, or a gap
     through stop-loss / take-profit).
  2. Pending BUY signals fill at the Open.
  3. Stop-loss / take-profit are checked against High and Low. If one bar hits
     both, the stop is assumed to have come first (conservative).

One open position per ticker (no pyramiding), so each exit closes exactly one
lot and the trade list is FIFO by construction. Taxes are applied afterwards.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import floor

import pandas as pd

from strategies import Signal, Strategy


@dataclass(frozen=True)
class Config:
    initial_capital: float
    allocation: str = "shared"            # "shared" or "equal"
    max_positions: int | None = None      # default: number of tickers
    risk_pct: float = 0.02                # equity lost if the stop is hit at its price
    stop_loss_pct: float | None = 0.08
    take_profit_pct: float | None = None
    fee_pct: float = 0.001                # per side
    slippage_pct: float = 0.0005          # per side

    def __post_init__(self):
        if self.initial_capital <= 0:
            raise ValueError("initial_capital must be positive")
        if self.allocation not in ("shared", "equal"):
            raise ValueError("allocation must be 'shared' or 'equal'")
        if self.max_positions is not None and self.max_positions < 1:
            raise ValueError("max_positions must be at least 1")
        if not 0 < self.risk_pct <= 1:
            raise ValueError("risk_pct is a fraction, e.g. 0.02 for 2%")
        if self.stop_loss_pct is not None and not 0 < self.stop_loss_pct < 1:
            raise ValueError("stop_loss_pct is a fraction between 0 and 1")


@dataclass
class Position:
    qty: int
    entry_date: pd.Timestamp
    entry_price: float
    entry_fee: float
    stop: float | None
    target: float | None


@dataclass
class Result:
    trades: pd.DataFrame          # closed lots (input for tax and metrics)
    fills: pd.DataFrame           # every BUY/SELL (input for the PDF ledger)
    equity: pd.Series             # pre-tax portfolio value per bar
    open_positions: pd.DataFrame


TRADE_COLUMNS = ["Ticker", "Qty", "Entry Date", "Entry Price", "Exit Date",
                 "Exit Price", "Holding Days", "Fees", "Gross PnL", "Net PnL", "Reason"]
FILL_COLUMNS = ["Date", "Ticker", "Side", "Qty", "Price", "Value", "Fee", "Reason"]


def run_backtest(data: dict[str, pd.DataFrame], strategy: Strategy, config: Config,
                 start=None, end=None) -> Result:
    """`data` maps ticker -> OHLCV, including warm-up bars before `start`."""
    if not data:
        raise ValueError("No tickers supplied")

    frames = {}
    for ticker, ohlcv in data.items():
        df = strategy.run(ohlcv)
        df["Pending"] = df["Signal"].shift(1, fill_value=Signal.HOLD)  # act next bar
        df = df.loc[start:end]
        if df[["Open", "High", "Low"]].isna().any().any():
            raise ValueError(f"{ticker}: missing Open/High/Low values")
        frames[ticker] = df.to_dict("index")

    dates = sorted(set().union(*frames.values()))
    if not dates:
        raise ValueError("No bars in the selected date range")

    tickers = list(frames)
    max_positions = config.max_positions or len(tickers)
    # "equal" gives each ticker its own cash pool; "shared" uses a single pool
    if config.allocation == "equal":
        pool = {t: t for t in tickers}
        cash = {t: config.initial_capital / len(tickers) for t in tickers}
    else:
        pool = {t: "all" for t in tickers}
        cash = {"all": config.initial_capital}

    positions: dict[str, Position] = {}
    last_close: dict[str, float] = {}
    trades, fills, curve = [], [], []

    def pool_equity(key):
        return cash[key] + sum(p.qty * last_close[t]
                               for t, p in positions.items() if pool[t] == key)

    def record(date, ticker, side, qty, price, fee, reason):
        fills.append([date, ticker, side, qty, price, qty * price, fee, reason])

    def sell(date, ticker, raw_price, reason):
        p = positions.pop(ticker)
        price = raw_price * (1 - config.slippage_pct)
        fee = p.qty * price * config.fee_pct
        cash[pool[ticker]] += p.qty * price - fee
        gross = p.qty * (price - p.entry_price)
        fees = p.entry_fee + fee
        trades.append([ticker, p.qty, p.entry_date, p.entry_price, date, price,
                       (date - p.entry_date).days, fees, gross, gross - fees, reason])
        record(date, ticker, "SELL", p.qty, price, fee, reason)

    def buy(date, ticker, raw_price):
        key = pool[ticker]
        price = raw_price * (1 + config.slippage_pct)
        equity = pool_equity(key)
        slot = equity / max_positions if config.allocation == "shared" else equity
        budget = min(slot, cash[key])
        if config.stop_loss_pct:
            budget = min(budget, equity * config.risk_pct / config.stop_loss_pct)
        qty = floor(budget / (price * (1 + config.fee_pct)))
        if qty < 1:
            return
        fee = qty * price * config.fee_pct
        cash[key] -= qty * price + fee
        stop = price * (1 - config.stop_loss_pct) if config.stop_loss_pct else None
        target = price * (1 + config.take_profit_pct) if config.take_profit_pct else None
        positions[ticker] = Position(qty, date, price, fee, stop, target)
        record(date, ticker, "BUY", qty, price, fee, "signal")

    for date in dates:
        bars = {t: frames[t][date] for t in tickers if date in frames[t]}

        # 1. Exits at the open
        for t, bar in bars.items():
            p = positions.get(t)
            if p is None:
                continue
            if p.stop and bar["Open"] <= p.stop:
                sell(date, t, bar["Open"], "stop_loss")
            elif p.target and bar["Open"] >= p.target:
                sell(date, t, bar["Open"], "take_profit")
            elif bar["Pending"] == Signal.SELL:
                sell(date, t, bar["Open"], "signal")

        # 2. Entries at the open (ties go to the order tickers were supplied)
        for t, bar in bars.items():
            if (bar["Pending"] == Signal.BUY and t not in positions
                    and len(positions) < max_positions):
                last_close.setdefault(t, bar["Open"])
                buy(date, t, bar["Open"])

        # 3. Intrabar stop / target
        for t, bar in bars.items():
            p = positions.get(t)
            if p is None:
                continue
            if p.stop and bar["Low"] <= p.stop:
                sell(date, t, p.stop, "stop_loss")
            elif p.target and bar["High"] >= p.target:
                sell(date, t, p.target, "take_profit")

        for t, bar in bars.items():
            last_close[t] = bar["Close"]
        curve.append(sum(pool_equity(key) for key in cash))

    open_rows = [[t, p.qty, p.entry_date, p.entry_price, last_close[t],
                  p.qty * (last_close[t] - p.entry_price) - p.entry_fee]
                 for t, p in positions.items()]
    return Result(
        trades=pd.DataFrame(trades, columns=TRADE_COLUMNS),
        fills=pd.DataFrame(fills, columns=FILL_COLUMNS),
        equity=pd.Series(curve, index=pd.Index(dates, name="Date"), name="Equity"),
        open_positions=pd.DataFrame(open_rows, columns=[
            "Ticker", "Qty", "Entry Date", "Entry Price", "Last Close", "Unrealized PnL"]),
    )
