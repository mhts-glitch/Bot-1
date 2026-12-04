"""
Bot-1 — Bot Brain
Rule-based conversational engine. No external API keys required.
"""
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


def bot_reply(raw: str, stats: dict) -> str:
    text = (raw or "").strip()
    low = text.lower()
    stats["messages"] += 1

    if not text:
        return "Send me a message or try `/help` to see what I can do. 🤖"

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
        return ("I'm **Bot-1** — a lightweight assistant running entirely on this server. "
                "No cloud AI, no API keys. I answer commands, do quick math, tell jokes, "
                "and keep a log of everything we chat about. Try `/help`!")

    if low in ("/hello", "hello", "hi", "hey") or any(low.startswith(g) for g in GREETINGS):
        stats["commands"] += 1
        return random.choice([
            "Hello! 👋 Great to see you. Type `/help` to see what I can do.",
            "Hey there! 😊 I'm Bot-1, online and ready. What can I do for you?",
            "Jambo! 👋 I'm here and listening. Try `/joke` or ask me a math question like `7 * 8`.",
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

    # Fallbacks — keep it conversational
    fallbacks = [
        f'You said: "{text}" — interesting! I\'m a simple bot, so try `/help` for commands, or ask me a math question like `12 * 9`.',
        f'Hmm, I don\'t have a smart answer for "{text}" yet. Try `/joke`, `/time`, or `/status`!',
        f'Noted! 📝 I logged your message. Type `/help` to see everything I can do.',
    ]
    return random.choice(fallbacks)
