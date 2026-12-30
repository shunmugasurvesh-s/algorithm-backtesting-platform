"use client";
import MiniSearch from "minisearch";
import { useMemo, useState } from "react";
import { Instrument } from "@/lib/api";

export type Selection = { basket: string | null; added: string[]; removed: string[] };
export const BASKETS: Record<string, string> = { NIFTY50: "Nifty 50", NIFTY500: "Nifty 500" };

export function resolve(all: Instrument[], s: Selection): string[] {
  const base = all.filter((i) => s.basket && i.baskets.includes(s.basket)).map((i) => i.symbol);
  return [...new Set([...base, ...s.added])].filter((t) => !s.removed.includes(t));
}

export default function InstrumentPicker({ all, value, onChange }:
  { all: Instrument[]; value: Selection; onChange: (s: Selection) => void }) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const index = useMemo(() => {
    const ms = new MiniSearch<Instrument>({ idField: "symbol", fields: ["symbol", "name"] });
    ms.addAll(all);
    return ms;
  }, [all]);
  const bySymbol = useMemo(() => new Map(all.map((i) => [i.symbol, i])), [all]);
  const selected = resolve(all, value);

  // Exact symbol first, then MiniSearch's prefix and typo-tolerant ranking
  const q = query.trim();
  const exact = q.toUpperCase();
  const hits = q ? [...new Set([
    ...(bySymbol.has(exact) ? [exact] : []),
    ...index.search(q, { prefix: true, fuzzy: 0.2, boost: { symbol: 3 }, combineWith: "AND" }).map((r) => r.id as string),
  ])].filter((t) => !selected.includes(t)).slice(0, 8) : [];

  const add = (t: string) => {
    onChange({ ...value, added: [...value.added, t], removed: value.removed.filter((x) => x !== t) });
    setQuery("");
  };
  const remove = (t: string) =>
    onChange({ ...value, added: value.added.filter((x) => x !== t), removed: [...value.removed, t] });

  return (
    <>
      <div className="chips">
        {value.basket ? (
          <>
            <button onClick={() => setOpen(!open)} aria-expanded={open}>{BASKETS[value.basket]} ({selected.length} selected)</button>
            <button onClick={() => onChange({ basket: null, added: [], removed: [] })} aria-label="Remove basket">×</button>
          </>
        ) : Object.entries(BASKETS).map(([key, label]) => (
          <button key={key} onClick={() => onChange({ ...value, basket: key, removed: [] })}>Add {label}</button>
        ))}
        {value.basket === "NIFTY50" && <button onClick={() => onChange({ ...value, basket: "NIFTY500", removed: [] })}>Use Nifty 500</button>}
      </div>
      {value.basket && <p className="muted">Baskets use today’s index members, which can flatter past returns.</p>}
      <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Add a stock or ETF" aria-label="Search stocks and ETFs" />
      {hits.map((t) => (
        <div key={t} className="row">
          <span><strong>{t}</strong> <span className="muted">{bySymbol.get(t)!.name} ({bySymbol.get(t)!.type === "ETF" ? "ETF" : "EQ"})</span></span>
          <button onClick={() => add(t)}>Add</button>
        </div>
      ))}
      <div className="chips">
        {(open || !value.basket) && selected.map((t) => (
          <button key={t} onClick={() => remove(t)} aria-label={`Remove ${t}`}>{t} ×</button>
        ))}
      </div>
    </>
  );
}
