"""Backtest + live state engine with the full risk manager.

Execution model
---------------
* Signals are evaluated on the close of a completed M5 bar.
* Entries execute at the **open of the next bar** (realistic, no look-ahead).
* Exits are checked intrabar each bar: stop-loss first, then take-profit,
  then time stop, then session/weekend flatten.
* Spread is charged once per round trip at entry; commission is configurable.

Risk manager
------------
* position size = (equity x risk%) / (stop distance x USD-per-unit), floor 0.01
* daily loss limit (% of equity at UTC day start) -> flatten + halt entries
* max drawdown (% from peak equity) -> flatten + kill switch
* max trades/day, max open positions, per-symbol cooldown after a loss
"""
import math
import time
from datetime import datetime, timezone

from . import market
from .indicators import compute_indicators
from .settings import SESSIONS
from .strategy import evaluate_signal, in_session, is_weekend

UTC = timezone.utc


def _tstr(ts):
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d %H:%M")


def _floating(positions, bars_by_symbol, idx, ts):
    total = 0.0
    for s, pos in positions.items():
        i = idx.get(s, {}).get(ts)
        if i is None:
            continue
        price = bars_by_symbol[s][i]["close"]
        total += pos["direction"] * (price - pos["entry"]) * pos["lots"] * pos["usd_per_unit"]
    return total


def _open_position(symbol, bars, i, sig, ts, equity, settings):
    cfg = market.SYMBOLS[symbol]
    entry = bars[i]["open"]  # next bar's open
    sl_dist = max(sig["atr"] * settings["atr_mult_sl"], cfg["min_sl"])
    direction = sig["direction"]
    sl = entry - direction * sl_dist
    tp = entry + direction * sl_dist * settings["rr_ratio"]
    usd = market.usd_per_unit(symbol, entry)
    risk_amount = equity * settings["risk_per_trade"] / 100.0
    per_lot_risk = sl_dist * usd
    lots = math.floor((risk_amount / per_lot_risk) * 100.0) / 100.0 if per_lot_risk > 0 else 0.0
    if lots < 0.01:
        return None
    spread_cost = market.spread_at(symbol, ts) * lots * usd
    commission = settings["commission_per_lot"] * lots
    return {
        "symbol": symbol,
        "side": "BUY" if direction == 1 else "SELL",
        "direction": direction,
        "lots": lots,
        "entry": entry,
        "sl": sl,
        "tp": tp,
        "usd_per_unit": usd,
        "spread_cost": spread_cost + commission,
        "entry_ts": ts,
        "entry_time": _tstr(ts),
        "entry_i": i,
    }


def _close_position(positions, trades, symbol, pos, price, reason, ts, balance_ref):
    pnl = (pos["direction"] * (price - pos["entry"]) * pos["lots"] * pos["usd_per_unit"]
           - pos["spread_cost"])
    balance_ref[0] += pnl
    trades.append({
        "symbol": symbol,
        "side": pos["side"],
        "lots": pos["lots"],
        "entry": pos["entry"],
        "sl": round(pos["sl"], 6),
        "tp": round(pos["tp"], 6),
        "exit": round(price, 6),
        "entry_time": pos["entry_time"],
        "exit_time": _tstr(ts),
        "pnl": round(pnl, 2),
        "reason": reason,
    })
    del positions[symbol]
    return pnl


def _check_exit(symbol, bars, i, pos, settings, hour, weekday):
    bar = bars[i]
    d = pos["direction"]
    if d == 1:
        if bar["low"] <= pos["sl"]:
            return pos["sl"], "stop_loss"
        if bar["high"] >= pos["tp"]:
            return pos["tp"], "take_profit"
    else:
        if bar["high"] >= pos["sl"]:
            return pos["sl"], "stop_loss"
        if bar["low"] <= pos["tp"]:
            return pos["tp"], "take_profit"
    if i - pos["entry_i"] >= settings["time_stop_bars"]:
        return bar["close"], "time_stop"
    session = settings["session"]
    if session != "all":
        _, end = SESSIONS.get(session, SESSIONS["ny"])
        if hour >= end:
            return bar["close"], "session_end"
    if weekday == 4 and hour >= 20:
        return bar["close"], "weekend_flatten"
    if weekday >= 5:
        return bar["close"], "weekend_flatten"
    return None, None


