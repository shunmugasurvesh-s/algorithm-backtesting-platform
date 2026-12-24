import numpy as np
import pandas as pd
import yfinance as yf

from backtest import Config, run_backtest
from strategies import create_strategy
from tax import TaxConfig, apply_tax, returns_summary



reliance = yf.Ticker("RELIANCE.NS")
ohlcv = reliance.history(period="2y", interval="1d")

data = {"RELIANCE": ohlcv}
strategy = create_strategy("sma_crossover")

cfg = Config(initial_capital=1_000_000, allocation="equal", take_profit_pct=0.2)
res = run_backtest(data, strategy, cfg, start="2022-06-01")
print("equal", len(res.trades), "trades,", round(res.equity.iloc[-1]))
print(res.trades["Reason"].value_counts().to_dict())

# Books must balance: final equity = capital + realised + unrealised
expected = (cfg.initial_capital + res.trades["Net PnL"].sum()
            + res.open_positions["Unrealized PnL"].sum())
assert abs(expected - res.equity.iloc[-1]) < 0.01

summary = returns_summary(res.equity, apply_tax(res.trades, res.equity, {"RELIANCE": "EQUITY"}, TaxConfig())[2], cfg.initial_capital)
print(summary)