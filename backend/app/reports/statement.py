"""Bank-statement style PDF. Uses "Rs." because built-in fonts lack the rupee sign."""
import io
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

STYLES = getSampleStyleSheet()
INK = colors.HexColor("#14213d")


def money(v):
    return "n/a" if pd.isna(v) else f"Rs. {v:,.2f}"


def number(v):
    return "n/a" if v is None or pd.isna(v) else f"{v:,.2f}"


def table(rows, widths, size=8):
    t = LongTable(rows, colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), size),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, 0), 1, INK),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.lightgrey),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]))
    return t


def footer(canvas, doc):
    canvas.setFont("Helvetica", 7)
    canvas.drawString(12 * mm, 8 * mm, "Simulated backtest. Not investment or tax advice.")
    canvas.drawRightString(A4[0] - 12 * mm, 8 * mm, f"Page {doc.page}")


def build_statement(meta, metrics, fills, open_positions, warnings) -> bytes:
    lots, summary = metrics["lots"], metrics["summary"]
    initial = meta["initial_capital"]
    tax = summary.loc["Total Tax", "Strategy"]
    gains = lots.loc[lots["Gross PnL"] > 0, "Gross PnL"].sum()
    losses = lots.loc[lots["Gross PnL"] <= 0, "Gross PnL"].sum()
    fees = lots["Fees"].sum()
    open_value = (open_positions["Qty"] * open_positions["Last Close"]).sum()

    story = []

    def section(title, content):
        story.extend([Paragraph(title, STYLES["Heading2"]), content])

    story.append(Paragraph("Backtest statement", STYLES["Title"]))
    now = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %H:%M IST")
    section("Details", table([
        ["Item", "Value"],
        ["Generated", now],
        ["Strategy", meta["strategy"]],
        ["Period", f"{meta['start']} to {meta['end']}"],
        ["Stocks and ETFs", str(meta["tickers"])],
        ["Currency and tax", "INR, Indian capital gains (2026-27 rates)"],
        ["Capital split", meta["allocation"]],
        ["Maximum open positions", str(meta["positions"])],
        ["Risk limit per trade", meta["risk"]],
        ["Stop-loss / take-profit", f"{meta['stop'] or 'none'} / {meta['target'] or 'none'}"],
    ], [60, 125]))

    section("Account summary", table([
        ["Entry", "Amount"],
        ["Opening balance", money(initial)],
        ["Gross realised gains", money(gains)],
        ["Gross realised losses", money(losses)],
        ["Brokerage and fees", money(-fees)],
        ["Capital gains tax", money(-tax)],
        ["Closing balance after tax", money(initial + gains + losses - fees - tax)],
        ["Of which sold on the last day (positions still open)", money(open_value)],
    ], [120, 65]))
    story.append(Paragraph("Slippage is already included in the execution prices.", STYLES["Italic"]))

    names = [meta["strategy"] if c == "Strategy" else c for c in summary.columns]
    head = ParagraphStyle("head", parent=STYLES["Normal"], fontName="Helvetica-Bold",
                          fontSize=8, leading=9, alignment=2)
    rows = [["Measure", *[Paragraph(n, head) for n in names]]]
    for label, key, fmt in [
            ("Final value after tax", "Post Tax Final Value", money),
            ("CAGR %", "Post Tax CAGR %", number),
            ("Maximum drawdown %", "Post Tax Max Drawdown %", number),
            ("Sharpe ratio", "Post Tax Sharpe", number),
            ("Sortino ratio", "Post Tax Sortino", number),
            ("Total tax", "Total Tax", money)]:
        rows.append([label, *[fmt(summary.loc[key, c]) for c in summary.columns]])
    section("Performance", table(rows, [45] + [140 / len(names)] * len(names)))
    story.append(Paragraph(
        "<b>About buy and hold:</b> the starting capital is split equally across the selected "
        "stocks and ETFs, each bought at its first opening price in the period, held to the "
        "last day, then sold and taxed, with the same fees and slippage as the strategy. A "
        "later listing's share stays in cash until it lists. It is not the Nifty index, and "
        "the strategy's stop-loss, take-profit and position limits do not apply to it, so the "
        "two may have very different amounts invested.", STYLES["Normal"]))

    rows = [["Ticker", "Closed trades", "Win rate %", "Net P&L before tax"]]
    for ticker, g in lots.groupby("Ticker"):
        rows.append([ticker, len(g), number((g["Net PnL"] > 0).mean() * 100), money(g["Net PnL"].sum())])
    section("Results by stock", table(rows, [55, 35, 35, 60]))

    rows = [["Tax year", "Short-term", "Long-term", "Tax", "Loss carried forward"]]
    for _, y in metrics["yearly_tax"].iterrows():
        rows.append([y["Tax Year"], money(y["STCG"]), money(y["LTCG"]), money(y["Tax"]),
                     money(y["Loss Carried Forward"])])
    section("Tax by year", table(rows, [25, 42, 40, 35, 43]))

    # Ledger: every fill, plus the final sale of open positions
    forced = lots[lots["Reason"] == "liquidation"]
    events = [(f["Date"], f["Ticker"], f["Side"], f["Qty"], f["Price"]) for _, f in fills.iterrows()]
    events += [(x["Exit Date"], x["Ticker"], "SELL", x["Qty"], x["Exit Price"]) for _, x in forced.iterrows()]
    closed = {(x["Ticker"], x["Exit Date"]): x for _, x in lots.iterrows()}

    rows = [["Date", "Ticker", "Signal", "Qty", "Price", "Gross value", "Days", "Tax type", "Net P&L"]]
    for date, ticker, side, qty, price in sorted(events, key=lambda e: e[0]):
        lot = closed.get((ticker, date)) if side == "SELL" else None
        rows.append([date.strftime("%d-%m-%Y"), ticker, side, int(qty), number(price), number(qty * price),
                     "" if lot is None else int(lot["Holding Days"]),
                     "" if lot is None else lot["Tax Category"],
                     "" if lot is None else number(lot["Net PnL"])])
    section("Trade ledger", table(rows, [19, 26, 12, 14, 21, 25, 11, 15, 23], size=7))
    story.append(Paragraph(
        "Amounts are in rupees. Tax is netted across each year, so it is shown by year "
        "rather than per trade.", STYLES["Italic"]))

    notes = ["Today's tax rates are applied to all years.",
             "Index baskets use current members, which can flatter past results."] + warnings
    story.append(Spacer(1, 6 * mm))
    story.extend(Paragraph(n, STYLES["Normal"]) for n in notes)

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=14 * mm, title="Backtest statement")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
