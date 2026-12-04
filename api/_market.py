"""
Bot-1 — Real Market Data Layer (stdlib only, no API keys)

Sources (in order):
  1. Yahoo Finance chart API  — forex, metals, indices, stocks, crypto (near real-time)
  2. Binance public ticker    — crypto tick-level (real-time)
  3. Stooq CSV                — fallback for forex / metals / crypto

All network calls use urllib with short timeouts and an in-memory TTL cache,
so Vercel serverless functions stay fast and never crash the bot: when every
source is unreachable the layer returns {"ok": False, ...} and callers show a
clear "market data unavailable" message instead of raising.

Symbol style is Headway/MT5 (EURUSD, XAUUSD, BTCUSD, US30...). Use
normalize_symbol() to map to each provider's format.

NOTE: this file is duplicated as market_data.py at the repo root for the
local `python3 app.py` server (same pattern as bot.py / api/_bot.py).
Keep the two copies in sync.
"""
import json
import time
import urllib.parse
import urllib.request

USER_AGENT = "Mozilla/5.0 (compatible; Bot-1/1.0; +https://github.com/mhts-glitch/Bot-1)"
FETCH_TIMEOUT = 4  # seconds per source
CACHE_TTL = 8  # seconds — serverless "real-time" via short polling

_cache = {}  # (symbol, timeframe) -> (fetched_ts, payload)

# Headway/MT5 symbol -> Yahoo Finance symbol
YAHOO_MAP = {
    "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "USDJPY=X",
    "USDCHF": "USDCHF=X", "AUDUSD": "AUDUSD=X", "USDCAD": "USDCAD=X",
    "NZDUSD": "NZDUSD=X", "EURGBP": "EURGBP=X", "EURJPY": "EURJPY=X",
    "GBPJPY": "GBPJPY=X", "AUDJPY": "AUDJPY=X", "CADJPY": "CADJPY=X",
    "CHFJPY": "CHFJPY=X", "EURCHF": "EURCHF=X", "EURCAD": "EURCAD=X",
    "EURAUD": "EURAUD=X", "GBPAUD": "GBPAUD=X", "GBPCHF": "GBPCHF=X",
    "XAUUSD": "GC=F", "XAGUSD": "SI=F",  # spot XAU=X was delisted by Yahoo; COMEX futures track spot closely
    "BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD", "LTCUSD": "LTC-USD",
    "XRPUSD": "XRP-USD", "SOLUSD": "SOL-USD", "DOGEUSD": "DOGE-USD",
    "ADAUSD": "ADA-USD", "BNBUSDT": "BNB-USD",
    "US30": "^DJI", "NAS100": "^IXIC", "USTEC": "^IXIC", "NDX": "^IXIC",
    "SPX500": "^GSPC", "US500": "^GSPC", "SPX": "^GSPC",
    "GER40": "^GDAXI", "UK100": "^FTSE", "JP225": "^N225",
    "USOIL": "CL=F", "XTIUSD": "CL=F", "UKOIL": "BZ=F", "XBRUSD": "BZ=F",
    "US100": "^IXIC", "VIX": "^VIX",
}

# Headway/MT5 symbol -> Binance symbol (crypto only)
BINANCE_MAP = {
    "BTCUSD": "BTCUSDT", "ETHUSD": "ETHUSDT", "LTCUSD": "LTCUSDT",
    "XRPUSD": "XRPUSDT", "SOLUSD": "SOLUSDT", "DOGEUSD": "DOGEUSDT",
    "ADAUSD": "ADAUSDT", "BNBUSDT": "BNBUSDT", "BNBUSD": "BNBUSDT",
}

# Headway/MT5 symbol -> Stooq symbol
STOOQ_MAP = {
    "EURUSD": "eurusd", "GBPUSD": "gbpusd", "USDJPY": "usdjpy",
    "USDCHF": "usdchf", "AUDUSD": "audusd", "USDCAD": "usdcad",
    "NZDUSD": "nzdusd", "EURGBP": "eur gbp".replace(" ", ""),
    "XAUUSD": "xauusd", "XAGUSD": "xagusd",
    "BTCUSD": "btcusd", "ETHUSD": "ethusd",
}

DEFAULT_WATCHLIST = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "BTCUSD", "US30", "SPX500", "ETHUSD"]

