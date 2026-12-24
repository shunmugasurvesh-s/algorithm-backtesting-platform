"""Batched yfinance downloads with retries. Returns only tickers that have data."""
import time

import pandas as pd
import yfinance as yf

COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def clean(df):
    df = df[COLUMNS].dropna(subset=COLUMNS[:4])
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df[~((df["Volume"] == 0) & (df["High"] == df["Low"]))]


def download(tickers, start, end, batch=50, retries=3, pause=2.0, on_batch=None):
    """`start` and `end` are dates, both inclusive."""
    found = {}
    for i in range(0, len(tickers), batch):
        pending = tickers[i:i + batch]
        size = len(pending)
        for attempt in range(retries):
            try:
                raw = yf.download(
                    [f"{t}.NS" for t in pending], start=start,
                    end=end + pd.Timedelta(days=1), auto_adjust=True,
                    group_by="ticker", progress=False, threads=4)
                for t in pending:
                    if f"{t}.NS" in raw.columns.get_level_values(0):
                        df = clean(raw[f"{t}.NS"])
                        if not df.empty:
                            found[t] = df
            except Exception as exc:  # network or rate limit: retry
                print(f"Download attempt {attempt + 1} failed: {exc}")
            pending = [t for t in pending if t not in found]
            if not pending:
                break
            time.sleep(pause * 2 ** attempt)
        if on_batch:
            on_batch(size)
        if i + batch < len(tickers):
            time.sleep(pause)
    return found