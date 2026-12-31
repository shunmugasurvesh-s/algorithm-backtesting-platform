"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, Strategy } from "@/lib/api";

export default function Library() {
  const [list, setList] = useState<Strategy[]>();
  const [error, setError] = useState("");
  useEffect(() => { api<Strategy[]>("/strategies").then(setList).catch((e) => setError(e.message)); }, []);

  return (
    <>
      <h1>Test a strategy on NSE history</h1>
      <p className="mt-2 text-muted">Pick a strategy, choose your stocks, and see the result after costs and tax.</p>
      {error && <p className="error">Could not reach the API ({error}). Check that it is running.</p>}
      {!list && !error && <p className="mt-8 text-muted">Loading strategies…</p>}
      <div className="mt-8 grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
        {list?.map((s) => (
          <Link key={s.key} href={`/configure/${s.key}`}
            className="group flex flex-col rounded-xl border border-rule bg-card p-6 transition hover:border-accent hover:shadow-lg">
            <span className="self-start rounded-full bg-accent/10 px-3 py-1 text-xs font-medium text-accent">{s.category}</span>
            <span className="mt-4 text-lg font-semibold">{s.name}</span>
            <span className="mt-2 flex-1 text-sm text-muted">{s.description}</span>
            <span className="mt-4 border-t border-rule pt-3 text-xs text-muted">
              Defaults: {s.params.map((p) => `${p.label.replace(" (candles)", "")} ${p.default}`).join(" · ")}
            </span>
            <span className="mt-3 text-sm font-medium text-accent">Configure →</span>
          </Link>
        ))}
      </div>
    </>
  );
}
