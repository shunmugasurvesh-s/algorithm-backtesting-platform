export const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Param = { name: string; label: string; type: string; default: number; min: number | null; max: number | null };
export type Strategy = { key: string; name: string; category: string; description: string; params: Param[] };
export type Instrument = { symbol: string; name: string; type: "EQUITY" | "ETF"; baskets: string[] };

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(BASE + path, body ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  } : { cache: "no-store" });
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(Array.isArray(detail) ? detail.map((d) => `${d.loc.at(-1)}: ${d.msg}`).join("; ") : detail);
  }
  return res.json();
}