# Yahoo interval/range per requested timeframe
TIMEFRAMES = {
    "1m": ("1m", "1d"), "5m": ("5m", "1d"), "15m": ("15m", "1d"),
    "30m": ("30m", "1d"), "1h": ("1h", "5d"), "4h": ("1h", "5d"),
    "1d": ("1d", "1mo"), "M5": ("5m", "1d"), "M15": ("15m", "1d"),
    "H1": ("1h", "5d"), "H4": ("1h", "5d"), "D1": ("1d", "1mo"),
}


def normalize_symbol(raw):
    """Uppercase, strip separators; passthrough Yahoo-style symbols."""
    s = (raw or "").strip().upper().replace("/", "").replace(" ", "")
    if not s:
        return ""
    # Already Yahoo-style (contains = - ^ or .): keep as-is
    if any(c in s for c in ("=", "-", "^", ".")):
        return s
    return s


def yahoo_symbol(symbol):
    s = normalize_symbol(symbol)
    return YAHOO_MAP.get(s, s)


def binance_symbol(symbol):
    return BINANCE_MAP.get(normalize_symbol(symbol))


def stooq_symbol(symbol):
    return STOOQ_MAP.get(normalize_symbol(symbol))


def _http_get(url, timeout=FETCH_TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def fetch_yahoo(symbol, timeframe="1h"):
    """Return dict with price/prev_close/candles or raise on failure."""
    ysym = yahoo_symbol(symbol)
    interval, rng = TIMEFRAMES.get(timeframe, TIMEFRAMES["1h"])
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(ysym, safe="^=.-")
           + f"?interval={interval}&range={rng}&includePrePost=false")
    data = json.loads(_http_get(url))
    result = (data.get("chart") or {}).get("result") or []
    if not result:
        raise ValueError("Yahoo returned no result")
    r = result[0]
    meta = r.get("meta") or {}
    price = meta.get("regularMarketPrice")
    if price is None:
        raise ValueError("Yahoo returned no price")
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    ts_list = r.get("timestamp") or []
    quotes = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quotes.get("close") or []
    highs = quotes.get("high") or []
    lows = quotes.get("low") or []
    opens = quotes.get("open") or []
    candles = []
    for i, c in enumerate(closes):
        if c is None:
            continue
        candles.append({
            "time": ts_list[i] if i < len(ts_list) else None,
            "open": opens[i] if i < len(opens) and opens[i] is not None else c,
            "high": highs[i] if i < len(highs) and highs[i] is not None else c,
            "low": lows[i] if i < len(lows) and lows[i] is not None else c,
            "close": c,
        })
    return {
        "symbol": normalize_symbol(symbol),
        "price": float(price),
        "prev_close": float(prev) if prev is not None else None,
        "currency": meta.get("currency"),
        "exchange": meta.get("exchangeName") or meta.get("exchangeTimezone"),
        "market_state": meta.get("marketState"),
        "candles": candles[-60:],
        "source": "Yahoo Finance",
    }


def fetch_binance(symbol):
    bsym = binance_symbol(symbol)
    if not bsym:
        raise ValueError("not a Binance crypto symbol")
    url = f"https://api.binance.com/api/v3/ticker/24hr?symbol={bsym}"
    data = json.loads(_http_get(url))
    price = float(data["lastPrice"])
    prev = float(data["openPrice"]) if data.get("openPrice") else None
    return {
        "symbol": normalize_symbol(symbol),
        "price": price,
        "prev_close": prev,
        "currency": "USD",
        "exchange": "Binance",
        "market_state": "REGULAR",
        "candles": [],
        "source": "Binance",
    }


def fetch_stooq(symbol):
    ssym = stooq_symbol(symbol)
    if not ssym:
        raise ValueError("not a Stooq symbol")
    url = f"https://stooq.com/q/l/?s={ssym}&f=sd2t2ohlcv&h&e=csv"
    text = _http_get(url).strip()
    lines = text.splitlines()
    if len(lines) < 2:
        raise ValueError("Stooq returned no rows")
    parts = lines[1].split(",")
    # Symbol,Date,Time,Open,High,Low,Close,Volume
    close = float(parts[6])
    return {
        "symbol": normalize_symbol(symbol),
        "price": close,
        "prev_close": None,
        "currency": None,
        "exchange": "Stooq",
        "market_state": "REGULAR",
        "candles": [],
        "source": "Stooq",
    }


# ---------------------------------------------------------------- indicators

def sma(values, period):
    vals = [v for v in values if v is not None]
    if len(vals) < period:
        return None
    return sum(vals[-period:]) / period


def ema(values, period):
    vals = [v for v in values if v is not None]
    if len(vals) < period:
        return None
    k = 2 / (period + 1)
    e = sum(vals[:period]) / period
    for v in vals[period:]:
        e = v * k + e * (1 - k)
    return e


