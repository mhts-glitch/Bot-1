"""Pure-python technical indicators (stdlib only)."""


def ema(values, period):
    """Exponential moving average; returns a list aligned with `values`."""
    out = [None] * len(values)
    if len(values) < period:
        return out
    k = 2.0 / (period + 1.0)
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    prev = seed
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def sma(values, period):
    out = [None] * len(values)
    if len(values) < period:
        return out
    acc = sum(values[:period])
    out[period - 1] = acc / period
    for i in range(period, len(values)):
        acc += values[i] - values[i - period]
        out[i] = acc / period
    return out


def rsi(closes, period=14):
    """Wilder's RSI."""
    out = [None] * len(closes)
    n = len(closes)
    if n <= period:
        return out
    gains, losses = 0.0, 0.0
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses -= diff
    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = _rsi_val(avg_gain, avg_loss)
    for i in range(period + 1, n):
        diff = closes[i] - closes[i - 1]
        gain = diff if diff > 0 else 0.0
        loss = -diff if diff < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = _rsi_val(avg_gain, avg_loss)
    return out


def _rsi_val(avg_gain, avg_loss):
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def atr(bars, period=14):
    """Average True Range from OHLC bar dicts."""
    n = len(bars)
    out = [None] * n
    if n <= period:
        return out
    trs = []
    for i in range(1, n):
        h, l, pc = bars[i]["high"], bars[i]["low"], bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    acc = sum(trs[:period])
    out[period] = acc / period
    prev = acc / period
    for i in range(period, len(trs)):
        prev = (prev * (period - 1) + trs[i]) / period
        out[i + 1] = prev
    return out


def compute_indicators(bars, settings):
    """Compute the full indicator set used by the strategy."""
    closes = [b["close"] for b in bars]
    return {
        "ema_fast": ema(closes, int(settings["ema_fast"])),
        "ema_slow": ema(closes, int(settings["ema_slow"])),
        "rsi": rsi(closes, int(settings["rsi_period"])),
        "atr": atr(bars, int(settings["atr_period"])),
    }
