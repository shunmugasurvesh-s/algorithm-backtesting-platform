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