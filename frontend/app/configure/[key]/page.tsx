"use client";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import InstrumentPicker, { resolve, Selection } from "@/components/InstrumentPicker";
import { api, Instrument, Strategy } from "@/lib/api";

const iso = (yearsAgo: number, days = 0) => {
  const d = new Date();
  d.setFullYear(d.getFullYear() - yearsAgo);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
};

export default function Configure() {
  const { key } = useParams<{ key: string }>();
  const router = useRouter();
  const [strategy, setStrategy] = useState<Strategy>();
  const [all, setAll] = useState<Instrument[]>([]);
  const [selection, setSelection] = useState<Selection>({ basket: "NIFTY50", added: [], removed: [] });
  const [params, setParams] = useState<Record<string, string>>({});
  const [form, setForm] = useState({ start: iso(5), end: iso(0, -1), capital: "1000000",
    maxPositions: "10", risk: "2", stop: "8", target: "", allocation: "shared" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([api<Strategy[]>("/strategies"), api<Instrument[]>("/instruments")]).then(([s, i]) => {
      const found = s.find((x) => x.key === key);
      if (!found) return setError("This strategy does not exist.");
      setStrategy(found);
      setAll(i);
      setParams(Object.fromEntries(found.params.map((p) => [p.name, String(p.default)])));
    }).catch((e) => setError(e.message));
  }, [key]);

  const tickers = resolve(all, selection);
  const field = (name: keyof typeof form, label: string, type = "number", extra = {}) => (
    <label>{label}
      <input type={type} value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} {...extra} />
    </label>
  );
  const pct = (v: string) => (v.trim() === "" ? null : Number(v) / 100);

  async function run() {
    setBusy(true);
    setError("");
    try {
      if (Object.values(params).some((v) => v === "")) throw new Error("Fill in every strategy setting.");
      const { id } = await api<{ id: string }>("/backtests", {
        strategy_key: key,
        params: Object.fromEntries(Object.entries(params).map(([k, v]) => [k, Number(v)])),
        tickers, start: form.start, end: form.end,
        allow_partial: selection.basket !== null,
        initial_capital: Number(form.capital), max_positions: Number(form.maxPositions),
        allocation: form.allocation, risk_pct: Number(form.risk) / 100,
        stop_loss_pct: pct(form.stop), take_profit_pct: pct(form.target),
      });
      router.push(`/results/${id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  if (!strategy) return <p className={error ? "error" : "muted"}>{error || "Loading…"}</p>;
  return (
    <>
      <h1>{strategy.name}</h1>
      <p className="muted">{strategy.description}</p>
      <h2>Stocks and ETFs</h2>
      <InstrumentPicker all={all} value={selection} onChange={setSelection} />
      <h2>Strategy settings</h2>
      <div className="grid">
        {strategy.params.map((p) => (
          <label key={p.name}>{p.label}
            <input type="number" min={p.min ?? undefined} max={p.max ?? undefined} value={params[p.name] ?? ""}
              onChange={(e) => setParams({ ...params, [p.name]: e.target.value })} />
          </label>
        ))}
      </div>
      <h2>Date range</h2>
      <div className="grid">
        {field("start", "Start date", "date", { min: iso(10, 2), max: form.end })}
        {field("end", "End date", "date", { min: form.start, max: iso(0) })}
      </div>
      <h2>Capital and risk</h2>
      <div className="grid">
        {field("capital", "Starting capital (₹)")}
        {field("maxPositions", "Maximum open positions")}
        {field("risk", "Risk per trade (%)")}
        {field("stop", "Stop-loss (%), blank for none")}
        {field("target", "Take-profit (%), blank for none")}
        <label>Capital split
          <select value={form.allocation} onChange={(e) => setForm({ ...form, allocation: e.target.value })}>
            <option value="shared">One shared pool</option>
            <option value="equal">Equal share per stock</option>
          </select>
        </label>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" onClick={run} disabled={busy || tickers.length === 0}>
        {busy ? "Starting…" : "Run backtest"}
      </button>
    </>
  );
}
