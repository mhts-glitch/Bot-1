"""
Bot-1 — Headway MT5 Bridge (Windows only, READ-ONLY)

Runs on the SAME Windows PC/VPS where MetaTrader 5 is installed and logged
into your Headway account. It polls MT5 every ~2 seconds and pushes a JSON
snapshot (account, positions, ticks) to Upstash Redis via REST. The Vercel
deployment reads that snapshot — so your trading password never leaves this
machine and never touches Vercel.

Why this exists: Headway publishes no public API, and the MetaTrader5 Python
package is Windows-only + needs a running terminal. Vercel (Linux serverless)
cannot connect to MT5 directly. This bridge is the only correct path.

Setup (see HEADWAY_SETUP.md for the full walkthrough):
  1. Install MT5, log in to Headway-Real (mt5.real.trade-hw.online) or
     Headway-Demo (mt5.demo.trade-hw.online). Keep MT5 open.
  2. pip install MetaTrader5
  3. Copy .env.example to .env and fill in your login + Upstash keys.
  4. python bridge/mt5_bridge.py

Flags:
  --check   test MT5 connection once and exit
  --once    push a single snapshot and exit (useful for testing)
  --help    show help

This script NEVER places orders. It only reads account_info, positions_get
and symbol_info_tick. To add trading later, extend it deliberately — do not
remove the read-only guarantee without adding explicit confirmation.
"""
import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

# Allow running from repo root or from bridge/ dir
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SNAPSHOT_KEY = "bot1:headway:snapshot"
DEFAULT_WATCHLIST = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "BTCUSD", "US30", "SPX500", "ETHUSD"]


def load_env():
    """Minimal .env loader (stdlib only). Real env vars win over .env."""
    for candidate in (os.path.join(os.getcwd(), ".env"),
                      os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")):
        if os.path.exists(candidate):
            with open(candidate, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            break


def redis_set(url, token, key, value, expire=60):
    """Upstash Redis REST SET with expiry. Returns True on success."""
    endpoint = f"{url.rstrip('/')}/SET/{key}?EX={expire}"
    req = urllib.request.Request(
        endpoint,
        data=value.encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    return data.get("result") == "OK"


def build_snapshot(mt5):
    info = mt5.account_info()
    if info is None:
        return None
    positions = []
    try:
        raw_positions = mt5.positions_get() or []
    except Exception:
        raw_positions = []
    for p in raw_positions:
        positions.append({
            "ticket": p.ticket,
            "symbol": p.symbol,
            "side": "BUY" if p.type == 0 else "SELL",
            "lots": p.volume,
            "entry": p.price_open,
            "current": p.price_current,
            "sl": p.sl,
            "tp": p.tp,
            "profit": p.profit,
            "time": datetime.fromtimestamp(p.time, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        })
    watchlist = [s.strip().upper() for s in os.environ.get("WATCHLIST", ",".join(DEFAULT_WATCHLIST)).split(",") if s.strip()]
    ticks = {}
    for sym in watchlist:
        try:
            tick = mt5.symbol_info_tick(sym)
            if tick is not None:
                ticks[sym] = {"bid": tick.bid, "ask": tick.ask, "last": tick.last,
                              "time": datetime.fromtimestamp(tick.time, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}
        except Exception:
            continue
    now = datetime.now(timezone.utc)
    return {
        "connected": True,
        "account": {
            "login": info.login,
            "server": info.server,
            "currency": info.currency,
            "balance": info.balance,
            "equity": info.equity,
            "margin": info.margin,
            "free_margin": info.margin_free,
            "margin_level": info.margin_level,
            "profit": info.profit,
            "leverage": info.leverage,
        },
        "positions": positions,
        "ticks": ticks,
        "updated_at": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "updated_ts": now.timestamp(),
    }


def main():
    parser = argparse.ArgumentParser(description="Bot-1 Headway MT5 bridge (read-only)")
    parser.add_argument("--check", action="store_true", help="test MT5 connection once and exit")
    parser.add_argument("--once", action="store_true", help="push a single snapshot and exit")
    args = parser.parse_args()

    load_env()

    try:
        import MetaTrader5 as mt5
    except ImportError:
        print("❌ MetaTrader5 package not found. Run:  pip install MetaTrader5")
        print("   (Windows only — install MT5 terminal first, then this package.)")
        return 1

    login = os.environ.get("HEADWAY_LOGIN", "").strip()
    password = os.environ.get("HEADWAY_PASSWORD", "")
    server = os.environ.get("HEADWAY_SERVER", "mt5.real.trade-hw.online").strip()
    redis_url = (os.environ.get("UPSTASH_REDIS_REST_URL") or os.environ.get("KV_REST_API_URL") or "").strip()
    redis_token = (os.environ.get("UPSTASH_REDIS_REST_TOKEN") or os.environ.get("KV_REST_API_TOKEN") or "").strip()
    poll = float(os.environ.get("POLL_SECONDS", "2") or 2)

    if not redis_url or not redis_token:
        print("❌ UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN missing.")
        print("   Create a free database at https://upstash.com and copy .env.example to .env")
        return 1

    print(f"🔌 Connecting to MT5 server: {server} (login: {login or 'already logged in terminal'})…")
    if login and password:
        ok = mt5.initialize(login=int(login), password=password, server=server)
    else:
        ok = mt5.initialize()
    if not ok:
        print(f"❌ MT5 initialize() failed: {mt5.last_error()}")
        print("   Check: MT5 terminal open? Correct server? Trading password (not Client Area password)?")
        return 1

    info = mt5.account_info()
    if info is None:
        print(f"❌ Logged in but account_info() failed: {mt5.last_error()}")
        print("   Open MT5 and log in manually (File → Login to Trade Account), then retry.")
        return 1
    print(f"✅ Connected: login {info.login} on {info.server} · balance {info.balance} {info.currency}")

    if args.check:
        print("✅ --check passed. Bridge is ready. Run without flags to stream live data.")
        mt5.shutdown()
        return 0

    print(f"📡 Streaming snapshot to Redis every {poll}s. Ctrl+C to stop. (Read-only — no orders.)")
    try:
        while True:
            snap = build_snapshot(mt5)
            if snap is None:
                print("⚠️  account_info() returned None — MT5 may have logged out. Retrying…")
                time.sleep(poll)
                continue
            try:
                redis_set(redis_url, redis_token, SNAPSHOT_KEY, json.dumps(snap), expire=60)
                print(f"  {snap['updated_at']} · equity {snap['account']['equity']:.2f} · "
                      f"positions {len(snap['positions'])} · ticks {len(snap['ticks'])}")
            except Exception as exc:  # noqa: BLE001
                print(f"⚠️  Redis push failed: {exc}")
            time.sleep(poll)
    except KeyboardInterrupt:
        print("\nStopping bridge…")
    finally:
        mt5.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
