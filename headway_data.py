"""
Bot-1 — Headway Account Layer (stdlib only)

Headway (hw.site) is an FSCA broker offering MT4/MT5 only — it publishes
NO public REST API. The only programmatic path to a Headway account is the
MetaTrader 5 terminal (Windows-only Python package), which cannot run on
Vercel's Linux serverless functions.

Architecture:
  Windows PC/VPS (MT5 terminal logged in)
    -> bridge/mt5_bridge.py polls account/positions/ticks every ~2s
    -> pushes a JSON snapshot to Upstash Redis (REST API, free tier)
  Vercel functions (this file) read the snapshot via Redis REST.

The trading password NEVER leaves the Windows machine and is NEVER stored
on Vercel. Vercel only sees the Redis URL/token (env vars) and the
read-only snapshot.

Env vars (set in Vercel dashboard, never in git):
  UPSTASH_REDIS_REST_URL    e.g. https://xxxx.upstash.io
  UPSTASH_REDIS_REST_TOKEN  Upstash REST token
  HEADWAY_SERVER            display only, default mt5.real.trade-hw.online

NOTE: duplicated as headway_data.py at the repo root for local app.py.
Keep the two copies in sync.
"""
import json
import os
import time
import urllib.request

SNAPSHOT_KEY = "bot1:headway:snapshot"
STALE_AFTER = 30  # seconds — bridge pushes every ~2s, so >30s means offline

_cache = {"ts": 0.0, "payload": None}
CACHE_TTL = 3  # seconds — avoid hammering Redis on every poll


def _redis_url():
    return (os.environ.get("UPSTASH_REDIS_REST_URL") or os.environ.get("KV_REST_API_URL") or "").strip().rstrip("/")


def _redis_token():
    return (os.environ.get("UPSTASH_REDIS_REST_TOKEN") or os.environ.get("KV_REST_API_TOKEN") or "").strip()


def configured():
    return bool(_redis_url() and _redis_token())


def _redis_get(key):
    url = f"{_redis_url()}/GET/{key}"
    req = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {_redis_token()}"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    return data.get("result")


def get_snapshot(use_cache=True):
    """Return {"ok": bool, "connected": bool, ...}. Never raises."""
    now = time.time()
    if use_cache and _cache["payload"] is not None and (now - _cache["ts"]) < CACHE_TTL:
        return _cache["payload"]
    base = {
        "ok": True,
        "configured": configured(),
        "server": os.environ.get("HEADWAY_SERVER", "mt5.real.trade-hw.online"),
        "connected": False,
        "stale": True,
        "account": None,
        "positions": [],
        "ticks": {},
        "updated_at": None,
        "age_seconds": None,
    }
    if not configured():
        base["hint"] = ("Headway bridge not configured. Set UPSTASH_REDIS_REST_URL and "
                        "UPSTASH_REDIS_REST_TOKEN in Vercel, then run bridge/mt5_bridge.py "
                        "on your Windows PC with MT5 logged in. See HEADWAY_SETUP.md.")
        _cache.update(ts=now, payload=base)
        return base
    try:
        raw = _redis_get(SNAPSHOT_KEY)
        if not raw:
            base["hint"] = ("Redis connected but no snapshot yet — start bridge/mt5_bridge.py "
                            "on the PC running MT5.")
            _cache.update(ts=now, payload=base)
            return base
        snap = json.loads(raw)
        updated_ts = float(snap.get("updated_ts") or 0)
        age = now - updated_ts if updated_ts else None
        stale = age is None or age > STALE_AFTER
        base.update({
            "connected": bool(snap.get("connected")) and not stale,
            "stale": stale,
            "account": snap.get("account"),
            "positions": snap.get("positions") or [],
            "ticks": snap.get("ticks") or {},
            "updated_at": snap.get("updated_at"),
            "age_seconds": round(age, 1) if age is not None else None,
            "login": (snap.get("account") or {}).get("login"),
            "server": (snap.get("account") or {}).get("server", base["server"]),
        })
        if stale:
            base["hint"] = ("Bridge snapshot is stale (MT5 bridge offline or PC asleep). "
                            "Start bridge/mt5_bridge.py on your Windows PC.")
    except Exception as exc:  # noqa: BLE001 — never crash the API
        base["ok"] = False
        base["error"] = f"Redis read failed: {exc}"[:300]
    _cache.update(ts=now, payload=base)
    return base


def format_account(snap):
    if not snap.get("configured"):
        return ("🔌 **Headway account: not connected**\n"
                "Market data works without login, but your Headway balance/positions need the "
                "MT5 bridge. See **HEADWAY_SETUP.md** (3 steps, ~10 minutes).\n"
                "Quick version: 1) log MT5 into Headway-Real, 2) create free Upstash Redis, "
                "3) run `bridge/mt5_bridge.py` on that PC.")
    if not snap.get("connected"):
        age = snap.get("age_seconds")
        age_str = f" (last update {age:.0f}s ago)" if age is not None else ""
        return (f"🔌 **Headway bridge offline**{age_str}\n"
                "Start `bridge/mt5_bridge.py` on the PC where MT5 is logged in, "
                "then try `/account` again.")
    a = snap.get("account") or {}
    cur = a.get("currency", "USD")
    lines = [
        "🏦 **Headway account (live via MT5 bridge)**",
        f"• Login: {a.get('login')} · Server: {a.get('server')}",
        f"• Balance: **{a.get('balance'):,.2f} {cur}** · Equity: **{a.get('equity'):,.2f} {cur}**",
        f"• Margin: {a.get('margin', 0):,.2f} · Free margin: {a.get('free_margin', 0):,.2f} · "
        f"Level: {a.get('margin_level', 0):.0f}%",
        f"• Floating P&L: **{a.get('profit', 0):+,.2f} {cur}** · Leverage 1:{a.get('leverage')}",
        f"• Open positions: {len(snap.get('positions') or [])}",
    ]
    return "\n".join(lines)


def format_positions(snap):
    if not snap.get("connected"):
        return ("🔌 **No live positions** — Headway bridge is offline. "
                "Start `bridge/mt5_bridge.py` and try again.")
    positions = snap.get("positions") or []
    if not positions:
        return "📭 **No open positions** on your Headway account right now."
    lines = ["📊 **Open positions (live)**"]
    for p in positions[:15]:
        lines.append(
            f"• {p.get('symbol')} {p.get('side')} {p.get('lots')} lots @ {p.get('entry')} "
            f"→ {p.get('current')} · P&L {p.get('profit', 0):+,.2f}")
    return "\n".join(lines)
