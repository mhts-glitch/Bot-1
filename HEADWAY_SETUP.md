# Connect Bot-1 to your Headway account — step-by-step guide

> **What you get:** live market prices work **immediately** (no login needed). Your Headway **balance, equity and open positions** appear in the dashboard + `/account` command once you finish these 3 steps (~10 minutes, one-time).

## 📱 Phone-only option (free, no computer) — manual balance

If you only have a phone, you can't sync automatically (Headway only exposes accounts through desktop MT5), but you can **type your balance in** and see it on the dashboard:

1. On your phone open **vercel.com → bot-1 → Storage → Create Database → Upstash for Redis** (free plan) → connect it to **bot-1** (Production + Preview).
2. Optional but recommended: **Settings → Environment Variables** → add `SETBALANCE_PIN` = a short code only you know. Without it, anyone who has your dashboard link could change the displayed balance (they can never touch your real account).
3. **Deployments → ⋯ → Redeploy.**
4. In the bot chat type (numbers from the Trade tab of your MT5 app):
   ```
   /setbalance 1250.40                    balance only
   /setbalance 1250.40 1302.15            balance + equity
   /setbalance 1250.40 pin:YOURPIN        if you set SETBALANCE_PIN
   ```
   The **Headway Account** panel shows it with the time you entered it. `/account` shows it too.

The automatic option below still works and takes priority whenever the bridge is online.

---

## How it works (and why it takes 3 steps)

Headway is an FSCA broker that offers **MetaTrader 4/5 only — it has no public API**. The MT5 Python library runs **only on Windows** with the MT5 terminal open, so it cannot run on Vercel. Instead:

```
Your Windows PC (MT5 logged into Headway)
  └─ bridge/mt5_bridge.py pushes account snapshot every 2s
       └─ Upstash Redis (free cloud database)
            └─ Vercel dashboard reads it live
```

Your **trading password never leaves your PC** and is **never stored on Vercel**. Vercel only holds the Redis keys.

---

## Step 1 — Log MT5 into Headway (on your Windows PC)

1. Download **MT5** from Headway's website and install it.
2. Open MT5 → **File → Login to Trade Account**.
3. Enter:
   - **Login:** your MT5 account number (e.g. `12345678`)
   - **Password:** your **trading password** (not your Client Area web password — if you don't have one, generate it in the Headway Client Area under your account)
   - **Server:** `mt5.real.trade-hw.online` for a real account, or `mt5.demo.trade-hw.online` for demo
4. Click **Login**. You should see your balance in the bottom-left **Trade** tab.
5. **Keep MT5 open** — the bridge needs it.

> 💡 **Start with demo first.** Use a demo account until you've seen the dashboard working. Real-money trading is never automatic — this bridge is read-only.

## Step 2 — Create a free cloud database (Upstash Redis)

1. Go to https://upstash.com and create a free account.
2. Create a new **Redis** database (any region, free tier is fine).
3. Open the database → **REST API** section → copy:
   - **UPSTASH REST URL** (looks like `https://xxxx.upstash.io`)
   - **UPSTASH REST TOKEN**

## Step 3 — Run the bridge (on the same PC as MT5)

1. Clone/download this repo on your Windows PC.
2. Install the MT5 Python package:
   ```bat
   pip install MetaTrader5
   ```
3. Copy the example env file and fill it in:
   ```bat
   copy .env.example .env
   notepad .env
   ```
   Set `HEADWAY_LOGIN`, `HEADWAY_PASSWORD`, `HEADWAY_SERVER`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`.
4. Test the connection:
   ```bat
   python bridge\mt5_bridge.py --check
   ```
   You should see `✅ Connected: login …`. If it fails, check the troubleshooting table in `bridge/README.md`.
5. Start streaming (leave this window open):
   ```bat
   python bridge\mt5_bridge.py
   ```
   You'll see a line every 2 seconds with your equity. **Keep MT5 + this window open** while you want live account data.

## Step 4 — Give Vercel the Redis keys (one-time)

1. Open your Vercel project **bot-1** → **Settings → Environment Variables**.
2. Add these two variables (Production + Preview):
   - `UPSTASH_REDIS_REST_URL` = your Upstash REST URL
   - `UPSTASH_REDIS_REST_TOKEN` = your Upstash REST token
3. **Redeploy** (Vercel → Deployments → ⋯ → Redeploy) so the new variables take effect.
4. Open your dashboard → the **Headway Account** panel should turn green within ~5 seconds. Or ask the bot `/account`.

> ⚠️ **Do NOT add your Headway password to Vercel.** It belongs only in `.env` on your PC. Vercel never needs it.

---

## Verify everything works

| Check | Expected |
|---|---|
| Dashboard watchlist | Prices updating every ~5s (Yahoo/Binance) |
| Ask bot `/price XAUUSD` | Live gold price with RSI + trend |
| Dashboard Headway panel | Green "HEADWAY LIVE" + your balance |
| Ask bot `/account` | Balance, equity, margin, leverage |
| Ask bot `/positions` | Your open trades (or "No open positions") |

## Troubleshooting

| Problem | Solution |
|---|---|
| Watchlist shows "unavailable" | Market feed briefly unreachable — it retries automatically. Check your internet. |
| Headway panel says "Not linked" | Vercel env vars missing — do Step 4. |
| Headway panel says "Bridge offline" | Bridge not running / MT5 closed / PC asleep — do Step 3. |
| `--check` says `initialize() failed` | Wrong server or trading password. Real = `mt5.real.trade-hw.online`, Demo = `mt5.demo.trade-hw.online`. |
| Balance shows but ticks don't | Your watchlist symbols may differ on Headway (e.g. `XAUUSD` vs `GOLD`). Check Market Watch names in MT5 and update `WATCHLIST` in `.env`. |

## Security checklist

- [ ] `.env` stays on your PC only (it's git-ignored — never commit it)
- [ ] Headway password is **not** in Vercel env vars
- [ ] Start on a **demo** account
- [ ] The bridge is **read-only** — it cannot place trades