def run_backtest(bars_by_symbol, settings, now_ts=None):
    """Run the strategy over aligned closed-bar series for every symbol."""
    now_ts = now_ts or time.time()
    symbols = [s for s in settings["symbols"] if s in bars_by_symbol and bars_by_symbol[s]]
    balance_ref = [float(settings["account_balance"])]
    start_equity = balance_ref[0]
    peak = start_equity
    max_dd_abs = 0.0
    max_dd_pct = 0.0
    positions = {}
    trades = []
    equity_curve = []
    cooldown = {s: 0 for s in symbols}
    pending = {}
    current_day = None
    day_start_equity = start_equity
    daily_trades = 0
    halted_day = None
    kill_switch = False
    daily_limit_hit = False

    ts_all = sorted({b["ts"] for bl in bars_by_symbol.values() for b in bl})
    idx = {s: {b["ts"]: i for i, b in enumerate(bars_by_symbol[s])} for s in symbols}
    inds = {s: compute_indicators(bars_by_symbol[s], settings) for s in symbols}
    total = len(ts_all)

    for step, ts in enumerate(ts_all):
        day = int(ts // 86400)
        if day != current_day:
            current_day = day
            day_start_equity = balance_ref[0] + _floating(positions, bars_by_symbol, idx, ts)
            daily_trades = 0
            halted_day = None
        hour = (ts % 86400) / 3600.0
        weekday = datetime.fromtimestamp(ts, UTC).weekday()
        weekend = weekday >= 5

        for s in list(cooldown):
            if cooldown[s] > 0:
                cooldown[s] -= 1

        # 1) pending entries execute at this bar's open
        for s in list(pending):
            sig = pending.pop(s)
            if s in positions or kill_switch or halted_day == day:
                continue
            if daily_trades >= settings["max_daily_trades"]:
                continue
            if len(positions) >= settings["max_open_positions"]:
                continue
            if weekend or not in_session(hour, settings["session"]):
                continue
            i = idx[s].get(ts)
            if i is None:
                continue
            equity = balance_ref[0] + _floating(positions, bars_by_symbol, idx, ts)
            pos = _open_position(s, bars_by_symbol[s], i, sig, ts, equity, settings)
            if pos is not None:
                positions[s] = pos
                daily_trades += 1

        # 2) exits
        for s in list(positions):
            i = idx[s].get(ts)
            if i is None:
                continue
            price, reason = _check_exit(s, bars_by_symbol[s], i, positions[s],
                                        settings, hour, weekday)
            if price is not None:
                pnl = _close_position(positions, trades, s, positions[s], price, reason, ts, balance_ref)
                if pnl < 0:
                    cooldown[s] = settings["cooldown_bars"]

        # 3) mark to market
        equity_now = balance_ref[0] + _floating(positions, bars_by_symbol, idx, ts)
        if equity_now > peak:
            peak = equity_now
        dd_abs = peak - equity_now
        dd_pct = (dd_abs / peak * 100.0) if peak > 0 else 0.0
        if dd_abs > max_dd_abs:
            max_dd_abs = dd_abs
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct
        if step % 8 == 0 or step == total - 1:
            equity_curve.append({"ts": ts, "equity": round(equity_now, 2)})

        # 4) risk switches
        if not kill_switch and peak > 0 and equity_now <= peak * (1 - settings["max_drawdown"] / 100.0):
            kill_switch = True
            for s in list(positions):
                i = idx[s].get(ts)
                price = bars_by_symbol[s][i]["close"] if i is not None else positions[s]["entry"]
                _close_position(positions, trades, s, positions[s], price, "max_drawdown", ts, balance_ref)
        if halted_day != day and day_start_equity > 0 and \
                equity_now <= day_start_equity * (1 - settings["daily_loss_limit"] / 100.0):
            halted_day = day
            daily_limit_hit = True
            for s in list(positions):
                i = idx[s].get(ts)
                price = bars_by_symbol[s][i]["close"] if i is not None else positions[s]["entry"]
                _close_position(positions, trades, s, positions[s], price, "daily_loss_limit", ts, balance_ref)

        # 5) new signals (executed at the next bar's open)
        if kill_switch or halted_day == day:
            continue
        if daily_trades >= settings["max_daily_trades"]:
            continue
        if len(positions) + len(pending) >= settings["max_open_positions"]:
            continue
        if weekend or not in_session(hour, settings["session"]):
            continue
        for s in symbols:
            if s in positions or s in pending or cooldown[s] > 0:
                continue
            i = idx[s].get(ts)
            if i is None:
                continue
            sig = evaluate_signal(s, bars_by_symbol[s], inds[s], i, settings)
            if sig:
                pending[s] = sig

    final_equity = balance_ref[0] + _floating(positions, bars_by_symbol, idx, ts_all[-1]) if ts_all else start_equity
    stats = _stats(trades, start_equity, final_equity, max_dd_abs, max_dd_pct)
    stats["daily_limit_hit"] = daily_limit_hit
    stats["kill_switch"] = kill_switch

    open_positions = []
    for s, pos in positions.items():
        i = idx[s].get(ts_all[-1]) if ts_all else None
        price = bars_by_symbol[s][i]["close"] if i is not None else pos["entry"]
        floating = pos["direction"] * (price - pos["entry"]) * pos["lots"] * pos["usd_per_unit"] - pos["spread_cost"]
        open_positions.append({
            "symbol": s, "side": pos["side"], "lots": pos["lots"],
            "entry": pos["entry"], "sl": round(pos["sl"], 6), "tp": round(pos["tp"], 6),
            "current": round(price, 6), "floating": round(floating, 2),
            "entry_time": pos["entry_time"],
            "bars_held": (i - pos["entry_i"]) if i is not None else 0,
        })

    return {
        "start_equity": round(start_equity, 2),
        "final_equity": round(final_equity, 2),
        "equity_curve": equity_curve,
        "trades": trades,
        "open_positions": open_positions,
        "stats": stats,
        "bars": total,
        "from": _tstr(ts_all[0]) if ts_all else None,
        "to": _tstr(ts_all[-1]) if ts_all else None,
    }


def _stats(trades, start_equity, final_equity, max_dd_abs, max_dd_pct):
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    gross_profit = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))
    net = final_equity - start_equity
    n = len(trades)
    avg_win = (gross_profit / len(wins)) if wins else 0.0
    avg_loss = (gross_loss / len(losses)) if losses else 0.0
    expectancy = (sum(t["pnl"] for t in trades) / n) if n else 0.0
    return {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / n * 100.0, 1) if n else 0.0,
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss > 0 else (9.99 if gross_profit > 0 else 0.0),
        "net_profit": round(net, 2),
        "return_pct": round(net / start_equity * 100.0, 2) if start_equity else 0.0,
        "max_drawdown": round(max_dd_abs, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "expectancy": round(expectancy, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
    }


# ---------------------------------------------------------------------------
# live / paper state
# ---------------------------------------------------------------------------
_LIVE_CACHE = {}


def live_state(settings, now_ts=None, days=14):
    """Strategy state as of the last closed bar (paper mode, deterministic)."""
    now_ts = now_ts or time.time()
    cache_key = (tuple(settings["symbols"]), settings["session"], int(now_ts // 600))
    cached = _LIVE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    bars_by_symbol = {s: market.get_bars(s, days, now_ts) for s in settings["symbols"]}
    result = run_backtest(bars_by_symbol, settings, now_ts)

    signals = {}
    for s in settings["symbols"]:
        bl = bars_by_symbol.get(s) or []
        if not bl:
            continue
        ind = compute_indicators(bl, settings)
        i = len(bl) - 1
        sig = evaluate_signal(s, bl, ind, i, settings)
        from .strategy import setup_state
        signals[s] = {
            "signal": sig,
            "setup": setup_state(s, bl, ind, i, settings),
            "price": bl[i]["close"],
            "spread": round(market.spread_at(s, bl[i]["ts"]), 6),
            "atr": round(ind["atr"][i], 6) if ind["atr"][i] else None,
            "rsi": round(ind["rsi"][i], 1) if ind["rsi"][i] else None,
            "ema_fast": round(ind["ema_fast"][i], 6) if ind["ema_fast"][i] else None,
            "ema_slow": round(ind["ema_slow"][i], 6) if ind["ema_slow"][i] else None,
        }

    result["signals"] = signals
    result["now_ts"] = int(now_ts)
    result["server_time"] = _tstr(now_ts)
    result["mode"] = "paper"
    if len(_LIVE_CACHE) > 20:
        _LIVE_CACHE.clear()
    _LIVE_CACHE[cache_key] = result
    return result


def daily_pnl(result, settings):
    """Realised P&L for the current UTC day from the trade list."""
    now = datetime.fromtimestamp(result.get("now_ts") or time.time(), UTC)
    day = now.strftime("%Y-%m-%d")
    pnl = sum(t["pnl"] for t in result["trades"] if t["exit_time"].startswith(day))
    return round(pnl, 2)
