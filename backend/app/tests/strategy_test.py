import pandas as pd
import numpy as np 
import yfinance as yf


from strategies import create_strategy, STRATEGIES


reliance = yf.Ticker("RELIANCE.NS")
ohlcv = reliance.history(period="2y", interval="1d")

for params in ({}, {"fast_window": 50, "slow_window": 200}):
    strategy = create_strategy("sma_crossover", params)
    result = strategy.run(ohlcv)
    print(strategy.params)
    print(result.loc[result["Signal"] != 0, ["Close", *strategy.indicator_columns, "Signal"]])

    # No-lookahead check: cutting off the future must not change past signals
    assert strategy.run(ohlcv.iloc[:400])["Signal"].equals(result["Signal"].iloc[:400])

print("OK")
print(STRATEGIES)
