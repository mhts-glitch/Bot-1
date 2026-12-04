"""Vercel serverless function: GET /api/backtest?days=30"""
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scalper.api import options, serve  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        serve(self)

    def do_POST(self):
        serve(self)

    def do_OPTIONS(self):
        options(self)
