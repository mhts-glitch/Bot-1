"""Chartovix scalping system — core package.

A transparent, deterministic forex scalping engine:
  * market   — seeded M5 market simulator + feed abstraction (no API keys)
  * indicators — EMA / RSI / ATR
  * strategy — pullback-scalp signal logic (session, spread, volatility filters)
  * engine   — backtest, live state, position sizing, risk management
  * mt5_bridge — optional MetaTrader 5 connector (paper mode fallback)
  * api      — shared request dispatcher used by app.py and the Vercel functions
"""

__version__ = "1.0.0"
