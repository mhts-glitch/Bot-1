# Bot-1 · Live Markets + Headway

A lightweight bot with **real market data** and a live web dashboard — built with **Python stdlib only** (no pip installs needed for the bot itself).

## Run it

```bash
python3 app.py
```

Then open **http://localhost:8000** (or the live preview URL).

## Features

- 📈 **Real market data** — live prices for forex, gold, crypto and indices (Yahoo Finance + Binance + Stooq, no API keys)
- 📊 **Indicators** — RSI(14), EMA9/21, SMA20/50, ATR(14) + trend bias on real candles
- 🏦 **Headway account** — live balance/equity/positions via the MT5 bridge (see `HEADWAY_SETUP.md`)
- 💬 **Chat with the bot** — natural conversation + commands
- ⚡ **Commands**: `/price`, `/market`, `/signals`, `/account`, `/positions`, `/help`, `/status`, `/time`, `/joke`, `/ping`, `/who`, `/hello`
- 🧮 **Quick math** — try `7 * 8` or `100 / 4`
- 📋 **Activity log** — every exchange is recorded
- 🌐 **API endpoints** — `/api/status`, `/api/chat`, `/api/commands`, `/api/market`, `/api/account`, `/health`

## Market commands

```bash
/price EURUSD      # live price + RSI + trend
/market            # majors overview
/signals XAUUSD    # EMA / RSI / ATR snapshot
/account           # Headway balance & equity (needs MT5 bridge)
/positions         # open Headway positions (needs MT5 bridge)
/setbalance 1250.40 # type your balance in from your phone (needs Upstash)
```

Symbols use Headway/MT5 style: `EURUSD`, `GBPUSD`, `USDJPY`, `XAUUSD`, `BTCUSD`, `ETHUSD`, `US30`, `SPX500`, `NAS100`…

## Connect your Headway account

Live prices work **immediately**. **Phone only?** Connect Upstash in Vercel → Storage and use `/setbalance` (see `HEADWAY_SETUP.md`). Automatic sync needs the MT5 bridge (Headway has no public API — see `HEADWAY_SETUP.md` for the full 3-step guide):

1. Log MT5 into `mt5.real.trade-hw.online` (or demo server)
2. Create a free Upstash Redis database
3. Run `bridge/mt5_bridge.py` on that PC + add the Redis keys to Vercel env vars

## API

```bash
# Status
curl http://localhost:8000/api/status

# Live quote
curl "http://localhost:8000/api/market?symbol=EURUSD&tf=1h"

# Watchlist
curl "http://localhost:8000/api/market?watchlist=EURUSD,XAUUSD,BTCUSD"

# Headway account snapshot
curl http://localhost:8000/api/account

# Chat
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "/price EURUSD"}'
```

## Deploy on Vercel

This repo is Vercel-ready (serverless):

- `public/index.html` — static dashboard (served at `/`)
- `api/chat.py` — `POST /api/chat`
- `api/status.py` — `GET /api/status`
- `api/commands.py` — `GET /api/commands`
- `api/market.py` — `GET /api/market` (live quotes)
- `api/account.py` — `GET /api/account` (Headway snapshot)
- `api/_bot.py`, `api/_market.py`, `api/_headway.py` — shared logic (not endpoints)
- `vercel.json` — Vercel config

Push to `main` for production, or push a feature branch for a preview deployment. Add `UPSTASH_REDIS_REST_URL` + `UPSTASH_REDIS_REST_TOKEN` in Vercel → Settings → Environment Variables to enable the Headway account panel.

## Files

| File | Purpose |
|---|---|
| `app.py` | Local HTTP server + dashboard UI (`python3 app.py`) |
| `bot.py` / `api/_bot.py` | Bot brain (replies, commands, math) |
| `market_data.py` / `api/_market.py` | Real market data layer (Yahoo/Binance/Stooq) |
| `headway_data.py` / `api/_headway.py` | Headway snapshot reader (Redis) |
| `bridge/mt5_bridge.py` | Windows MT5 bridge (read-only) |
| `HEADWAY_SETUP.md` | Step-by-step Headway login guide |
| `api/` | Vercel serverless functions |
| `public/` | Static dashboard for Vercel |

## Tech

Python 3.11+ · `http.server.ThreadingHTTPServer` · No external dependencies (bot only). The MT5 bridge additionally needs `pip install MetaTrader5` on Windows.

> ⚠️ Market snapshots are educational, not financial advice. Start on a demo account.
