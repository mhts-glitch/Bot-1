"""
Bot-1 System — Web Dashboard + Bot API
Zero-dependency server (Python stdlib only). Binds 0.0.0.0:8000.

Run:  python3 app.py
"""
import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from bot import bot_reply, COMMANDS, START_TIME, uptime_str

HOST = "0.0.0.0"
PORT = 8000

stats = {"messages": 0, "commands": 0}
activity_log = []  # list of {time, user, reply}


def log_activity(user_msg, reply):
    activity_log.append({
        "time": time.strftime("%H:%M:%S"),
        "user": re.sub(r"(?i)pin[:=]\S+", "pin:****", user_msg)[:80],  # never show PINs
        "reply": reply[:120],
    })
    if len(activity_log) > 50:
        activity_log.pop(0)


def _load_dashboard():
    """Serve public/index.html (single source of truth for local + Vercel)."""
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public", "index.html")
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return "<html><body><h1>Bot-1</h1><p>Dashboard file missing.</p></body></html>"


DASHBOARD = _load_dashboard()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # quiet

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self._send(204, "")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/":
            self._send(200, DASHBOARD, "text/html; charset=utf-8")
        elif path == "/api/status":
            from datetime import datetime, timezone
            try:
                from headway_data import get_snapshot
                snap = get_snapshot()
                headway = {"configured": snap.get("configured", False),
                           "connected": snap.get("connected", False),
                           "manual": bool(snap.get("manual"))}
            except Exception:
                headway = {"configured": False, "connected": False}
            payload = {
                "status": "online",
                "uptime": uptime_str(),
                "messages": stats["messages"],
                "commands": stats["commands"],
                "server_time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "log": activity_log,
                "market_data": {"sources": ["Yahoo Finance", "Binance", "Stooq"], "live": True},
                "headway": headway,
            }
            self._send(200, json.dumps(payload))
        elif path == "/api/commands":
            self._send(200, json.dumps({"commands": COMMANDS}))
        elif path == "/api/market":
            from urllib.parse import parse_qs
            from market_data import get_quote, get_watchlist, DEFAULT_WATCHLIST
            qs = parse_qs(parsed.query)
            tf = (qs.get("tf") or ["1h"])[0]
            symbol = (qs.get("symbol") or [None])[0]
            watchlist_raw = (qs.get("watchlist") or [None])[0]
            if symbol:
                q = get_quote(symbol, tf)
                self._send(200 if q.get("ok") else 502,
                           json.dumps({"ok": bool(q.get("ok")), "quote": q}))
            elif watchlist_raw:
                syms = [s.strip() for s in watchlist_raw.split(",") if s.strip()]
                data = get_watchlist(syms, tf)
                self._send(200, json.dumps({"ok": True, "quotes": data["quotes"],
                                            "fetched_at": data["fetched_at"]}))
            else:
                data = get_watchlist(DEFAULT_WATCHLIST, tf)
                self._send(200, json.dumps({"ok": True, "quotes": data["quotes"],
                                            "fetched_at": data["fetched_at"]}))
        elif path == "/api/account":
            from headway_data import get_snapshot
            self._send(200, json.dumps(get_snapshot()))
        elif path == "/health":
            self._send(200, json.dumps({"status": "ok"}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/chat":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode() if length else "{}"
            try:
                message = json.loads(raw).get("message", "")
            except Exception:
                message = ""
            reply = bot_reply(message, stats)
            log_activity(message, reply)
            self._send(200, json.dumps({"reply": reply}))
        else:
            self._send(404, json.dumps({"error": "not found"}))


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"🤖 Bot-1 System running at http://{HOST}:{PORT}")
    print("   Dashboard:  /")
    print("   API:        /api/status  /api/chat  /api/commands")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Bot-1…")
