"""Vercel serverless function: GET /api/market
Query params:
  ?symbol=EURUSD&tf=1h          -> single quote + indicators
  ?watchlist=EURUSD,GBPUSD&tf=1h -> multiple quotes (max 12)
  (no params)                   -> default watchlist
Response: JSON {ok, quotes|quote, fetched_at, source_note}
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _market import get_quote, get_watchlist, DEFAULT_WATCHLIST  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Cache-Control", "public, max-age=5")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self._send(204, {})

    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        tf = (qs.get("tf") or ["1h"])[0]
        symbol = (qs.get("symbol") or [None])[0]
        watchlist_raw = (qs.get("watchlist") or [None])[0]
        if symbol:
            q = get_quote(symbol, tf)
            self._send(200 if q.get("ok") else 502, {
                "ok": bool(q.get("ok")), "quote": q,
                "source_note": "Yahoo Finance / Binance / Stooq — near real-time, refreshed per request",
            })
        elif watchlist_raw:
            syms = [s.strip() for s in watchlist_raw.split(",") if s.strip()]
            data = get_watchlist(syms, tf)
            self._send(200, {
                "ok": True, "quotes": data["quotes"], "fetched_at": data["fetched_at"],
                "source_note": "Yahoo Finance / Binance / Stooq — near real-time, refreshed per request",
            })
        else:
            data = get_watchlist(DEFAULT_WATCHLIST, tf)
            self._send(200, {
                "ok": True, "quotes": data["quotes"], "fetched_at": data["fetched_at"],
                "source_note": "Yahoo Finance / Binance / Stooq — near real-time, refreshed per request",
            })
