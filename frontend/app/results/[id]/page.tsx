"use client";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { EquityChart, PriceChart, Row } from "@/components/Charts";
import { api, BASE } from "@/lib/api";

type Run = { trade_stats: Row; trades: Row[]; yearly_tax: Row[] };
type Result = { strategies: string[]; summary: Record<string, Row>; curves: Row[]; runs: Run[]; tickers: string[]; warnings: string[] };
type Job = { status: string; error: string | null; result: Result | null; progress: { done: number; total: number } | null };

const rupees = (v: number) => "₹" + Math.round(v).toLocaleString("en-IN");
const percent = (v: number) => v.toFixed(2) + "%";
const plain = (v: number) => v.toFixed(2);
const date = (v: string) => v.slice(0, 10);
const show = (v: any, f: (x: any) => string) => (v == null ? "n/a" : f(v));

const METRICS: [string, string, (v: number) => string][] = [
  ["Post Tax Final Value", "Final value", rupees], ["Pre Tax Final Value", "Final value before tax", rupees],
  ["Post Tax CAGR %", "CAGR", percent], ["Post Tax Max Drawdown %", "Maximum drawdown", percent],
  ["Post Tax Sharpe", "Sharpe ratio", plain], ["Post Tax Sortino", "Sortino ratio", plain],
  ["Post Tax Calmar", "Calmar ratio", plain], ["Total Tax", "Total tax", rupees],
  ["Brokerage", "Brokerage", rupees], ["Slippage", "Slippage", rupees],
];

function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <div className="scroll"><table>
      <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} style={j ? undefined : { textAlign: "left", paddingLeft: 0 }}>{c}</td>)}</tr>)}</tbody>
    </table></div>
  );
}

const HEADLINES: [string, string, (v: number) => string][] = [
  ["Post Tax Final Value", "Final value after tax", rupees], ["Post Tax CAGR %", "CAGR", percent],
  ["Post Tax Max Drawdown %", "Maximum drawdown", percent], ["Post Tax Sharpe", "Sharpe ratio", plain],
];
const TABS = ["Signals and trades", "Trade quality", "Tax by year", "All metrics"];
const CARD = "rounded-xl border border-rule bg-card p-5";

function Signals({ id, run, result }: { id: string; run: number; result: Result }) {
  const [ticker, setTicker] = useState(result.tickers[0]);
  const [chart, setChart] = useState<{ ticker: string; run: number; candles: Row[]; markers: Row[] }>();
  const [error, setError] = useState("");
  const [page, setPage] = useState(0);
  useEffect(() => {
    let stale = false;
    setError("");
    api<{ candles: Row[]; markers: Row[] }>(`/backtests/${id}/chart/${encodeURIComponent(ticker)}?run=${run}`)
      .then((c) => { if (!stale) setChart({ ticker, run, ...c }); })
      .catch((e) => { if (!stale) setError(e.message); });
    return () => { stale = true; };
  }, [id, ticker, run]);
  const trades = result.runs[run].trades.filter((t) => t.Ticker === ticker);
  const pages = Math.max(1, Math.ceil(trades.length / 20));
  return (
    <>
      <select aria-label="Stock or ETF" value={ticker} onChange={(e) => { setTicker(e.target.value); setPage(0); }}>
        {result.tickers.map((t) => <option key={t}>{t}</option>)}
      </select>
      {error ? <p className="error">{error}</p> : chart?.ticker === ticker && chart.run === run ?
        <PriceChart candles={chart.candles} markers={chart.markers} trades={trades} /> : <p className="muted">Loading chart…</p>}
      <Table head={["Bought", "Sold", "Qty", "Buy price", "Sell price", "Days", "Net P&L", "Tax type", "Exit reason"]}
        rows={trades.slice(page * 20, page * 20 + 20).map((t) => [date(t["Entry Date"]), date(t["Exit Date"]), t.Qty,
          plain(t["Entry Price"]), plain(t["Exit Price"]), t["Holding Days"], rupees(t["Net PnL"]), t["Tax Category"], t.Reason.replace("_", " ")])} />
      {!trades.length && <p className="muted">No trades for {ticker}.</p>}
      {pages > 1 && (
        <p><button disabled={!page} onClick={() => setPage(page - 1)}>Previous</button> {page + 1} of {pages}{" "}
          <button disabled={page === pages - 1} onClick={() => setPage(page + 1)}>Next</button></p>
      )}
    </>
  );
}

