# Chartovix Scalper — Forex Scalping System

An automated forex scalping system built to the published Chartovix spec
(chartovix.com): **profit scalping on M5**, **New-York-session optimization**,
**5+ currency pairs**, **daily loss limits**, **per-trade risk management**,
**automated drawdown protection**, **MetaTrader 5 integration** and a
**real-time web dashboard**.

> The Chartovix site markets the bot but does not publish its algorithm, so the
> strategy below is a transparent, fully configurable implementation of the
> behaviour it advertises. All results shown in the dashboard come from a
> deterministic simulated feed — they demonstrate the system, they are not live
> performance. Nothing here is financial advice.

---

## Quick start

```bash
python3 app.py            # paper mode, http://localhost:8000
python3 app.py --mt5      # also connect a local MetaTrader 5 terminal (Windows)
```

No pip installs required — the whole system is Python standard library.

Live trading (optional, Windows only):

```bash
python3 mt5_agent.py            # dry run — logs signals + would-be orders
python3 mt5_agent.py --live     # places real orders (demo account first!)
```

## What it trades

| Item | Setting |
|---|---|
| Timeframe | M5 (closed bars) |
| Pairs | XAUUSD, EURUSD, GBPUSD, USDJPY, GBPJPY |
| Session | New York 12:00–20:00 UTC (configurable: `asian`, `london`, `ny`, `london_ny`, `all`) |
| Entry trigger | EMA(9) crosses EMA(21) |
| Confirmation | RSI(14) — longs 50–70, shorts 45–50 |
| Volatility filter | ATR(14) inside 0.25×–3× reference |
| News-spike guard | bar range < 3 × ATR |
| Spread filter | per-symbol maximum spread |
| Stop-loss | 1.5 × ATR (floored per symbol) |
| Take-profit | 1.0 × stop distance (configurable RR) |
| Time stop | 60 bars |
| Execution | signal on bar close → entry at next bar open |

## Risk manager

* Position size = `(equity × risk%) / (stop distance × USD-per-unit)`, floor `0.01` lot
* **Daily loss limit** — 2% of the day's starting equity flattens positions and halts entries until the next UTC day
* **Max drawdown** — 5% from peak equity trips the kill switch and flattens everything
* Max 8 trades/day, max 3 open positions, 5-bar cooldown after a losing trade
* Session-end and weekend flatten

## Dashboard

`http://localhost:8000` (or the Vercel URL) shows equity, today's P&L, win
rate, profit factor, drawdown, open positions, recent trades, live signals
with their reasoning, a market watch table with sparklines, a backtest
runner and the full strategy settings panel.

## API

| Endpoint | Description |
|---|---|
| `GET /api/status` | mode (paper/MT5), version, symbols, sessions, settings |
| `GET /api/market` | live tick, spread, RSI/ATR/EMAs, current signal, sparkline |
| `GET /api/live` | equity, stats, open positions, recent trades, daily P&L |
| `GET /api/backtest?days=30` | full backtest: stats, equity curve, trades |
| `GET\|POST /api/settings` | read defaults / validate + apply settings |

## Deploy on Vercel

The repo is zero-config Vercel-ready:

* `public/index.html` — static dashboard (served at `/`)
* `api/*.py` — serverless functions (`/api/status`, `/api/market`, `/api/live`, `/api/backtest`, `/api/settings`)
* `scalper/` — shared engine package imported by both the functions and `app.py`
* `vercel.json` — static output + Python functions

## Files

| File | Purpose |
|---|---|
| `app.py` | local server + dashboard |
| `scalper/market.py` | deterministic seeded M5 market simulator (no API keys) |
| `scalper/indicators.py` | EMA / RSI / ATR |
| `scalper/strategy.py` | signal logic + session/spread/volatility filters |
| `scalper/engine.py` | backtest, live state, position sizing, risk manager |
| `scalper/mt5_bridge.py` | optional MetaTrader 5 connector |
| `scalper/api.py` | shared request dispatcher |
| `mt5_agent.py` | MT5 live/dry-run agent |
| `api/` | Vercel serverless functions |
| `public/index.html` | dashboard |

## Notes on the simulated feed

`scalper/market.py` generates the M5 series as a **pure function of
(symbol, bar timestamp)** — daily trend anchors, sinusoidal intraday pullbacks
and autocorrelated momentum, with a session volatility profile. Because it is
deterministic, the local server, every Vercel instance and every backtest see
the same market, so the dashboard is always self-consistent. Point
`scalper/market.py` at a real feed (or the MT5 bridge) for live data.
