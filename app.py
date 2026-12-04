"""Chartovix scalping system — local server + web dashboard.

Run:
    python3 app.py                 # paper mode (deterministic simulator)
    python3 app.py --mt5           # also connect to a local MetaTrader 5 terminal
    python3 app.py --port 8080

Then open http://localhost:8000
"""
import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from scalper import __version__, mt5_bridge  # noqa: E402
from scalper.api import dispatch  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(ROOT, "public")
INDEX = os.path.join(PUBLIC, "index.html")

MT5_MODE = False


def _read_index():
    try:
        with open(INDEX, "r", encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return "<h1>chartovix scalper</h1><p>public/index.html not found</p>"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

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
        path = urlparse(self.path).path
        if path == "/":
            self._send(200, _read_index(), "text/html; charset=utf-8")
            return
        if path.startswith("/api/") or path == "/health":
            from scalper.api import serve
            serve(self)
            return
        # static assets from public/
        rel = path.lstrip("/")
        candidate = os.path.normpath(os.path.join(PUBLIC, rel))
        if rel and os.path.isfile(candidate) and candidate.startswith(PUBLIC):
            ctype = "application/javascript" if rel.endswith(".js") else "text/plain"
            with open(candidate, "r", encoding="utf-8") as fh:
                self._send(200, fh.read(), ctype)
            return
        self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            from scalper.api import serve
            serve(self)
            return
        self._send(404, json.dumps({"error": "not found"}))


def main():
    global MT5_MODE
    parser = argparse.ArgumentParser(description="Chartovix scalping system")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--mt5", action="store_true", help="connect to a local MetaTrader 5 terminal")
    args = parser.parse_args()

    if args.mt5:
        ok, msg = mt5_bridge.initialize()
        MT5_MODE = ok
        print(f"MetaTrader 5: {msg}")

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"chartovix scalper v{__version__} running at http://{args.host}:{args.port}")
    print(f"  mode: {'MT5 live' if MT5_MODE else 'paper (simulated)'}")
    print("  dashboard: /   api: /api/status /api/market /api/live /api/backtest /api/settings")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down…")
    finally:
        mt5_bridge.shutdown()


if __name__ == "__main__":
    main()
