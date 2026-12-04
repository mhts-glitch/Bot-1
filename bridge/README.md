# MT5 Bridge — Headway live account sync (Windows)

> **Read-only.** This script never places orders. It only reads your MT5 account and pushes a snapshot to the cloud so the Vercel dashboard can show it.

## Why you need this

Headway offers MT4/MT5 only — **no public API**. The Python `MetaTrader5` package runs **only on Windows** with a running MT5 terminal. Vercel (Linux) can't do that, so this bridge runs on your PC and syncs data to the cloud.

```
Your PC (MT5 logged into Headway)
  └─ bridge/mt5_bridge.py  →  Upstash Redis (free)
       └─ Vercel dashboard reads it every few seconds
```

## Quick start (Windows)

1. **Install MT5** from Headway's site and log in:
   - Real account server: `mt5.real.trade-hw.online` (Headway-Real)
   - Demo account server: `mt5.demo.trade-hw.online` (Headway-Demo)
   - Keep MT5 **open** while the bridge runs.
2. **Install the Python package:**
   ```bat
   pip install MetaTrader5
   ```
3. **Create a free Redis database** at https://upstash.com → copy the **REST URL** and **REST Token**.
4. **Configure:**
   ```bat
   copy .env.example .env
   notepad .env
   ```
   Fill in `HEADWAY_LOGIN`, `HEADWAY_PASSWORD` (your **trading** password), `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`.
5. **Test, then stream:**
   ```bat
   python bridge\mt5_bridge.py --check
   python bridge\mt5_bridge.py
   ```
   Leave it running. Your dashboard's **Headway Account** panel will turn green within ~5 seconds.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `initialize() failed` | MT5 not open, wrong server, or wrong password. Use the **trading password** (generate one in Headway Client Area → Accounts), not your web login. |
| `account_info() returned None` | MT5 logged out. Log in manually: File → Login to Trade Account. |
| Dashboard says "Bridge offline" | Bridge not running, PC asleep, or Redis keys wrong in Vercel env vars. |
| `MetaTrader5 package not found` | `pip install MetaTrader5` on Windows (it doesn't exist for Linux/Mac). |

## Security

- `.env` is git-ignored — never commit it.
- Your trading password lives **only** on this PC. Vercel never sees it.
- The Redis token is the only secret on Vercel (set it in the Vercel dashboard, not in git).
