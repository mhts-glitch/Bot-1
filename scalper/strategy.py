"""Chartovix scalping strategy — signal logic and market filters.

Published spec implemented here (from chartovix.com):
  * profit scalping on fast timeframes (M5)
  * optimal session timing — New York session, when gold volatility peaks
  * strict risk controls: spread filter, volatility filter, session filter
  * 5+ currency pairs, 24/7 monitoring

Entry logic (on a closed M5 bar, executed at the next bar's open):
  1. Trigger  — EMA(fast) crosses EMA(slow) (first bar of the cross)
  2. Momentum — RSI(14) confirms (long: 50..rsi_max, short: rsi_min..50)
  3. Volatility — ATR(14) inside [atr_min_mult, atr_max_mult] x reference
  4. No news spike — bar range < 3 x ATR
  5. Spread   — current spread <= symbol max spread
  6. Session  — inside the configured trading window, weekdays only

Exits, in precedence order each bar:
  stop-loss (atr_mult_sl x ATR, floored per symbol) -> take-profit
  (rr_ratio x stop distance) -> time stop -> session/weekend flatten.
"""
from .market import SYMBOLS, spread_at
from .settings import SESSIONS


def in_session(hour, session):
    start, end = SESSIONS.get(session, SESSIONS["ny"])
    return start <= hour < end


def is_weekend(ts):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, timezone.utc).weekday() >= 5


def evaluate_signal(symbol, bars, ind, i, settings):
    """Return a signal dict for bar ``i`` or ``None``.

    ``bars`` is the closed-bar list, ``ind`` the precomputed indicator dict.
    """
    if i < int(settings["ema_slow"]) + 2:
        return None
    cfg = SYMBOLS.get(symbol)
    if cfg is None:
        return None

    ema_f = ind["ema_fast"][i]
    ema_s = ind["ema_slow"][i]
    prev_f = ind["ema_fast"][i - 1]
    prev_s = ind["ema_slow"][i - 1]
    rsi = ind["rsi"][i]
    atr = ind["atr"][i]
    if None in (ema_f, ema_s, prev_f, prev_s, rsi, atr) or atr <= 0:
        return None

    # --- 1. trigger: fresh EMA cross ------------------------------------
    if prev_f <= prev_s and ema_f > ema_s:
        direction = 1
    elif prev_f >= prev_s and ema_f < ema_s:
        direction = -1
    else:
        return None
    cross_txt = (f"EMA{settings['ema_fast']} crossed above EMA{settings['ema_slow']}"
                 if direction == 1 else
                 f"EMA{settings['ema_fast']} crossed below EMA{settings['ema_slow']}")

    # --- 2. momentum confirmation ---------------------------------------
    if direction == 1:
        if not (50.0 <= rsi <= settings["rsi_max"]):
            return None
    else:
        if not (settings["rsi_min"] <= rsi <= 50.0):
            return None
    rsi_txt = f"RSI({settings['rsi_period']}) {rsi:.1f} confirms {direction}"

    # --- 3. volatility filter -------------------------------------------
    lo = cfg["atr_ref"] * settings["atr_min_mult"]
    hi = cfg["atr_ref"] * settings["atr_max_mult"]
    if not (lo <= atr <= hi):
        return None
    atr_txt = f"ATR({settings['atr_period']}) {atr:.5g} within {lo:.5g}..{hi:.5g}"

    # --- 4. news-spike guard --------------------------------------------
    bar_range = bars[i]["high"] - bars[i]["low"]
    if bar_range > 3.0 * atr:
        return None
    range_txt = f"bar range {bar_range:.5g} < 3x ATR"

    # --- 5. spread filter -----------------------------------------------
    sp = spread_at(symbol, bars[i]["ts"])
    max_sp = cfg["max_spread"] * settings["max_spread_mult"]
    if sp > max_sp:
        return None
    spread_txt = f"spread {sp:.5g} <= {max_sp:.5g}"

    side = "BUY" if direction == 1 else "SELL"
    return {
        "symbol": symbol,
        "side": side,
        "direction": direction,
        "strength": round(min(100.0, 40.0 + rsi / 2.0), 1),
        "price": bars[i]["close"],
        "atr": round(atr, 6),
        "rsi": round(rsi, 1),
        "ema_fast": round(ema_f, 6),
        "ema_slow": round(ema_s, 6),
        "spread": round(sp, 6),
        "reasons": [cross_txt, rsi_txt, atr_txt, range_txt, spread_txt],
    }


def setup_state(symbol, bars, ind, i, settings):
    """Human-readable description of the current setup (for the dashboard)."""
    if i < int(settings["ema_slow"]) + 2:
        return "warming up"
    ema_f = ind["ema_fast"][i]
    ema_s = ind["ema_slow"][i]
    rsi = ind["rsi"][i]
    if None in (ema_f, ema_s, rsi):
        return "warming up"
    if ema_f > ema_s:
        regime = "uptrend"
    elif ema_f < ema_s:
        regime = "downtrend"
    else:
        regime = "flat"
    close = bars[i]["close"]
    if regime == "uptrend":
        if close < ema_f:
            return f"uptrend — price below EMA{settings['ema_fast']}, watching for a cross"
        return f"uptrend — waiting for a fresh EMA cross"
    if regime == "downtrend":
        if close > ema_f:
            return f"downtrend — price above EMA{settings['ema_fast']}, watching for a cross"
        return f"downtrend — waiting for a fresh EMA cross"
    return "no trend"
