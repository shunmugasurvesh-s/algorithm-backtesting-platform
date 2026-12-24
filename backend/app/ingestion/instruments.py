"""Builds the supported universe: Nifty 500 + Indian equity ETFs. Run daily."""
import io
import re

import pandas as pd
import requests

from . import store

BASE = "https://nsearchives.nseindia.com/content/"
URLS = {
    "nifty50": BASE + "indices/ind_nifty50list.csv",
    "nifty500": BASE + "indices/ind_nifty500list.csv",
    "etf": BASE + "equities/eq_etfseclist.csv",
}
# An ETF must track an Indian index and match none of the excluded words
INDIAN = re.compile(r"nifty|sensex|bse", re.I)
EXCLUDED = re.compile(r"gold|silver|liquid|gilt|g-?sec|bond|sdl|debt|1d rate|overnight|"
                      r"money market|nasdaq|s&p ?500|hang ?seng|nyse|msci", re.I)


def _fetch(url):
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df.columns = [re.sub(r"[^a-z]", "", c.lower()) for c in df.columns]
    return df.fillna("")


def build_instruments():
    """Raises on a bad download, leaving the last good instruments.json in place."""
    n50, n500, etfs = (_fetch(URLS[k]) for k in ("nifty50", "nifty500", "etf"))
    if len(n50) < 45 or len(n500) < 450:
        raise ValueError("Index list looks truncated")

    top50 = set(n50["symbol"])
    items = {r["symbol"]: {
        "symbol": r["symbol"], "name": r["companyname"], "type": "EQUITY",
        "baskets": ["NIFTY500"] + (["NIFTY50"] if r["symbol"] in top50 else []),
    } for _, r in n500.iterrows()}

    overrides = store.read_json("etf_overrides.json", {})
    for _, r in etfs.iterrows():
        symbol = r["symbol"]
        text = " ".join(str(r.get(c, "")) for c in ("underlying", "securityname"))
        wanted = bool(INDIAN.search(text)) and not EXCLUDED.search(text)
        if symbol in overrides.get("include", []):
            wanted = True
        if wanted and symbol not in overrides.get("exclude", []):
            items[symbol] = {"symbol": symbol, "name": r.get("securityname") or symbol,
                             "type": "ETF", "baskets": []}

    if sum(i["type"] == "ETF" for i in items.values()) < 20:
        raise ValueError("ETF list looks wrong; check the file's columns")
    result = sorted(items.values(), key=lambda i: i["symbol"])
    store.write_json("instruments.json", result)
    return result


def load_instruments():
    return store.read_json("instruments.json") or build_instruments()


def basket(name):
    return [i["symbol"] for i in load_instruments() if name in i["baskets"]]