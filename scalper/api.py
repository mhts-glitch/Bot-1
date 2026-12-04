"""Shared request dispatcher — used by app.py and the Vercel functions."""
import time
from datetime import datetime, timezone

from . import __version__, market, mt5_bridge
from .engine import live_state, run_backtest, daily_pnl
from .indicators import compute_indicators
from .settings import DEFAULTS, SESSIONS, merge_settings
from .strategy import evaluate_signal, in_session, setup_state

UTC = timezone.utc
_START = time.time()
_MT5_STATUS = {"at": 0.0, "data": None}


def _now():
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def _mt5():
    if time.time() - _MT5_STATUS["at"] > 30:
        _MT5_STATUS["data"] = mt5_bridge.status()
        _MT5_STATUS["at"] = time.time()
    return _MT5_STATUS["data"]


def _server_time():
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")


def dispatch(method, path, query, body):
    """Return (status_code, payload)."""
    method = (method or "GET").upper()
    query = query or {}

    if path in ("/", "/health"):
        return 200, {"status": "ok", "service": "chartovix-scalper",
                     "version": __version__, "server_time": _server_time()}

    if path == "/api/status":
        settings, _ = merge_settings(query)
        return 200, {
            "status": "online",
            "service": "chartovix-scalper",
            "version": __version__,
            "mode": "mt5" if _mt5().get("connected") else "paper",
            "mt5": _mt5(),
            "platform": "vercel-serverless" if _on_vercel() else "local",
            "uptime_seconds": int(time.time() - _START),
            "server_time": _server_time(),
            "symbols": market.SYMBOL_ORDER,
            "sessions": {k: {"start": v[0], "end": v[1]} for k, v in SESSIONS.items()},
            "settings": settings,
        }

    if path == "/api/market":
        settings, _ = merge_settings(query)
        now = time.time()
        hour = (now % 86400) / 3600.0
        out = {"server_time": _server_time(), "session": settings["session"],
               "in_session": in_session(hour, settings["session"]), "symbols": {}}
        for sym in settings["symbols"]:
            cfg = market.SYMBOLS.get(sym)
            if cfg is None:
                continue
            tick = market.tick(sym, now)
            bars = market.get_bars(sym, 2, now)
            ind = compute_indicators(bars, settings)
            i = len(bars) - 1
            sig = evaluate_signal(sym, bars, ind, i, settings) if i > 0 else None
            ref = bars[max(0, i - 288)]["close"] if bars else tick["price"]
            spark = [[b["ts"], b["close"]] for b in bars[-96:]]
            out["symbols"][sym] = {
                "label": cfg["label"],
                "price": tick["price"],
                "spread": tick["spread"],
                "change_pct": round((tick["price"] - ref) / ref * 100.0, 3) if ref else 0.0,
                "bar_high": tick["bar_high"], "bar_low": tick["bar_low"],
                "atr": round(ind["atr"][i], 6) if ind["atr"][i] else None,
                "rsi": round(ind["rsi"][i], 1) if ind["rsi"][i] else None,
                "ema_fast": round(ind["ema_fast"][i], 6) if ind["ema_fast"][i] else None,
                "ema_slow": round(ind["ema_slow"][i], 6) if ind["ema_slow"][i] else None,
                "signal": sig,
                "setup": setup_state(sym, bars, ind, i, settings),
                "spark": spark,
            }
        return 200, out

    if path == "/api/live":
        settings, _ = merge_settings(query)
        result = live_state(settings)
        result["daily_pnl"] = daily_pnl(result, settings)
        result["today_trades"] = len([t for t in result["trades"]
                                      if t["exit_time"].startswith(
                                          datetime.fromtimestamp(result["now_ts"], UTC).strftime("%Y-%m-%d"))])
        result["mt5"] = _mt5()
        result["mode"] = "mt5" if _mt5().get("connected") else "paper"
        return 200, result

    if path == "/api/backtest":
        settings, errors = merge_settings(query)
        try:
            days = int(query.get("days", 30))
        except (TypeError, ValueError):
            days = 30
        days = max(1, min(180, days))
        now = time.time()
        bars = {s: market.get_bars(s, days, now) for s in settings["symbols"]}
        result = run_backtest(bars, settings, now)
        result["days"] = days
        result["errors"] = errors
        result["server_time"] = _server_time()
        return 200, result

    if path == "/api/settings":
        if method == "POST":
            settings, errors = merge_settings(body or {})
            return 200, {"settings": settings, "errors": errors, "defaults": DEFAULTS}
        settings, _ = merge_settings(query)
        return 200, {"settings": settings, "defaults": DEFAULTS,
                     "sessions": list(SESSIONS), "symbols": market.SYMBOL_ORDER}

    return 404, {"error": "not found", "path": path}


def _on_vercel():
    import os
    return bool(os.environ.get("VERCEL"))


# ---------------------------------------------------------------------------
# adapter for Vercel's class-based Python handlers and the local server
# ---------------------------------------------------------------------------
def serve(handler):
    """Answer a ``BaseHTTPRequestHandler`` from the shared dispatcher."""
    import json
    from urllib.parse import parse_qs, urlparse

    parsed = urlparse(handler.path)
    query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    body = {}
    if handler.command == "POST":
        length = int(handler.headers.get("Content-Length", 0) or 0)
        raw = handler.rfile.read(length).decode() if length else ""
        try:
            body = json.loads(raw) if raw else {}
        except Exception:  # noqa: BLE001
            body = {}
    code, payload = dispatch(handler.command, parsed.path, query, body)
    data = json.dumps(payload).encode()
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type")
    handler.end_headers()
    handler.wfile.write(data)


def options(handler):
    handler.send_response(204)
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type")
    handler.end_headers()
