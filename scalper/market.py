"""Deterministic market simulator + feed abstraction.

The generated M5 series is a *pure function of (symbol, bar timestamp)*, so
every caller — the local server, a warm Vercel instance or a cold one — sees
exactly the same market. That keeps the dashboard, the backtests and the live
signals mutually consistent without any database or API key.

Real MetaTrader 5 feeds can be plugged in through ``mt5_bridge``.
"""
import hashlib
import math
import random
import time
from datetime import datetime, timezone

UTC = timezone.utc
EPOCH_DAY = int(datetime(2025, 1, 1, tzinfo=UTC).timestamp() // 86400)
BAR_SEC = 300  # M5
BARS_PER_DAY = 288

# symbol config ---------------------------------------------------------------
# base        reference price the series mean-reverts around
# bar_vol     1-sigma stdev of a single M5 close-to-close move
# daily_vol   1-sigma stdev of the daily close-to-close move
# pip         pip size in price units
# usd_per_unit  P&L in USD for 1 lot per 1.00 price move (XXXUSD pairs)
# spread      typical spread in price units
# max_spread   entries are rejected above this spread
# min_sl       hard floor for the stop distance
# atr_ref      reference ATR used by the volatility filters
SYMBOLS = {
    "XAUUSD": dict(label="Gold / USD", base=2650.0, bar_vol=0.42, daily_vol=0.0060,
                   pip=0.1, usd_per_unit=100.0, spread=0.22, max_spread=0.45,
                   min_sl=1.50, atr_ref=1.20, digits=2),
    "EURUSD": dict(label="Euro / USD", base=1.0850, bar_vol=0.00016, daily_vol=0.0045,
                   pip=0.0001, usd_per_unit=100000.0, spread=0.00008, max_spread=0.00025,
                   min_sl=0.0010, atr_ref=0.0012, digits=5),
    "GBPUSD": dict(label="Pound / USD", base=1.2720, bar_vol=0.00020, daily_vol=0.0050,
                   pip=0.0001, usd_per_unit=100000.0, spread=0.00011, max_spread=0.00030,
                   min_sl=0.0012, atr_ref=0.0016, digits=5),
    "USDJPY": dict(label="USD / Yen", base=152.40, bar_vol=0.085, daily_vol=0.0055,
                   pip=0.01, usd_per_unit=100000.0, spread=0.0009, max_spread=0.0025,
                   min_sl=0.10, atr_ref=0.12, digits=3),
    "GBPJPY": dict(label="Pound / Yen", base=193.90, bar_vol=0.115, daily_vol=0.0065,
                   pip=0.01, usd_per_unit=127000.0, spread=0.013, max_spread=0.035,
                   min_sl=0.13, atr_ref=0.16, digits=3),
}

SYMBOL_ORDER = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "GBPJPY"]

_day_cache = {}
_bar_cache = {}


