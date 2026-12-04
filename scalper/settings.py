"""Settings defaults, bounds and validation for the scalping system."""

DEFAULTS = {
    # --- account -----------------------------------------------------------
    "account_balance": 10000.0,      # starting equity, USD
    # --- risk management ----------------------------------------------------
    "risk_per_trade": 0.5,           # % of equity risked per trade
    "daily_loss_limit": 2.0,         # % of equity — halt trading for the UTC day
    "max_daily_trades": 8,           # entry cap per UTC day
    "max_open_positions": 3,         # concurrent positions
    "max_drawdown": 5.0,             # % from peak equity — kill switch
    "cooldown_bars": 5,              # bars to wait after a losing trade
    # --- strategy ----------------------------------------------------------
    "symbols": ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "GBPJPY"],
    "timeframe": "M5",
    "session": "ny",                 # asian | london | ny | london_ny | all
    "ema_fast": 9,
    "ema_slow": 21,
    "rsi_period": 14,
    "rsi_min": 45.0,                 # short entries need RSI in [rsi_min, 50]
    "rsi_max": 70.0,                 # long entries need RSI in [50, rsi_max]
    "atr_period": 14,
    "atr_mult_sl": 1.5,              # stop-loss distance = mult x ATR
    "atr_min_mult": 0.25,            # skip dead markets
    "atr_max_mult": 3.0,             # skip news spikes / chaos
    "rr_ratio": 1.0,                 # take-profit = rr_ratio x stop distance
    "time_stop_bars": 60,            # close after N bars regardless
    "max_spread_mult": 1.0,          # multiplier on each symbol's max spread
    # --- execution ---------------------------------------------------------
    "magic": 20261204,               # MT5 magic number
    "commission_per_lot": 0.0,       # USD round-trip commission per lot
    "enabled": True,
}

BOUNDS = {
    "account_balance": (100.0, 10_000_000.0),
    "risk_per_trade": (0.05, 5.0),
    "daily_loss_limit": (0.1, 20.0),
    "max_daily_trades": (1, 50),
    "max_open_positions": (1, 10),
    "max_drawdown": (0.5, 30.0),
    "cooldown_bars": (0, 100),
    "ema_fast": (2, 50),
    "ema_slow": (5, 200),
    "rsi_period": (2, 50),
    "rsi_min": (5.0, 50.0),
    "rsi_max": (50.0, 95.0),
    "atr_period": (2, 50),
    "atr_mult_sl": (0.3, 6.0),
    "atr_min_mult": (0.0, 5.0),
    "atr_max_mult": (1.0, 20.0),
    "rr_ratio": (0.2, 6.0),
    "time_stop_bars": (1, 500),
    "max_spread_mult": (0.2, 5.0),
    "commission_per_lot": (0.0, 100.0),
}

SESSIONS = {
    "asian": (0, 8),
    "london": (7, 12),
    "ny": (12, 20),
    "london_ny": (7, 20),
    "all": (0, 24),
}

_TYPE = {
    "account_balance": float, "risk_per_trade": float, "daily_loss_limit": float,
    "max_daily_trades": int, "max_open_positions": int, "max_drawdown": float,
    "cooldown_bars": int, "ema_fast": int, "ema_slow": int, "rsi_period": int,
    "rsi_min": float, "rsi_max": float, "atr_period": int, "atr_mult_sl": float,
    "atr_min_mult": float, "atr_max_mult": float, "rr_ratio": float,
    "time_stop_bars": int, "max_spread_mult": float, "magic": int,
    "commission_per_lot": float,
}


def merge_settings(params=None):
    """Merge request params over DEFAULTS with type coercion + clamping."""
    s = dict(DEFAULTS)
    errors = []
    params = params or {}
    for key, raw in params.items():
        if key not in DEFAULTS:
            continue
        if key == "symbols":
            syms = [x.strip().upper() for x in str(raw).split(",") if x.strip()]
            if syms:
                s["symbols"] = syms
            continue
        if key == "session":
            val = str(raw).lower()
            if val in SESSIONS:
                s["session"] = val
            else:
                errors.append(f"session must be one of {list(SESSIONS)}")
            continue
        if key == "timeframe":
            s["timeframe"] = str(raw).upper()
            continue
        if key == "enabled":
            s["enabled"] = str(raw).lower() in ("1", "true", "yes", "on")
            continue
        conv = _TYPE.get(key)
        if conv is None:
            continue
        try:
            val = conv(raw)
        except (TypeError, ValueError):
            errors.append(f"{key} must be a {conv.__name__}")
            continue
        lo, hi = BOUNDS.get(key, (None, None))
        if lo is not None:
            val = max(lo, min(hi, val))
        s[key] = val
    if s["ema_fast"] >= s["ema_slow"]:
        s["ema_fast"] = max(2, s["ema_slow"] - 1)
        errors.append("ema_fast must be < ema_slow — adjusted")
    if s["rsi_min"] >= s["rsi_max"]:
        s["rsi_min"], s["rsi_max"] = 45.0, 70.0
        errors.append("rsi_min must be < rsi_max — reset to defaults")
    return s, errors
