import time

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)
BODY = {"strategy_key": "sma_crossover", "tickers": ["TCS"],
        "start": "2022-01-01", "end": "2025-12-31"}


def finish(body):
    job = client.post("/backtests", json=body).json()["id"]
    for _ in range(300):
        state = client.get(f"/backtests/{job}").json()
        if state["status"] in ("done", "failed"):
            assert state["status"] == "done", state["error"]
            return job, state["result"]
        time.sleep(0.1)
    raise AssertionError("backtest did not finish")


def test_comparison_run_charts_and_pdf(offline):
    job, result = finish({**BODY, "compare": [{"strategy_key": "rsi_reversion"}]})
    assert len(result["runs"]) == 2
    assert "Buy and Hold" in result["summary"]
    assert client.get(f"/backtests/{job}/chart/TCS?run=1").status_code == 200
    assert client.get(f"/backtests/{job}/report.pdf").content.startswith(b"%PDF")

    downloads = len(offline)
    finish(BODY)
    assert len(offline) == downloads  # second run is served from the cache


def test_single_stock_invests_almost_everything(offline):
    trade = finish(BODY)[1]["runs"][0]["trades"][0]
    assert 990_000 < trade["Qty"] * trade["Entry Price"] <= 1_000_000


def test_bad_requests(offline):
    assert client.post("/backtests", json={**BODY, "fee_pct": -1}).status_code == 422
    assert client.post("/backtests", json={**BODY, "tickers": ["NOPE"]}).status_code == 400
