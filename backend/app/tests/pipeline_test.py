from ingestion import basket, load_instruments
from service import backtest
from backtest import Config
from metrics import evaluate

types = {i["symbol"]: i["type"] for i in load_instruments()}

configs = {
    "With 8% Stop-Loss": Config(1_000_000, max_positions=10),
    "Without Stop-Loss (None)": Config(1_000_000, max_positions=10, stop_loss_pct=None),
}

for name, cfg in configs.items():
    report = backtest(
        basket("NIFTY50"),
        "2020-01-01",
        "2025-12-31",
        cfg,
        allow_partial=True,
    )
    m = evaluate(report, types, cfg)
    print(f"\n=== {name} ===")
    print(m["summary"].round(2).to_string())
    print("Trade stats:", m["trade_stats"])

    import pandas as pd

df = pd.read_parquet("data/ohlcv/NIFTYBEES.parquet").loc[:"2026-12-29"]
fast, slow = df["Close"].rolling(30).mean(), df["Close"].rolling(50).mean()
above = fast > slow
cross = above.ne(above.shift()) & slow.shift().notna()

act = cross.shift(1, fill_value=False)          # trade on the next bar
up = above.shift(1, fill_value=False)
start = pd.Timestamp("2017-01-30")
buys = df.index[act & up & (df.index >= start)]
sells = df.index[act & ~up & (df.index > buys[0])]

trades, still_open = report.result.trades, report.result.open_positions
print(list(buys) == list(trades["Entry Date"]) + list(still_open["Entry Date"]))
print(list(sells) == list(trades["Exit Date"]))