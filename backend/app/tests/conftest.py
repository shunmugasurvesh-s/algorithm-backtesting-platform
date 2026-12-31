"""Shared fixtures. No test touches the network or your real data folder."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import config  # noqa: E402


def make_prices(index, seed=1):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, len(index))))
    open_ = np.r_[close[0], close[:-1]]
    return pd.DataFrame({"Open": open_, "High": np.maximum(open_, close) * 1.01,
                         "Low": np.minimum(open_, close) * 0.99, "Close": close,
                         "Volume": 1000}, index=index)


@pytest.fixture
def prices():
    return make_prices(pd.bdate_range("2021-01-01", periods=800))


@pytest.fixture
def offline(tmp_path, monkeypatch):
    """Temporary data folder and a fake Yahoo. Returns the list of download calls."""
    from ingestion import downloader, store

    calls = []

    def fake_download(symbols, start, end, **_):
        calls.append(list(symbols))
        index = pd.bdate_range(start, end, inclusive="left", name="Date")
        return pd.concat({s: make_prices(index) for s in symbols}, axis=1)

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(downloader.yf, "download", fake_download)
    store.write_json("instruments.json", [
        {"symbol": "TCS", "name": "TCS", "type": "EQUITY", "baskets": []}])
    return calls
