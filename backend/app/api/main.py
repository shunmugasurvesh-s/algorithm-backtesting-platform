import os

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from ingestion import load_instruments
from reports import build_statement
from strategies import STRATEGIES

from . import jobs
from .schemas import BacktestRequest

app = FastAPI(title="Strategy Backtesting API")
app.add_middleware(
    CORSMiddleware, allow_methods=["GET", "POST"], allow_headers=["*"],
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","))


def _job(job_id):
    if job_id not in jobs.JOBS:
        raise HTTPException(404, "Backtest not found")
    return jobs.JOBS[job_id]


@app.get("/strategies")
def list_strategies():
    return [s.describe() for s in STRATEGIES.values()]


@app.get("/instruments")
def list_instruments():
    return load_instruments()


@app.post("/backtests", status_code=202)
def start_backtest(req: BacktestRequest):
    # Fail fast on mistakes that need no data
    try:
        labels = [jobs.label(*c) for c in jobs.choices(req)]
    except (ValueError, OverflowError) as exc:
        raise HTTPException(400, str(exc))
    if len(set(labels)) != len(labels):
        raise HTTPException(400, "The same strategy and settings were added twice")
    unknown = set(req.tickers) - {i["symbol"] for i in load_instruments()}
    if unknown:
        raise HTTPException(400, f"Unsupported tickers: {sorted(unknown)}")
    return {"id": jobs.submit(req)}


@app.get("/backtests/{job_id}")
def get_backtest(job_id: str):
    job = _job(job_id)
    return {k: job[k] for k in ("status", "progress", "error", "result")}


def _pick(items, run):
    if not 0 <= run < len(items):
        raise HTTPException(404, "No such strategy in this backtest")
    return items[run]


@app.get("/backtests/{job_id}/chart/{ticker}")
def get_chart(job_id: str, ticker: str, run: int = 0):
    job = _job(job_id)
    if job["status"] != "done":
        raise HTTPException(409, "Backtest is not finished")
    prices, fills = _pick(job["charts"], run)
    if ticker not in prices:
        raise HTTPException(404, "Ticker is not part of this backtest")
    return {"candles": jobs.records(prices[ticker].rename_axis("Date").reset_index()),
            "markers": jobs.records(fills[fills["Ticker"] == ticker])}


@app.get("/backtests/{job_id}/report.pdf")
def get_statement(job_id: str, run: int = 0):
    job = _job(job_id)
    if job["status"] != "done":
        raise HTTPException(409, "Backtest is not finished")
    return Response(build_statement(*_pick(job["statements"], run)), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="backtest_statement.pdf"'})
