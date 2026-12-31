"""In-memory background jobs. Run ONE server process; restarting clears jobs."""
import json
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

import pandas

from backtest import Config
from ingestion import load_instruments
from metrics import evaluate
from service import compare
from strategies import create_strategy

# One worker: two runs must not write the same price file at once
executor = ThreadPoolExecutor(max_workers=1)
JOBS: dict[str, dict] = {}
MAX_JOBS = 20


def records(df):
    """DataFrame -> JSON-safe list (NaN becomes null, dates become ISO text)."""
    return json.loads(df.to_json(orient="records", date_format="iso"))


def choices(req):
    return [(c.strategy_key, c.params) for c in [req, *req.compare]]


def label(key, params):
    s = create_strategy(key, params)
    return f"{s.name} ({'/'.join(str(v) for v in s.params.values())})"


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
        count = len(set(req.tickers))
        # Equal split gives each stock its own money, so every stock needs a slot
        positions = count if req.allocation == "equal" else req.max_positions or min(10, count)
        config = Config(
            max_positions=positions,
            risk_pct=req.risk_pct or 1.0,  # 1.0 never restricts the position size
            **req.model_dump(include={"initial_capital", "allocation", "stop_loss_pct",
                                      "take_profit_pct", "fee_pct", "slippage_pct"}))
        reports = compare(
            req.tickers, req.start.isoformat(), req.end.isoformat(), config, choices(req),
            allow_partial=req.allow_partial,
            progress=lambda done, total: job.update(progress={"done": done, "total": total}))
        types = {i["symbol"]: i["type"] for i in load_instruments()}
        labels = [label(*c) for c in choices(req)]
        metrics = [evaluate(r, types, config) for r in reports]

        summary = {name: json.loads(m["summary"]["Strategy"].to_json())
                   for name, m in zip(labels, metrics)}
        summary["Buy and Hold"] = json.loads(metrics[0]["summary"]["Buy and Hold"].to_json())

        curves = metrics[0]["curves"][["Buy and Hold Post Tax"]].rename(
            columns={"Buy and Hold Post Tax": "Buy and Hold"})
        for name, m in zip(labels, metrics):
            curves[name] = m["curves"]["Strategy Post Tax"]

        meta = {"start": req.start, "end": req.end, "tickers": len(reports[0].prices),
                "initial_capital": req.initial_capital,
                "allocation": "equal share per stock" if req.allocation == "equal" else "shared pool",
                "positions": positions,
                "risk": f"{req.risk_pct:.1%}" if req.risk_pct else "no limit",
                "stop": req.stop_loss_pct and f"{req.stop_loss_pct:.0%}",
                "target": req.take_profit_pct and f"{req.take_profit_pct:.0%}"}
        job["charts"] = [(r.prices, r.result.fills) for r in reports]
        job["statements"] = []
        for i, (name, r, m) in enumerate(zip(labels, reports, metrics)):
            table = m["summary"][["Strategy"]].copy()
            for j, other in enumerate(labels):
                if j != i:
                    table[other] = metrics[j]["summary"]["Strategy"]
            table["Buy and Hold"] = m["summary"]["Buy and Hold"]
            job["statements"].append(({**meta, "strategy": name}, {**m, "summary": table},
                                      r.result.fills, r.result.open_positions, r.warnings))
        job["result"] = {
            "strategies": labels,
            "summary": summary,
            "curves": records(curves.rename_axis("Date").reset_index()),
            "runs": [{"trade_stats": records(pandas.DataFrame([m["trade_stats"]]))[0],
                      "trades": records(m["lots"]),
                      "yearly_tax": records(m["yearly_tax"])} for m in metrics],
            "tickers": list(reports[0].prices),
            "warnings": reports[0].warnings,
        }
        job["status"] = "done"
    except ValueError as exc:      # bad input or missing data: safe to show
        job.update(status="failed", error=str(exc))
    except Exception:
        logging.exception("Backtest %s failed", job_id)
        job.update(status="failed", error="Unexpected server error")
