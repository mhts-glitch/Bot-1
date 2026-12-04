"""
Bot-1 — Bot Brain
Rule-based conversational engine + real market data + Headway account.

Market data comes from Yahoo Finance / Binance / Stooq (no API keys).
Headway account data comes from the MT5 bridge snapshot (see _headway.py).
Both layers fail gracefully: if the network is unreachable the bot says so
instead of crashing.

NOTE: duplicated as bot.py at the repo root for local `python3 app.py`.
Keep the two copies in sync (imports differ: _market/_headway vs market_data/headway_data).
"""
import os
import re
import random
import time
from datetime import datetime, timezone

START_TIME = time.time()

JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs!",
    "I told my computer I needed a break, and now it won't stop sending me KitKat ads.",
    "There are only 10 types of people: those who understand binary and those who don't.",
    "Why did the developer go broke? He used up all his cache.",
    "A SQL query walks into a bar, sees two tables and asks... 'Mind if I join you?'",
    "Why do Java developers wear glasses? Because they don't C#!",
]

GREETINGS = ["hello", "hi", "hey", "hola", "habari", "jambo", "yo", "sup", "good morning", "good afternoon", "good evening"]

FAREWELLS = ["bye", "goodbye", "see you", "later", "kwaheri", "good night"]

THANKS = ["thank", "thanks", "asante", "appreciate", "shukran"]

COMMANDS = [
    {"cmd": "/help", "desc": "Show all available commands"},
    {"cmd": "/price EURUSD", "desc": "Live price for a symbol (EURUSD, XAUUSD, BTCUSD...)"},
    {"cmd": "/market", "desc": "Live majors overview (forex, gold, crypto, indices)"},
    {"cmd": "/signals EURUSD", "desc": "RSI / EMA / ATR snapshot on real candles"},
    {"cmd": "/account", "desc": "Headway account balance & equity (via MT5 bridge)"},
    {"cmd": "/positions", "desc": "Open positions on Headway (via MT5 bridge)"},
    {"cmd": "/setbalance", "desc": "Type in your Headway balance from your phone, e.g. /setbalance 1250.40"},
    {"cmd": "/status", "desc": "Show bot status & uptime"},
    {"cmd": "/time", "desc": "Show current UTC time"},
    {"cmd": "/joke", "desc": "Tell a random joke"},
    {"cmd": "/hello", "desc": "Greet the bot"},
    {"cmd": "/who", "desc": "Who is this bot?"},
    {"cmd": "/clear", "desc": "Clear the chat (client-side)"},
    {"cmd": "/ping", "desc": "Ping — check if bot is alive"},
    {"cmd": "2 + 2", "desc": "Ask a simple math question"},
]


def uptime_str():
    secs = int(time.time() - START_TIME)
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m {s}s"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def safe_math(text):
    """Evaluate simple arithmetic like '2+2' or 'what is 5 * 3' safely."""
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*([\+\-\*/%])\s*(-?\d+(?:\.\d+)?)", text)
    if not m:
        return None
    a, op, b = float(m.group(1)), m.group(2), float(m.group(3))
    try:
        result = {"+": a + b, "-": a - b, "*": a * b, "/": a / b if b else float("inf"), "%": a % b if b else float("nan")}[op]
    except Exception:
        return None
    if result == int(result):
        result = int(result)
    return f"🧮 {a:g} {op} {b:g} = **{result}**"


def _market():
    try:
        from _market import get_quote, get_watchlist, format_price
        return get_quote, get_watchlist, format_price
    except Exception:
        try:
            from market_data import get_quote, get_watchlist, format_price
            return get_quote, get_watchlist, format_price
        except Exception:
            return None, None, None


def _setbalance_reply(args):
    """/setbalance <balance> [equity] [CUR] [pin:XXXX] — save a balance typed in by the user."""
    try:
        try:
            from _headway import set_manual
        except Exception:
            from headway_data import set_manual
    except Exception:
        return "🔌 Headway module unavailable on this server."
    nums, cur, pin = [], "USD", None
    for tok in args.split():
        t = tok.strip().replace(",", "")
        if t.lower().startswith(("pin:", "pin=")):
            pin = t[4:]
            continue
        try:
            nums.append(float(t))
            continue
        except ValueError:
            pass
        if t.isalpha() and 3 <= len(t) <= 4:
            cur = t.upper()
    need_pin = (os.environ.get("SETBALANCE_PIN") or "").strip()
    if need_pin and pin != need_pin:
        return "🔒 PIN required: `/setbalance 1250.40 pin:YOURPIN`"
    if not nums or nums[0] < 0 or (len(nums) > 1 and nums[1] < 0):
        return ("💰 Usage: `/setbalance 1250.40` — or with equity: `/setbalance 1250.40 1302.15`\n"
                "Copy the numbers from the Trade tab of your Headway MT5 app.")
    try:
        rec = set_manual(nums[0], nums[1] if len(nums) > 1 else None, cur)
    except Exception as exc:  # noqa: BLE001
        return f"⚠️ Couldn't save your balance: {str(exc)[:200]}"
    return (f"✅ **Saved.** Balance **{rec['balance']:,.2f} {rec['currency']}** · "
            f"Equity **{rec['equity']:,.2f} {rec['currency']}** ({rec['updated_at']}).\n"
            "It now shows on the dashboard and in `/account`.")


