# Bot-1 System

A lightweight, zero-dependency bot system with a live web dashboard — built with **Python stdlib only** (no pip installs needed).

## Run it

```bash
python3 app.py
```

Then open **http://localhost:8000** (or the live preview URL).

## Features

- 💬 **Chat with the bot** — natural conversation + commands
- ⚡ **Commands**: `/help`, `/status`, `/time`, `/joke`, `/ping`, `/who`, `/hello`
- 🧮 **Quick math** — try `7 * 8` or `100 / 4`
- 📊 **Live stats** — messages handled, commands run, uptime
- 📋 **Activity log** — every exchange is recorded
- 🌐 **API endpoints** — `/api/status`, `/api/chat`, `/api/commands`, `/health`

## API

```bash
# Status
curl http://localhost:8000/api/status

# Chat
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "/help"}'
```

## Deploy on Vercel

This repo is Vercel-ready (serverless):

- `public/index.html` — static dashboard (served at `/`)
- `api/chat.py` — `POST /api/chat`
- `api/status.py` — `GET /api/status`
- `api/commands.py` — `GET /api/commands`
- `api/_bot.py` — shared bot brain (not an endpoint)
- `vercel.json` — Vercel config (Python 3.12 functions)

Deploy from the `main` branch — Vercel auto-deploys on every push to `main`.

## Files

| File | Purpose |
|---|---|
| `app.py` | Local HTTP server + dashboard UI (`python3 app.py`) |
| `bot.py` | Bot brain (replies, commands, math) |
| `api/` | Vercel serverless functions |
| `public/` | Static dashboard for Vercel |

## Tech

Python 3.11+ · `http.server.ThreadingHTTPServer` · No external dependencies.
