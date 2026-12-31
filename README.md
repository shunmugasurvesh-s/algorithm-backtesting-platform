# Strategy Backtesting Platform

Test trading strategies on NSE stocks and equity ETFs, with trading costs and Indian capital gains tax included, and compare them against buy and hold.

> This is a simulation for learning and research. It is not investment or tax advice.

## Screenshots

### Results: two strategies against buy and hold

![Headline cards and equity chart comparing RSI, SMA and buy and hold](docs/screenshots/results.png)

In this Nifty 50 run, both strategies trailed buy and hold after costs and tax.

### Price chart with trade signals

![ADANIENT price chart with buy and sell arrows, RSI and trade table](docs/screenshots/signals.png)

### Strategy library and configuration

![Strategy library](docs/screenshots/library.png)

![Configuration screen with summary panel](docs/screenshots/configure.png)

### PDF statement

![Performance comparison from the PDF statement](docs/screenshots/statement.png)

## Features

- **Strategies:** SMA Crossover and RSI Mean Reversion, both with adjustable parameters
- **Comparison:** up to three strategy setups side by side, always against buy and hold
- **Stock selection:** Nifty 50 (default), Nifty 500, or individual stocks and equity ETFs with typo-tolerant search
- **Risk settings:** position limit, optional risk limit per trade, stop-loss, take-profit, shared or equal capital split
- **Results:** CAGR, maximum drawdown, Sharpe, Sortino, Calmar, win rate, profit factor, yearly tax, equity curves and price charts with buy/sell markers
- **PDF statement:** account summary, performance, per-stock results, yearly tax and trade ledger
- **Light and dark themes**

## Tech stack

| Layer | Tools |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS, MiniSearch, Lightweight Charts |
| Backend | Python, FastAPI, pandas, NumPy, ReportLab |
| Data | NSE instrument lists, Yahoo Finance via `yfinance`, Parquet files |

## Getting started

You need Python 3.10 or later, Node.js 20 or later, and an internet connection.

### Backend

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cd backend/app
uvicorn api.main:app --reload
```

The API runs at `http://localhost:8000`, with interactive documentation at `/docs`.

### Frontend

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`.

The first run of a basket downloads its price history, which takes longer than later runs. Nifty 500 takes the longest.

## Configuration

| Variable | Used by | Default |
|---|---|---|
| `DATA_DIR` | Backend: instrument list and price cache | `backend/app/data` |
| `CORS_ORIGINS` | Backend: allowed frontend addresses, comma separated | `http://localhost:3000` |
| `NEXT_PUBLIC_API_URL` | Frontend: API address | `http://localhost:8000` |

The instrument list is built on first use. To refresh it, run this from `backend/app`:

```bash
python -c "from ingestion import build_instruments; build_instruments()"
```

To correct the ETF filter, create `etf_overrides.json` in the data folder:

```json
{ "include": [], "exclude": ["SYMBOL"] }
```

## Project structure

```
backend/app/
  api/          FastAPI endpoints and background jobs
  backtest/     Simulation engine
  ingestion/    Instrument lists, price download and storage
  metrics/      Performance metrics and buy-and-hold baseline
  reports/      PDF statement
  strategies/   Strategy base class, registry and strategies
  tax/          Capital gains tax
  scripts/      Manual result checks on real prices
  tests/        Offline tests
  service.py    Connects data, strategies, engine and tax
frontend/
  app/          Pages
  components/   Search picker, charts, theme toggle
  lib/          API client
```

## API

| Endpoint | Purpose |
|---|---|
| `GET /strategies` | Strategies and their parameters |
| `GET /instruments` | Supported stocks and ETFs |
| `POST /backtests` | Start a backtest, returns an `id` |
| `GET /backtests/{id}` | Status, progress and results |
| `GET /backtests/{id}/chart/{ticker}?run=0` | Candles, indicators and markers |
| `GET /backtests/{id}/report.pdf?run=0` | PDF statement |

`run` selects the strategy in a comparison, starting at 0.

## How the backtest works

- Signals are read at a candle's close and filled at the next candle's open.
- Trades are long-only, in whole shares, with one open position per stock.
- Brokerage and fees default to 0.1% per side, and slippage to 0.05%.
- If one candle reaches both stop-loss and take-profit, the stop is assumed to come first.
- When there are more buy signals than free slots, stocks listed first win.
- **Buy and hold** splits capital equally across the selected stocks, buys each at its first open and sells on the last day. It is not the Nifty index.
- For comparison, open positions are treated as sold on the last day.

### Tax

| Holding period | Rate (plus 4% cess) |
|---|---|
| 12 months or less | 20% |
| More than 12 months | 12.5% on gains above ₹1.25 lakh a year |

Short-term losses offset short-term or long-term gains. Long-term losses offset only long-term gains. Unused losses carry forward for eight tax years.

## Adding a strategy

1. Create a file in `strategies/` with a class that extends `Strategy`.
2. Define its metadata, parameters, `warmup_bars`, `compute_indicators` and `compute_signals`.
3. Add the `@register` decorator and import the module in `strategies/__init__.py`.

The strategy then appears in the UI. A new indicator drawn on the price chart needs a column prefix that `components/Charts.tsx` recognises (`sma_` or `rsi_`).

## Testing

The tests run offline with generated prices and never touch your data folder.

```bash
pip install -r requirements-dev.txt
cd backend/app
python -m pytest tests
```

Two further scripts check results independently on real prices. They need internet access or cached data.

```bash
python -m scripts.verify_trades   # SMA trade dates for NIFTYBEES
python -m scripts.reconcile       # final value and tax for TCS
```

## Known limitations

- Index baskets use **today's members**, which can flatter past results.
- Current tax rates are applied to all past years, and the rules have not been reviewed by a tax professional.
- Intraday (speculative) taxation is not handled.
- Tax reduces the reported value but not the capital used for later trades.
- Yahoo Finance data can have missing or wrong rows. Dividends are built into adjusted prices.
- Stocks that are no longer listed cannot be tested.
- Backtest results are held in memory and lost on restart. Run a single server process.
- There is no login or rate limiting, so it is not ready for public deployment.
- `yfinance` is unofficial. Check Yahoo's and NSE's terms before using their data in a public product.
