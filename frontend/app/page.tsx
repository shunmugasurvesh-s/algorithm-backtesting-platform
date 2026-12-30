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
      <h2>Strategies</h2>
      {error && <p className="error">Could not reach the API ({error}). Check that it is running.</p>}
      {!list && !error && <p className="muted">Loading strategies…</p>}
      {list?.map((s) => (
        <Link key={s.key} href={`/configure/${s.key}`} className="row">
          <span><strong>{s.name}</strong><br /><span className="muted">{s.description}</span></span>
          <span className="muted">{s.category}</span>
        </Link>
      ))}
    </>
  );
}
