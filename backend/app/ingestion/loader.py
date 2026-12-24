"""Returns engine-ready frames, downloading only what the store does not have."""
import numpy as np
import pandas as pd

from . import config, store
from .downloader import download


def last_complete_day():
    """Today counts only after 16:00 IST, so partial candles are never stored."""
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    day = now.date()
    return day if now.hour >= 16 else day - pd.Timedelta(days=1)


def sync(tickers, progress=None):
    """Bring the store up to date. Returns {ticker: DataFrame}."""
    today = last_complete_day()
    full_start = today - pd.DateOffset(years=config.HISTORY_YEARS)
    frames, cached, missing, stale = {}, {}, [], {}
    done, total = 0, len(tickers)

    def tick(n):
        nonlocal done
        done += n
        if progress:
            progress(done, total)

    for t in tickers:
        df, meta = store.read_prices(t)
        if df is None:
            missing.append(t)
        elif meta["checked_through"] >= str(today):
            frames[t] = df
        else:  # overlap the last 10 days to detect re-adjusted prices
            cached[t] = df
            since = (df.index[-1] - pd.Timedelta(days=10)).date()
            stale.setdefault(since, []).append(t)
    tick(len(frames))

    for since, group in stale.items():
        new = download(group, since, today)
        for t in group:
            old = cached[t]
            if t not in new:  # keep old data; the loader reports it as stale
                frames[t] = old
                tick(1)
                continue
            common = old.index.intersection(new[t].index)
            same = len(common) > 0 and np.isclose(
                old.loc[common, "Close"], new[t].loc[common, "Close"], rtol=1e-4).all()
            if not same:  # split or dividend: refetch everything
                missing.append(t)
                continue
            df = pd.concat([old, new[t]])
            frames[t] = df[~df.index.duplicated(keep="last")].sort_index()
            store.write_prices(t, frames[t], today)
            tick(1)

    if missing:
        for t, df in download(missing, full_start.date(), today, on_batch=tick).items():
            store.write_prices(t, df, today)
            frames[t] = df
    return frames


def load_many(tickers, start, end, warmup_bars, progress=None):
    """Returns (data, failed tickers, warnings)."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    today = pd.Timestamp(last_complete_day())
    if not today - pd.DateOffset(years=config.WINDOW_YEARS) <= start <= end:
        raise ValueError(f"Dates must be in order and within {config.WINDOW_YEARS} years")
    end = min(end, today)

    tickers = list(dict.fromkeys(tickers))
    frames = sync(tickers, progress)
    data, failed, warnings = {}, [], []
    for t in tickers:  # keeps the caller's order, which decides signal ties
        df = frames.get(t)
        if df is None or df.loc[start:end].empty:
            failed.append(t)
            continue
        first = max(df.index.searchsorted(start) - warmup_bars, 0)
        data[t] = df.iloc[first:].loc[:end]
        history = int((data[t].index < start).sum())
        if history < warmup_bars:
            warnings.append(f"{t}: {history}/{warmup_bars} warm-up bars; signals start late")
        if df.index[-1] < end - pd.Timedelta(days=7):
            warnings.append(f"{t}: data ends {df.index[-1].date()}")
    return data, failed, warnings