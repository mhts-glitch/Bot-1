"""MetaTrader 5 live agent — run the Chartovix strategy on a real terminal.

    python3 mt5_agent.py            # dry run: log signals + would-be orders
    python3 mt5_agent.py --live     # place real orders (demo account first!)

Requirements: Windows, the ``MetaTrader5`` python package, and a terminal that
is logged in (Exness or any broker). The agent never runs with real orders
unless ``--live`` is passed explicitly.
"""
import argparse
import sys
import time
from datetime import datetime, timezone

from scalper import market, mt5_bridge
from scalper.indicators import compute_indicators
from scalper.settings import DEFAULTS, merge_settings
from scalper.strategy import evaluate_signal

POLL_SECONDS = 5


def log(msg):
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Chartovix MT5 agent")
    parser.add_argument("--live", action="store_true", help="place real orders (default: dry run)")
    parser.add_argument("--login", type=int, default=None)
    parser.add_argument("--password", default=None)
    parser.add_argument("--server", default=None)
    parser.add_argument("--days", type=int, default=3, help="bars of history to keep per symbol")
    args = parser.parse_args()

    ok, msg = mt5_bridge.initialize(login=args.login, password=args.password, server=args.server)
    if not ok:
        log(f"MT5 init failed: {msg}")
        return 1
    log(f"MT5 connected ({msg}). mode={'LIVE' if args.live else 'DRY RUN'}")

    settings = dict(DEFAULTS)
    settings["enabled"] = True
    magic = settings["magic"]
    bars = {}
    try:
        while True:
            now = time.time()
            for sym in settings["symbols"]:
                rates = mt5_bridge.rates(sym, "M5", args.days * 288)
                if rates:
                    bars[sym] = rates
                    continue
                # terminal has no data for this symbol — fall back to simulation
                bars[sym] = market.get_bars(sym, args.days, now)

            for sym in settings["symbols"]:
                bl = bars[sym]
                if len(bl) < 40:
                    continue
                ind = compute_indicators(bl, settings)
                sig = evaluate_signal(sym, bl, ind, len(bl) - 1, settings)
                if not sig:
                    continue
                existing = [p for p in mt5_bridge.positions()
                            if p["symbol"] == sym and p["magic"] == magic]
                if existing:
                    log(f"{sym}: {sig['side']} signal but position #{existing[0]['ticket']} open")
                    continue
                atr = sig["atr"]
                sl_dist = max(atr * settings["atr_mult_sl"], market.SYMBOLS[sym]["min_sl"])
                sl = sig["price"] - sig["direction"] * sl_dist
                tp = sig["price"] + sig["direction"] * sl_dist * settings["rr_ratio"]
                risk = float(settings["account_balance"]) * settings["risk_per_trade"] / 100.0
                usd = market.usd_per_unit(sym, sig["price"])
                lots = max(0.01, round(risk / (sl_dist * usd), 2))
                if args.live:
                    done, note = mt5_bridge.market_order(sym, sig["side"], lots, sl, tp, magic)
                    log(f"{sym}: {sig['side']} {lots} @ market SL {sl:.5g} TP {tp:.5g} -> {note}")
                else:
                    log(f"{sym}: would {sig['side']} {lots} @ {sig['price']:.5g} "
                        f"SL {sl:.5g} TP {tp:.5g} | {sig['reasons'][0]}")
            time.sleep(POLL_SECONDS)
    except KeyboardInterrupt:
        log("stopped")
    finally:
        mt5_bridge.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
