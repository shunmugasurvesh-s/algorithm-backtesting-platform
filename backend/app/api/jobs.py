"""In-memory background jobs. Run ONE server process; restarting clears jobs."""
import json
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

from backtest import Config
from ingestion import load_instruments
from metrics import evaluate
from service import backtest
from strategies import create_strategy

# One worker: two runs must not write the same price file at once
executor = ThreadPoolExecutor(max_workers=1)
JOBS: dict[str, dict] = {}
MAX_JOBS = 20


def records(df):
    """DataFrame -> JSON-safe list (NaN becomes null, dates become ISO text)."""
    return json.loads(df.to_json(orient="records", date_format="iso"))


def submit(request):
    finished = [k for k, v in JOBS.items() if v["status"] in ("done", "failed")]
    for key in finished[:max(0, len(JOBS) - MAX_JOBS + 1)]:
        del JOBS[key]
    job_id = uuid.uuid4().hex
    JOBS[job_id] = {"status": "queued", "progress": None, "error": None, "result": None}
    executor.submit(_run, job_id, request)
    return job_id


def _run(job_id, req):
    job = JOBS[job_id]
    job["status"] = "running"
    try:
        config = Config(**req.model_dump(include={
            "initial_capital", "allocation", "max_positions", "risk_pct",
            "stop_loss_pct", "take_profit_pct", "fee_pct", "slippage_pct"}))
        report = backtest(
            req.tickers, req.start.isoformat(), req.end.isoformat(), config,
            strategy_key=req.strategy_key, params=req.params,
            allow_partial=req.allow_partial,
            progress=lambda done, total: job.update(progress={"done": done, "total": total}))
        types = {i["symbol"]: i["type"] for i in load_instruments()}
        m = evaluate(report, types, config)
        stats = records(__import__("pandas").DataFrame([m["trade_stats"]]))[0]

        job["charts"] = (report.prices, report.result.fills)
        strategy = create_strategy(req.strategy_key, req.params)
        settings = "/".join(str(v) for v in strategy.params.values())
        meta = {"strategy": f"{strategy.name} ({settings})", "start": req.start, "end": req.end,
                "tickers": len(report.prices), "initial_capital": req.initial_capital,
                "stop": req.stop_loss_pct and f"{req.stop_loss_pct:.0%}",
                "target": req.take_profit_pct and f"{req.take_profit_pct:.0%}"}
        job["statement"] = (meta, m, report.result.fills, report.result.open_positions,
                            report.warnings)
        job["result"] = {
            "strategy": f"{strategy.name} ({settings})",
            "summary": json.loads(m["summary"].to_json()),
            "trade_stats": stats,
            "per_ticker": records(m["per_ticker"]),
            "curves": records(m["curves"].rename_axis("Date").reset_index()),
            "trades": records(m["lots"]),
            "open_positions": records(report.result.open_positions),
            "yearly_tax": records(m["yearly_tax"]),
            "tickers": list(report.prices),
            "warnings": report.warnings,
        }
        job["status"] = "done"
    except ValueError as exc:      # bad input or missing data: safe to show
        job.update(status="failed", error=str(exc))
    except Exception:
        logging.exception("Backtest %s failed", job_id)
        job.update(status="failed", error="Unexpected server error")
