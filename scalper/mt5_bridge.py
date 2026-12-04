"""MetaTrader 5 bridge — optional live trading.

The ``MetaTrader5`` Python package only runs on Windows, on the same machine
(or VPS) as the terminal. When it is not importable — for example on Vercel's
Linux functions — every call returns ``available=False`` and the system runs in
**paper mode** against the deterministic simulator.

To trade live:
  1. install MetaTrader 5 on Windows and log in (Exness or any broker),
  2. ``pip install MetaTrader5``,
  3. run ``python3 app.py --mt5`` (or the ``mt5_agent.py`` loop),
  4. enable ``enabled`` in the dashboard settings.

Nothing here ever places an order unless a live session is explicitly
initialised; the agent defaults to ``--dry-run``.
"""
import time

_mt5 = "unloaded"


def _mod():
    global _mt5
    if _mt5 == "unloaded":
        try:
            import MetaTrader5 as mod  # type: ignore
            _mt5 = mod
        except Exception:
            _mt5 = None
    return _mt5


def status():
    mod = _mod()
    if mod is None:
        return {"available": False, "reason": "MetaTrader5 package not installed (paper mode)",
                "connected": False}
    initialized = False
    try:
        initialized = bool(mod.initialize())
    except Exception:
        initialized = False
    return {"available": True, "connected": initialized,
            "reason": "connected" if initialized else "terminal not found / not logged in"}


def initialize(login=None, password=None, server=None, path=None):
    mod = _mod()
    if mod is None:
        return False, "MetaTrader5 package not installed"
    try:
        ok = bool(mod.initialize(login=login, password=password, server=server, path=path))
        return ok, "connected" if ok else "initialize() failed"
    except TypeError:
        try:
            ok = bool(mod.initialize())
            return ok, "connected" if ok else "initialize() failed"
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def account():
    mod = _mod()
    if mod is None:
        return None
    try:
        info = mod.account_info()
        if info is None:
            return None
        return {"login": info.login, "server": info.server, "currency": info.currency,
                "balance": info.balance, "equity": info.equity,
                "margin": info.margin, "free_margin": info.margin_free,
                "leverage": info.leverage}
    except Exception:  # noqa: BLE001
        return None


def rates(symbol, timeframe="M5", count=500):
    """Return bars in the simulator's format, or None when unavailable."""
    mod = _mod()
    if mod is None:
        return None
    tf = getattr(mod, f"TIMEFRAME_{timeframe}", None)
    if tf is None:
        return None
    try:
        raw = mod.copy_rates_from_pos(symbol, tf, 0, count)
    except Exception:  # noqa: BLE001
        return None
    if raw is None:
        return None
    out = []
    for r in raw:
        ts = int(r["time"])
        out.append({
            "ts": ts,
            "time": time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts)),
            "open": float(r["open"]), "high": float(r["high"]),
            "low": float(r["low"]), "close": float(r["close"]),
            "volume": int(r["tick_volume"]),
        })
    return out


def positions():
    mod = _mod()
    if mod is None:
        return []
    try:
        ps = mod.positions_get()
    except Exception:  # noqa: BLE001
        return []
    if not ps:
        return []
    return [{
        "ticket": p.ticket, "symbol": p.symbol, "side": "BUY" if p.type == 0 else "SELL",
        "lots": p.volume, "entry": p.price_open, "sl": p.sl, "tp": p.tp,
        "current": p.price_current, "profit": p.profit, "magic": p.magic,
        "time": time.strftime("%Y-%m-%d %H:%M", time.gmtime(p.time)),
    } for p in ps]


def market_order(symbol, side, lots, sl, tp, magic, deviation=20):
    """Send a market order. Returns (ok, message)."""
    mod = _mod()
    if mod is None:
        return False, "MetaTrader5 package not installed"
    order_type = mod.ORDER_TYPE_BUY if side.upper() == "BUY" else mod.ORDER_TYPE_SELL
    request = {
        "action": mod.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": float(lots),
        "type": order_type,
        "sl": float(sl),
        "tp": float(tp),
        "magic": int(magic),
        "deviation": int(deviation),
        "comment": "chartovix-scalper",
    }
    try:
        result = mod.order_send(request)
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    if result is None:
        return False, "order_send returned None"
    if result.retcode != mod.TRADE_RETCODE_DONE:
        return False, f"retcode {result.retcode}: {result.comment}"
    return True, f"order {result.order} filled at {result.price}"


def close_position(ticket):
    mod = _mod()
    if mod is None:
        return False, "MetaTrader5 package not installed"
    request = {"action": mod.TRADE_ACTION_DEAL, "position": int(ticket),
               "type": mod.ORDER_TYPE_SELL, "volume": 0.0}
    try:
        pos = [p for p in positions() if p["ticket"] == int(ticket)]
        if not pos:
            return False, "position not found"
        request["volume"] = pos[0]["lots"]
        request["symbol"] = pos[0]["symbol"]
        if pos[0]["side"] == "BUY":
            request["type"] = mod.ORDER_TYPE_SELL
        else:
            request["type"] = mod.ORDER_TYPE_BUY
        result = mod.order_send(request)
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    if result is None:
        return False, "order_send returned None"
    if result.retcode != mod.TRADE_RETCODE_DONE:
        return False, f"retcode {result.retcode}: {result.comment}"
    return True, f"position {ticket} closed"


def shutdown():
    mod = _mod()
    if mod is not None:
        try:
            mod.shutdown()
        except Exception:  # noqa: BLE001
            pass
