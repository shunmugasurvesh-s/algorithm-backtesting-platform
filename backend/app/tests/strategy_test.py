import pandas as pd
import numpy as np 
import yfinance as yf


from strategies import create_strategy, STRATEGIES

def return_signals(ticker):
    stock = yf.Ticker(ticker)
    ohlcv = stock.history(period="2y", interval="1d")

    for params in ({"fast_window": 30, "slow_window": 50}):
        strategy = create_strategy("sma_crossover", params)
    
        result = strategy.run(ohlcv)
    
        # No-lookahead check: cutting off the future must not change past signals
        assert strategy.run(ohlcv.iloc[:400])["Signal"].equals(result["Signal"].iloc[:400])

        return result