def rsi(values, period=14):
    vals = [v for v in values if v is not None]
    if len(vals) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(vals)):
        d = vals[i] - vals[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def atr(candles, period=14):
    if len(candles) < period + 1:
        return None
    trs = []
    for i in range(1, len(candles)):
        h, l, pc = candles[i]["high"], candles[i]["low"], candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs[-period:]) / period


def enrich(quote):
    """Add change %, indicators, trend bias and sparkline to a quote dict."""
    candles = quote.get("candles") or []
    closes = [c["close"] for c in candles]
    price = quote["price"]
    prev = quote.get("prev_close")
    change = (price - prev) if prev else None
    change_pct = (change / prev * 100) if (prev and change is not None) else None
    e9, e21 = ema(closes, 9), ema(closes, 21)
    s20, s50 = sma(closes, 20), sma(closes, 50)
    r = rsi(closes, 14)
    a = atr(candles, 14)
    # Trend bias from EMA stack (only when we have candles)
    bias = "neutral"
    if e9 is not None and e21 is not None:
        if e9 > e21 and (s20 is None or price >= s20):
            bias = "bullish"
        elif e9 < e21 and (s20 is None or price <= s20):
            bias = "bearish"
    spark = closes[-20:] if closes else []
    quote.update({
        "change": change,
        "change_pct": change_pct,
        "ema9": e9, "ema21": e21, "sma20": s20, "sma50": s50,
        "rsi14": r, "atr14": a, "bias": bias, "sparkline": spark,
    })
    return quote


def get_quote(symbol, timeframe="1h", use_cache=True):
    """Fetch one quote with cache + source fallback. Never raises."""
    sym = normalize_symbol(symbol)
    if not sym:
        return {"ok": False, "symbol": symbol, "error": "empty symbol"}
    tf = timeframe if timeframe in TIMEFRAMES else "1h"
    key = (sym, tf)
    now = time.time()
    if use_cache and key in _cache and (now - _cache[key][0]) < CACHE_TTL:
        return _cache[key][1]
    errors = []
    # Crypto prefers Binance (tick-level), everything else Yahoo first.
    order = ["binance", "yahoo", "stooq"] if binance_symbol(sym) else ["yahoo", "binance", "stooq"]
    quote = None
    for src in order:
        try:
            if src == "yahoo":
                quote = fetch_yahoo(sym, tf)
            elif src == "binance":
                quote = fetch_binance(sym)
            else:
                quote = fetch_stooq(sym)
            break
        except Exception as exc:  # noqa: BLE001 — fall through to next source
            errors.append(f"{src}: {exc}")
            quote = None
    if quote is None:
        return {"ok": False, "symbol": sym, "error": "market data unavailable",
                "detail": "; ".join(errors)[:300], "fetched_at": now}
    enrich(quote)
    quote["ok"] = True
    quote["fetched_at"] = now
    quote["timeframe"] = tf
    _cache[key] = (now, quote)
    return quote


def get_watchlist(symbols=None, timeframe="1h"):
    syms = symbols or DEFAULT_WATCHLIST
    syms = syms[:12]
    # Parallel fetch — serverless functions must not serialize 8+ HTTP calls.
    try:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(8, len(syms) or 1)) as ex:
            quotes = list(ex.map(lambda s: get_quote(s, timeframe), syms))
    except Exception:  # noqa: BLE001
        quotes = [get_quote(s, timeframe) for s in syms]
    return {"ok": True, "quotes": quotes, "fetched_at": time.time()}


def format_price(q):
    if not q.get("ok"):
        return f"{q.get('symbol', '?')}: unavailable ({q.get('error', 'no data')})"
    price = q["price"]
    sym = q["symbol"]
    # Sensible decimals: forex 5, gold 2, crypto 2, indices 2
    crypto = ("BTC", "ETH", "LTC", "XRP", "SOL", "DOGE", "ADA", "BNB")
    if sym.endswith("JPY"):
        dec = 3
    elif len(sym) == 6 and sym.isalpha() and sym not in ("XAUUSD", "XAGUSD") and not sym.startswith(crypto):
        dec = 5
    else:
        dec = 2
    pct = q.get("change_pct")
    arrow = "▲" if (pct or 0) >= 0 else "▼"
    pct_str = f" {arrow} {pct:+.2f}%" if pct is not None else ""
    return f"{sym} **{price:.{dec}f}**{pct_str} ({q.get('source', '')})"
