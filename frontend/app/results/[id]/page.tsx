"use client";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { EquityChart, PriceChart, Row } from "@/components/Charts";
import { api, BASE } from "@/lib/api";

type Result = { strategy: string; summary: Record<string, Row>; trade_stats: Row; curves: Row[];
  trades: Row[]; yearly_tax: Row[]; tickers: string[]; warnings: string[] };
type Job = { status: string; error: string | null; result: Result | null; progress: { done: number; total: number } | null };

const rupees = (v: number) => "₹" + Math.round(v).toLocaleString("en-IN");
const percent = (v: number) => v.toFixed(2) + "%";
const plain = (v: number) => v.toFixed(2);
const date = (v: string) => v.slice(0, 10);
const show = (v: any, f: (x: any) => string) => (v == null ? "n/a" : f(v));

const METRICS: [string, string, (v: number) => string][] = [
  ["Post Tax Final Value", "Final value after tax", rupees], ["Pre Tax Final Value", "Final value before tax", rupees],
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

function Signals({ id, result }: { id: string; result: Result }) {
  const [ticker, setTicker] = useState(result.tickers[0]);
  const [chart, setChart] = useState<{ ticker: string; candles: Row[]; markers: Row[] }>();
  const [error, setError] = useState("");
  const [page, setPage] = useState(0);
  useEffect(() => {
    let stale = false;
    setError("");
    api<{ candles: Row[]; markers: Row[] }>(`/backtests/${id}/chart/${encodeURIComponent(ticker)}`)
      .then((c) => { if (!stale) setChart({ ticker, ...c }); })
      .catch((e) => { if (!stale) setError(e.message); });
    return () => { stale = true; };
  }, [id, ticker]);
  const trades = result.trades.filter((t) => t.Ticker === ticker);
  const pages = Math.max(1, Math.ceil(trades.length / 20));
  return (
    <>
      <h2>Signals and trades</h2>
      <select aria-label="Stock or ETF" value={ticker} onChange={(e) => { setTicker(e.target.value); setPage(0); }}>
        {result.tickers.map((t) => <option key={t}>{t}</option>)}
      </select>
      {error ? <p className="error">{error}</p> : chart?.ticker === ticker ?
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

  const r = job?.result;
  const stats = r?.trade_stats;
  return (
    <>
      <h1>Backtest results</h1>
      {(error || job?.error) && <p className="error">{error || job?.error}</p>}
      {!error && !r && job?.status !== "failed" && (
        <p className="muted">Running{job?.progress ? `: prices ready for ${job.progress.done} of ${job.progress.total}` : "…"}</p>
      )}
      {r && stats && (
        <>
          <p><a href={`${BASE}/backtests/${id}/report.pdf`}>Download statement (PDF)</a></p>
          {r.warnings.map((w) => <p key={w} className="muted">{w}</p>)}
          <Table head={["Performance", r.strategy, "Buy and hold"]}
            rows={METRICS.map(([key, label, f]) => [label, show(r.summary["Strategy"][key], f), show(r.summary["Buy and Hold"][key], f)])} />
          <p className="muted">Both are treated as sold on the last day. Buy and hold uses the same stocks.</p>

          <h2>Portfolio value</h2>
          <EquityChart curves={r.curves} lines={[["Strategy Pre Tax", "Strategy before tax", "#8fb8b5"],
            ["Strategy Post Tax", "Strategy after tax", "#0b6e69"], ["Buy and Hold Post Tax", "Buy and hold after tax", "#b7791f"]]} />

          <h2>Trade quality</h2>
          <Table head={["Measure", "Strategy"]} rows={([
            ["Closed trades", "Closed Trades", String], ["Win rate", "Win Rate %", percent], ["Profit factor", "Profit Factor", plain],
            ["Average win / average loss", "Avg Win / Avg Loss", plain], ["Best trade", "Best Trade", rupees],
            ["Worst trade", "Worst Trade", rupees], ["Longest losing streak", "Max Consecutive Losses", String],
          ] as [string, string, (v: any) => string][]).map(([label, key, f]) => [label, show(stats[key], f)])} />

          <h2>Tax by year</h2>
          <Table head={["Tax year", "Short-term gain", "Long-term gain", "Tax", "Loss carried forward"]}
            rows={r.yearly_tax.map((y) => [y["Tax Year"], rupees(y.STCG), rupees(y.LTCG), rupees(y.Tax), rupees(y["Loss Carried Forward"])])} />

          <Signals id={id} result={r} />
        </>
      )}
    </>
  );
}
