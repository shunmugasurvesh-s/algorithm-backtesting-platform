"""All file access lives here, so moving to S3 later only changes this module."""
import json
import os

import pandas as pd

from . import config


def _write(path, writer):
    """Write to a temp file, then swap: a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    writer(tmp)
    os.replace(tmp, path)


def write_json(name, value):
    _write(config.DATA_DIR / name, lambda p: p.write_text(json.dumps(value)))


def read_json(name, default=None):
    path = config.DATA_DIR / name
    return json.loads(path.read_text()) if path.exists() else default


def read_prices(ticker):
    path = config.DATA_DIR / "ohlcv" / f"{ticker}.parquet"
    meta = read_json(f"meta/{ticker}.json")
    if not path.exists() or meta is None:
        return None, None
    return pd.read_parquet(path), meta


def write_prices(ticker, df, checked_through):
    _write(config.DATA_DIR / "ohlcv" / f"{ticker}.parquet", df.to_parquet)
    write_json(f"meta/{ticker}.json", {
        "checked_through": str(checked_through), "last_bar": str(df.index[-1].date())})