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

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-rule bg-card p-6">
      <h2 className="m-0 mb-4 flex items-center gap-3 border-0 p-0">
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent text-sm text-on-accent">{n}</span>
        {title}
      </h2>
      {children}
    </section>
  );
}

export default function Configure() {
  const { key } = useParams<{ key: string }>();
  const router = useRouter();
  const [strategy, setStrategy] = useState<Strategy>();
  const [all, setAll] = useState<Instrument[]>([]);
  const [selection, setSelection] = useState<Selection>({ basket: "NIFTY50", added: [], removed: [] });
  const [params, setParams] = useState<Record<string, string>>({});
  const [form, setForm] = useState({ start: iso(5), end: iso(0, -1), capital: "1000000",
    maxPositions: "", risk: "", stop: "8", target: "", allocation: "shared" });
  const [error, setError] = useState("");
  const [library, setLibrary] = useState<Strategy[]>([]);
  const [others, setOthers] = useState<{ key: string; params: Record<string, string> }[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([api<Strategy[]>("/strategies"), api<Instrument[]>("/instruments")]).then(([s, i]) => {
      const found = s.find((x) => x.key === key);
      if (!found) return setError("This strategy does not exist.");
      setStrategy(found);
      setLibrary(s);
      setAll(i);
      setParams(Object.fromEntries(found.params.map((p) => [p.name, String(p.default)])));
    }).catch((e) => setError(e.message));
  }, [key]);

  const tickers = resolve(all, selection);
  const equal = form.allocation === "equal";
  const slots = equal ? tickers.length : Number(form.maxPositions) || Math.min(10, tickers.length);
  // Largest purchase per stock at the start, mirroring the engine's sizing
  const slot = slots ? Number(form.capital) / slots : 0;
  const riskShare = form.risk && form.stop ? Number(form.risk) / Number(form.stop) : Infinity;
  const perStock = Math.min(slot, (equal ? slot : Number(form.capital)) * riskShare);
  const field = (name: keyof typeof form, label: string, type = "number", extra = {}) => (
    <label>{label}
      <input type={type} value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} {...extra} />
    </label>
  );
  const pct = (v: string) => (v.trim() === "" ? null : Number(v) / 100);

  const defaults = (s: Strategy) => Object.fromEntries(s.params.map((p) => [p.name, String(p.default)]));
  const numbers = (o: Record<string, string>) => {
    if (Object.values(o).some((v) => v === "")) throw new Error("Fill in every strategy setting.");
    return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Number(v)]));
  };
  const change = (i: number, next: { key: string; params: Record<string, string> }) =>
    setOthers(others.map((o, j) => (j === i ? next : o)));

  async function run() {
    setBusy(true);
    setError("");
    try {
      const { id } = await api<{ id: string }>("/backtests", {
        strategy_key: key,
        params: numbers(params),
        compare: others.map((o) => ({ strategy_key: o.key, params: numbers(o.params) })),
        tickers, start: form.start, end: form.end,
        allow_partial: selection.basket !== null,
        initial_capital: Number(form.capital), max_positions: equal || !form.maxPositions ? null : Number(form.maxPositions),
        allocation: form.allocation, risk_pct: pct(form.risk),
        stop_loss_pct: pct(form.stop), take_profit_pct: pct(form.target),
      });
      router.push(`/results/${id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  if (!strategy) return <p className={error ? "error" : "muted"}>{error || "Loading…"}</p>;
  const money = (v: number) => "₹" + Math.round(v).toLocaleString("en-IN");
  const summary: [string, string][] = [
    ["Strategy", strategy.name],
    ["Compared with", ["Buy and hold", ...others.map((o) => library.find((x) => x.key === o.key)!.name)].join(", ")],
    ["Stocks and ETFs", String(tickers.length)],
    ["Period", `${form.start} to ${form.end}`],
    ["Capital", money(Number(form.capital) || 0)],
    ["Most per stock", perStock > 0 ? money(perStock) : "n/a"],
    ["Stop / target", `${form.stop ? form.stop + "%" : "none"} / ${form.target ? form.target + "%" : "none"}`],
  ];

  return (
    <>
      <h1>{strategy.name}</h1>
      <p className="muted">{strategy.description}</p>
      <div className="mt-8 grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="flex flex-col gap-6">
          <Step n={1} title="Stocks and ETFs">
      <InstrumentPicker all={all} value={selection} onChange={setSelection} />
          </Step>
          <Step n={2} title="Strategy">
      <div className="grid">
        {strategy.params.map((p) => (
          <label key={p.name}>{p.label}
            <input type="number" min={p.min ?? undefined} max={p.max ?? undefined} value={params[p.name] ?? ""}
              onChange={(e) => setParams({ ...params, [p.name]: e.target.value })} />
          </label>
        ))}
      </div>
            <h3 className="mb-1 mt-6 font-medium">Compare with</h3>
      <p className="muted">Buy and hold is always included. Add up to two strategies, or the same one with other settings.</p>
      {others.map((o, i) => (
        <div key={i} className="grid" style={{ marginTop: 12, alignItems: "end" }}>
          <label>Strategy
            <select value={o.key} onChange={(e) => change(i, { key: e.target.value, params: defaults(library.find((s) => s.key === e.target.value)!) })}>
              {library.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
            </select>
          </label>
          {library.find((s) => s.key === o.key)!.params.map((p) => (
            <label key={p.name}>{p.label}
              <input type="number" min={p.min ?? undefined} max={p.max ?? undefined} value={o.params[p.name]}
                onChange={(e) => change(i, { ...o, params: { ...o.params, [p.name]: e.target.value } })} />
            </label>
          ))}
          <div><button onClick={() => setOthers(others.filter((_, j) => j !== i))}>Remove</button></div>
        </div>
      ))}
      {others.length < 2 && library.length > 0 && (
        <p style={{ marginTop: 12 }}><button onClick={() => {
          const next = library.find((s) => s.key !== key && !others.some((o) => o.key === s.key)) ?? library[0];
          setOthers([...others, { key: next.key, params: defaults(next) }]);
        }}>Add a strategy</button></p>
      )}
          </Step>
          <Step n={3} title="Date range">
      <div className="grid">
        {field("start", "Start date", "date", { min: iso(10, 2), max: form.end })}
        {field("end", "End date", "date", { min: form.start, max: iso(0) })}
      </div>
          </Step>
          <Step n={4} title="Capital and risk">
      <div className="grid">
        {field("capital", "Starting capital (₹)")}
        {field("maxPositions", "Maximum open positions", "number", {
          min: 1, disabled: equal,
          placeholder: equal ? `${tickers.length} (one per stock)` : `Auto: ${Math.min(10, tickers.length)}`,
          ...(equal ? { value: "" } : {}),
        })}
        {field("risk", "Risk per trade (%), blank for no limit")}
        {field("stop", "Stop-loss (%), blank for none")}
        {field("target", "Take-profit (%), blank for none")}
        <label>Capital split
          <select value={form.allocation} onChange={(e) => setForm({ ...form, allocation: e.target.value })}>
            <option value="shared">One shared pool</option>
            <option value="equal">Equal share per stock</option>
          </select>
        </label>
      </div>
          </Step>
        </div>

        <aside className="rounded-xl border border-rule bg-card p-6 lg:sticky lg:top-4">
          <h2 className="m-0 border-0 p-0">Summary</h2>
          <dl className="mt-3 text-sm">
            {summary.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 border-b border-rule py-2">
                <dt className="text-muted">{k}</dt>
                <dd className="text-right">{v}</dd>
              </div>
            ))}
          </dl>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary mt-4 w-full" onClick={run} disabled={busy || tickers.length === 0}>
            {busy ? "Starting…" : "Run backtest"}
          </button>
        </aside>
      </div>
    </>
  );
}
