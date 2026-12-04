"""Vercel serverless function: GET /api/status -> bot status JSON"""
import json
import os
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _bot import uptime_str  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        headway = {"configured": False, "connected": False}
        try:
            from _headway import get_snapshot
            snap = get_snapshot()
            headway = {"configured": snap.get("configured", False),
                       "connected": snap.get("connected", False),
                       "stale": snap.get("stale", True),
                       "manual": bool(snap.get("manual"))}
        except Exception:
            pass
        payload = {
            "status": "online",
            "uptime": uptime_str(),
            "messages": 0,
            "commands": 0,
            "server_time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "log": [],
            "platform": "vercel-serverless",
            "market_data": {"sources": ["Yahoo Finance", "Binance", "Stooq"], "live": True},
            "headway": headway,
        }
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