export default function Results() {
  const { id } = useParams<{ id: string }>();
  const [job, setJob] = useState<Job>();
  const [error, setError] = useState("");
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const poll = async () => {
      try {
        const next = await api<Job>(`/backtests/${id}`);
        if (stopped) return;
        setJob(next);
        if (next.status === "queued" || next.status === "running") timer = setTimeout(poll, 1500);
      } catch (e) { setError((e as Error).message); }
    };
    poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [id]);

  const [run, setRun] = useState(0);
  const [tab, setTab] = useState(0);
  const r = job?.result;
  const columns = r ? [...r.strategies, "Buy and Hold"] : [];
  const stats = r?.runs[run].trade_stats;
  return (
    <>
      <h1>Backtest results</h1>
      {(error || job?.error) && <p className="error">{error || job?.error}</p>}
      {!error && !r && job?.status !== "failed" && (
        <p className="muted">Running{job?.progress ? `: prices ready for ${job.progress.done} of ${job.progress.total}` : "…"}</p>
      )}
      {r && stats && (
        <>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Strategy">
              {r.strategies.map((name, i) => (
                <button key={name} onClick={() => setRun(i)} aria-pressed={i === run}
                  className={i === run ? "border-accent bg-accent/10 font-medium" : "text-muted"}>{name}</button>
              ))}
            </div>
            <a href={`${BASE}/backtests/${id}/report.pdf?run=${run}`}
              className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-on-accent no-underline">Download PDF</a>
          </div>
          {r.warnings.length > 0 && (
            <details className="mt-3 text-sm text-muted">
              <summary>{r.warnings.length} data warning{r.warnings.length > 1 ? "s" : ""}</summary>
              {r.warnings.map((w) => <p key={w}>{w}</p>)}
            </details>
          )}

          <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {HEADLINES.map(([key, label, f]) => (
              <div key={key} className={CARD}>
                <p className="text-sm text-muted">{label}</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums">{show(r.summary[r.strategies[run]][key], f)}</p>
                <p className="mt-1 text-sm text-muted">Buy and hold {show(r.summary["Buy and Hold"][key], f)}</p>
              </div>
            ))}
          </div>

          <section className={`${CARD} mt-5`}>
            <p className="font-semibold">Portfolio value after tax</p>
            <EquityChart curves={r.curves} lines={columns.map((c, i): [string, string, string] =>
              [c, c, c === "Buy and Hold" ? "#d08a1e" : ["#12a58a", "#4c7ef3", "#9b6ee8"][i]])} />
          </section>

          <section className={`${CARD} mt-5`}>
            <div className="mb-4 flex gap-1 overflow-x-auto border-b border-rule" role="tablist">
              {TABS.map((name, i) => (
                <button key={name} role="tab" aria-selected={tab === i} onClick={() => setTab(i)}
                  className={`whitespace-nowrap rounded-none border-0 border-b-2 bg-transparent ${tab === i ? "border-accent font-medium" : "border-transparent text-muted"}`}>
                  {name}
                </button>
              ))}
            </div>
            {tab === 0 && <Signals key={run} id={id} run={run} result={r} />}
            {tab === 1 && <Table head={["Measure", r.strategies[run]]} rows={([
              ["Closed trades", "Closed Trades", String], ["Win rate", "Win Rate %", percent], ["Profit factor", "Profit Factor", plain],
              ["Average win / average loss", "Avg Win / Avg Loss", plain], ["Best trade", "Best Trade", rupees],
              ["Worst trade", "Worst Trade", rupees], ["Longest losing streak", "Max Consecutive Losses", String],
            ] as [string, string, (v: any) => string][]).map(([label, key, f]) => [label, show(stats[key], f)])} />}
            {tab === 2 && <Table head={["Tax year", "Short-term gain", "Long-term gain", "Tax", "Loss carried forward"]}
              rows={r.runs[run].yearly_tax.map((y) => [y["Tax Year"], rupees(y.STCG), rupees(y.LTCG), rupees(y.Tax), rupees(y["Loss Carried Forward"])])} />}
            {tab === 3 && <Table head={["After tax", ...columns]}
              rows={METRICS.map(([key, label, f]) => [label, ...columns.map((c) => show(r.summary[c][key], f))])} />}
          </section>
          <p className="muted mt-3">All results are treated as sold on the last day. Buy and hold uses the same stocks.</p>
        </>
      )}
    </>
  );
}
