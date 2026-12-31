"use client";
import { CandlestickSeries, createChart, createSeriesMarkers, IChartApi, LineSeries } from "lightweight-charts";
import { useEffect, useRef, useState } from "react";

export type Row = Record<string, any>;
const day = (v: string) => v.slice(0, 10);
const points = (rows: Row[], key: string) =>
  rows.filter((r) => r[key] != null).map((r) => ({ time: day(r.Date), value: r[key] as number }));

function useChart(draw: (chart: IChartApi) => void, deps: unknown[]) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const chart = createChart(ref.current!, { autoSize: true });
    const paint = () => {
      const css = getComputedStyle(document.documentElement);
      const color = (name: string) => css.getPropertyValue(name).trim();
      chart.applyOptions({
        layout: { background: { color: color("--card") }, textColor: color("--muted") },
        grid: { vertLines: { color: color("--rule") }, horzLines: { color: color("--rule") } },
        rightPriceScale: { borderColor: color("--rule") },
        timeScale: { borderColor: color("--rule") },
      });
    };
    paint();
    // Repaint when the theme toggle changes data-theme
    const watcher = new MutationObserver(paint);
    watcher.observe(document.documentElement, { attributeFilter: ["data-theme"] });
    draw(chart);
    chart.timeScale().fitContent();
    return () => { watcher.disconnect(); chart.remove(); };
  }, deps);
  return ref;
}

export function EquityChart({ curves, lines }: { curves: Row[]; lines: [string, string, string][] }) {
  const ref = useChart((chart) => lines.forEach(([key, , color]) =>
    chart.addSeries(LineSeries, { color, lineWidth: 2 }).setData(points(curves, key))), [curves]);
  return (
    <>
      <p className="muted">{lines.map(([key, label, color]) => <span key={key} style={{ color, marginRight: 16 }}>{label}</span>)}</p>
      <div ref={ref} className="chart" />
    </>
  );
}

export function PriceChart({ candles, markers, trades }: { candles: Row[]; markers: Row[]; trades: Row[] }) {
  const [hover, setHover] = useState("");
  const smas = Object.keys(candles[0] ?? {}).filter((k) => k.startsWith("sma_"));
  const rsi = Object.keys(candles[0] ?? {}).filter((k) => k.startsWith("rsi_"));
  const ref = useChart((chart) => {
    const series = chart.addSeries(CandlestickSeries);
    series.setData(candles.map((c) => ({ time: day(c.Date), open: c.Open, high: c.High, low: c.Low, close: c.Close })));
    smas.forEach((key, i) => chart.addSeries(LineSeries, { color: i ? "#b7791f" : "#2b59c3", lineWidth: 1 }).setData(points(candles, key)));
    // RSI has its own 0-100 scale, so it goes in a second pane
    rsi.forEach((key) => chart.addSeries(LineSeries, { color: "#6b46c1", lineWidth: 1 }, 1).setData(points(candles, key)));
    createSeriesMarkers(series, markers.map((m) => {
      const buy = m.Side === "BUY";
      return { time: day(m.Date), position: buy ? "belowBar" as const : "aboveBar" as const,
        shape: buy ? "arrowUp" as const : "arrowDown" as const, color: buy ? "#0b7a3b" : "#c62828" };
    }));
    chart.subscribeCrosshairMove((e) => setHover(markers.filter((m) => day(m.Date) === e.time).map((m) => {
      const t = m.Side === "SELL" && trades.find((x) => day(x["Exit Date"]) === e.time);
      return `${m.Side} ${m.Qty} at ₹${m.Price.toFixed(2)}${t ? `, net P&L ₹${Math.round(t["Net PnL"]).toLocaleString("en-IN")}` : ""}`;
    }).join("; ")));
  }, [candles, markers]);
  return (
    <>
      <p className="muted">{[...smas, ...rsi].join(", ").replace(/sma_/g, "SMA ").replace(/rsi_/g, "RSI ")}. {hover || "Point at an arrow to see the trade."}</p>
      <div ref={ref} className="chart" />
    </>
  );
}