# --- seeded randomness -------------------------------------------------------
def _seed(symbol, ts, salt=""):
    digest = hashlib.sha256(f"chartovix|{symbol}|{int(ts)}|{salt}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _unit(symbol, ts, salt=""):
    return _seed(symbol, ts, salt) / float(1 << 64)


def _gauss(symbol, ts, salt=""):
    return random.Random(_seed(symbol, ts, salt)).gauss(0.0, 1.0)


def session_mult(hour):
    """Intraday volatility profile (UTC) — London and New York are the hot zones."""
    if 7 <= hour < 12:
        return 1.25
    if 12 <= hour < 17:
        return 1.50
    if 17 <= hour < 21:
        return 0.90
    if 0 <= hour < 7:
        return 0.60
    return 0.70


# --- daily anchors -----------------------------------------------------------
def _daily_closes(symbol, upto_day):
    """Seeded daily close series from the fixed epoch, mean-reverting to base."""
    key = (symbol, upto_day)
    cached = _day_cache.get(key)
    if cached is not None:
        return cached
    cfg = SYMBOLS[symbol]
    rng = random.Random(f"chartovix-daily|{symbol}")
    closes = {}
    prev = cfg["base"]
    pull = 0.03
    for d in range(EPOCH_DAY, upto_day + 1):
        shock = rng.gauss(0.0, cfg["daily_vol"])
        prev = prev * (1.0 + shock) + (cfg["base"] - prev) * pull
        closes[d] = prev
    if len(_day_cache) > 400:
        _day_cache.clear()
    _day_cache[key] = closes
    return closes


# --- intraday bars -----------------------------------------------------------
def _intraday_bars(symbol, day):
    """288 M5 bars for one UTC day — trend path + sinusoidal pullbacks + noise."""
    key = (symbol, day)
    cached = _bar_cache.get(key)
    if cached is not None:
        return cached
    cfg = SYMBOLS[symbol]
    closes = _daily_closes(symbol, day)
    day_open = closes.get(day - 1, cfg["base"])
    day_close = closes[day]
    span = abs(day_close - day_open)
    amp = max(span * 0.6, cfg["base"] * cfg["daily_vol"] * 0.7)
    phase = _unit(symbol, day * 86400, "phase") * 2.0 * math.pi
    waves = 2 + (_seed(symbol, day * 86400, "waves") % 3)
    weekday = datetime.fromtimestamp(day * 86400, UTC).weekday()
    weekend_mult = 0.4 if weekday >= 5 else 1.0

    bars = []
    prev = day_open
    mom = 0.0
    n = BARS_PER_DAY
    for i in range(n):
        ts = day * 86400 + i * BAR_SEC
        hour = (ts % 86400) / 3600.0
        sm = session_mult(hour) * weekend_mult
        frac = (i + 1) / n
        trend = day_open + (day_close - day_open) * frac
        wave = math.sin(2.0 * math.pi * waves * frac + phase) * amp
        # autocorrelated momentum component — gives the market persistent
        # intraday moves (and pullbacks) instead of pure white noise
        mom = 0.92 * mom + _gauss(symbol, ts, "m") * cfg["bar_vol"] * 0.55 * sm
        noise = _gauss(symbol, ts, "n") * cfg["bar_vol"] * sm
        close = trend + wave * 0.45 * sm + mom + noise
        open_ = prev
        high = max(open_, close) + abs(_gauss(symbol, ts, "h")) * cfg["bar_vol"] * 0.5 * sm
        low = min(open_, close) - abs(_gauss(symbol, ts, "l")) * cfg["bar_vol"] * 0.5 * sm
        volume = int(abs(_gauss(symbol, ts, "v")) * 120) + 15
        bars.append({
            "ts": ts,
            "time": datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d %H:%M"),
            "open": round(open_, cfg["digits"]),
            "high": round(high, cfg["digits"]),
            "low": round(low, cfg["digits"]),
            "close": round(close, cfg["digits"]),
            "volume": volume,
        })
        prev = close
    if len(_bar_cache) > 600:
        _bar_cache.clear()
    _bar_cache[key] = bars
    return bars


def get_bars(symbol, days=30, now_ts=None):
    """Closed M5 bars for the trailing `days`, up to `now_ts`."""
    now_ts = now_ts or time.time()
    end_day = int(now_ts // 86400)
    start_day = end_day - int(days) + 1
    out = []
    for d in range(start_day, end_day + 1):
        out.extend(_intraday_bars(symbol, d))
    cutoff = now_ts - int(days) * 86400
    return [b for b in out if cutoff <= b["ts"] and b["ts"] + BAR_SEC <= now_ts]


def tick(symbol, now_ts=None):
    """A live-ish tick inside the current (still forming) M5 bar."""
    now_ts = now_ts or time.time()
    cfg = SYMBOLS[symbol]
    bar_start = int(now_ts) - (int(now_ts) % BAR_SEC)
    day = bar_start // 86400
    idx = (bar_start % 86400) // BAR_SEC
    bars = _intraday_bars(symbol, day)
    bar = bars[idx] if 0 <= idx < len(bars) else bars[-1]
    frac = min(1.0, (now_ts - bar_start) / BAR_SEC)
    wobble = _gauss(symbol, int(now_ts), "tick") * cfg["bar_vol"] * 0.30
    price = bar["open"] + (bar["close"] - bar["open"]) * frac + wobble
    spread = spread_at(symbol, int(now_ts))
    return {
        "symbol": symbol,
        "price": round(price, cfg["digits"]),
        "spread": round(spread, cfg["digits"] + 2),
        "bar_open": bar["open"],
        "bar_high": bar["high"],
        "bar_low": bar["low"],
        "ts": int(now_ts),
    }


def spread_at(symbol, ts):
    cfg = SYMBOLS[symbol]
    hour = (ts % 86400) / 3600.0
    if 7 <= hour < 12:
        mult = 1.00
    elif 12 <= hour < 17:
        mult = 0.90
    elif 17 <= hour < 21:
        mult = 1.10
    elif 0 <= hour < 7:
        mult = 1.60
    else:
        mult = 1.30
    wobble = 1.0 + 0.35 * abs(_gauss(symbol, ts, "s"))
    return cfg["spread"] * mult * wobble


def usd_per_unit(symbol, price):
    """USD P&L per lot for a 1.00 price move (JPY quotes are inverted)."""
    if symbol == "USDJPY":
        return 100000.0 / price if price else 656.0
    if symbol == "GBPJPY":
        return 127000.0 / price if price else 655.0
    return SYMBOLS[symbol]["usd_per_unit"]