def _headway():
    try:
        from _headway import get_snapshot, format_account, format_positions
        return get_snapshot, format_account, format_positions
    except Exception:
        try:
            from headway_data import get_snapshot, format_account, format_positions
            return get_snapshot, format_account, format_positions
        except Exception:
            return None, None, None


def _price_reply(symbol):
    get_quote, _, format_price = _market()
    if get_quote is None:
        return "📉 Market module unavailable on this server."
    q = get_quote(symbol or "EURUSD", "1h")
    if not q.get("ok"):
        return (f"📉 Couldn't fetch **{(symbol or 'EURUSD').upper()}** right now "
                f"({q.get('error', 'no data')}). The market feed may be briefly unreachable — "
                "try again in a few seconds.")
    line = format_price(q)
    extra = ""
    if q.get("rsi14") is not None:
        extra = f"\n• RSI(14): {q['rsi14']:.1f} · Trend bias: {q['bias']}"
    return f"📈 **Live price** — {line}{extra}\nSource: {q.get('source')} · 1h candles"


def _market_reply():
    _, get_watchlist, format_price = _market()
    if get_watchlist is None:
        return "📉 Market module unavailable on this server."
    data = get_watchlist()
    lines = ["🌍 **Live market overview** (real data, refreshed on each request)"]
    for q in data["quotes"]:
        lines.append(f"• {format_price(q)}")
    lines.append("Try `/price XAUUSD`, `/price BTCUSD` or `/signals EURUSD`.")
    return "\n".join(lines)


def _signals_reply(symbol):
    get_quote, _, _ = _market()
    if get_quote is None:
        return "📉 Market module unavailable on this server."
    sym = (symbol or "EURUSD").upper()
    q = get_quote(sym, "1h")
    if not q.get("ok"):
        return f"📉 Couldn't fetch candles for **{sym}** right now. Try again shortly."
    parts = [f"📊 **Signals snapshot — {sym}** (real 1h candles, {q.get('source')})",
             f"• Price: {q['price']} · Bias: **{q['bias']}**"]
    if q.get("ema9") is not None:
        parts.append(f"• EMA9: {q['ema9']:.5f} · EMA21: {q['ema21']:.5f}")
    if q.get("sma20") is not None:
        parts.append(f"• SMA20: {q['sma20']:.5f} · SMA50: {q['sma50']:.5f}")
    if q.get("rsi14") is not None:
        r = q["rsi14"]
        zone = "overbought" if r >= 70 else ("oversold" if r <= 30 else "neutral")
        parts.append(f"• RSI(14): {r:.1f} ({zone})")
    if q.get("atr14") is not None:
        parts.append(f"• ATR(14): {q['atr14']:.5f} (volatility)")
    parts.append("⚠️ Educational snapshot only — not financial advice. Always test on demo first.")
    return "\n".join(parts)


def bot_reply(raw: str, stats: dict) -> str:
    text = (raw or "").strip()
    low = text.lower()
    stats["messages"] += 1

    if not text:
        return "Send me a message or try `/help` to see what I can do. 🤖"

    # --- Market commands (check before generic fallbacks) ---
    m_price = re.match(r"^/(price|quote)\s+(\S+)", low)
    if m_price:
        stats["commands"] += 1
        return _price_reply(m_price.group(2))
    if low in ("/price", "/quote", "price"):
        stats["commands"] += 1
        return "📈 Usage: `/price EURUSD` — try EURUSD, GBPUSD, XAUUSD, BTCUSD, US30, SPX500."

    if low in ("/market", "market", "/markets"):
        stats["commands"] += 1
        return _market_reply()

    m_sig = re.match(r"^/(signals?|signal|analysis|analyse|analyze)\s+(\S+)", low)
    if m_sig:
        stats["commands"] += 1
        return _signals_reply(m_sig.group(2))
    if low in ("/signals", "/signal"):
        stats["commands"] += 1
        return "📊 Usage: `/signals EURUSD` — RSI/EMA/ATR snapshot on real candles."

    m_setbal = re.match(r"^/(setbalance|setbal|set_balance)\b(.*)$", low)
    if m_setbal:
        stats["commands"] += 1
        return _setbalance_reply(text[m_setbal.start(2):])  # keep original case for PIN

    if low in ("/account", "account", "/balance", "balance", "my balance"):
        stats["commands"] += 1
        get_snapshot, format_account, _ = _headway()
        if get_snapshot is None:
            return "🔌 Headway module unavailable on this server."
        return format_account(get_snapshot())

    if low in ("/positions", "positions", "/open", "open positions"):
        stats["commands"] += 1
        get_snapshot, _, format_positions = _headway()
        if get_snapshot is None:
            return "🔌 Headway module unavailable on this server."
        return format_positions(get_snapshot())

    # Commands
    if low in ("/help", "help", "commands"):
        stats["commands"] += 1
        lines = "\n".join(f"• **{c['cmd']}** — {c['desc']}" for c in COMMANDS)
        return f"Here's what I can do:\n{lines}\n\nYou can also just chat with me naturally!"

    if low in ("/status", "status"):
        stats["commands"] += 1
        return (f"🟢 **Bot-1 is online**\n"
                f"• Uptime: {uptime_str()}\n"
                f"• Messages handled: {stats['messages']}\n"
                f"• Commands run: {stats['commands']}\n"
                f"• Server time (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")

    if low in ("/time", "time", "what time is it"):
        stats["commands"] += 1
        now = datetime.now(timezone.utc)
        return f"🕐 Current UTC time is **{now.strftime('%H:%M:%S')}** on {now.strftime('%A, %B %d, %Y')}."

    if low in ("/joke", "joke", "tell me a joke"):
        stats["commands"] += 1
        return f"😄 {random.choice(JOKES)}"

    if low in ("/ping", "ping"):
        stats["commands"] += 1
        return "🏓 Pong! I'm alive and responding."

    if low in ("/who", "who are you", "what are you"):
        stats["commands"] += 1
        return ("I'm **Bot-1** — a lightweight assistant with live market data. "
                "I fetch real prices (Yahoo/Binance), show RSI/EMA/ATR snapshots, "
                "and — once you connect the MT5 bridge — your live Headway account. "
                "Try `/market` or `/help`!")

    if low in ("/hello", "hello", "hi", "hey") or any(low.startswith(g) for g in GREETINGS):
        stats["commands"] += 1
        return random.choice([
            "Hello! 👋 Great to see you. Type `/help` to see what I can do.",
            "Hey there! 😊 I'm Bot-1, online and ready. What can I do for you?",
            "Jambo! 👋 I'm here and listening. Try `/market` for live prices or `/joke` for a laugh.",
        ])

    if any(w in low for w in FAREWELLS):
        return "Goodbye! 👋 Thanks for chatting with Bot-1. I'll be here when you return."

    if any(w in low for w in THANKS):
        return "You're welcome! 😊 Happy to help. Anything else?"

    if "how are you" in low:
        return "I'm running smoothly — all systems nominal! 🚀 How are *you* doing?"

    if "your name" in low:
        return "I'm Bot-1. Simple name, serious uptime. 😎"

    # Math
    math = safe_math(low)
    if math:
        stats["commands"] += 1
        return math

    # A bare number is almost always a balance (or a PIN typed on its own line)
    if re.fullmatch(r"[\d,]+(\.\d+)?", text):
        pin_hint = " pin:YOURPIN" if (os.environ.get("SETBALANCE_PIN") or "").strip() else ""
        return ("💰 Looks like a number on its own. To save your Headway balance, send it as one message:\n"
                f"`/setbalance 1250.40{pin_hint}`\n"
                "(balance first, then the PIN, all on one line)")

    # Fallbacks — keep it conversational
    fallbacks = [
        f'You said: "{text}" — interesting! I\'m a simple bot, so try `/help` for commands, or ask me a math question like `12 * 9`.',
        f'Hmm, I don\'t have a smart answer for "{text}" yet. Try `/market`, `/price EURUSD`, or `/joke`!',
        f'Noted! 📝 I logged your message. Type `/help` to see everything I can do.',
    ]
    return random.choice(fallbacks)
