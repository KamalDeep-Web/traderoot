"""Run the trading engine locally using real or simulated ticks.

Responsibilities:
- Initialize data feed adapter, execution adapter, and TradingEngine
- Connect adapters to the engine
- Start the data feed loop (or simulate ticks)
- Print logs for ticks, candles, signals, and orders

Usage:
    python scripts/run_engine.py [--simulate]
"""
from __future__ import annotations

import argparse
import logging
import signal
import sys
import time
from datetime import datetime, timezone


def _setup_logging():
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler.setFormatter(fmt)
    root.handlers[:] = [handler]


def _wrap_execution_adapter():
    try:
        from trade_core.execution import execution_adapter as ea
    except Exception:
        ea = None

    if ea is None:
        logging.getLogger(__name__).warning("Execution adapter not available")
        return None

    orig = getattr(ea, "place_order_placeholder", None)

    def wrapped(order):
        print(f"[EXECUTOR] Placing order: {order}")
        res = orig(order) if orig else {"status": "no-op"}
        print(f"[EXECUTOR] Response: {res}")
        return res

    if orig:
        setattr(ea, "place_order_placeholder", wrapped)
    return ea


def _simulate_ticks(engine, symbol: str = "SIM", interval: float = 0.5):
    price = 100.0
    i = 0
    print("Starting simulated tick stream (Ctrl-C to stop)")
    try:
        while True:
            ts = datetime.now(timezone.utc)
            tick = {"symbol": symbol, "price": price + (i % 5), "volume": 1.0, "timestamp": ts}
            logging.getLogger(__name__).info("SIM TICK %s", tick)
            try:
                engine.receive_tick(tick)
            except Exception:
                logging.getLogger(__name__).exception("Engine raised while processing tick")
            i += 1
            time.sleep(interval)
    except KeyboardInterrupt:
        print("Simulation stopped by user")


def main() -> None:
    _setup_logging()

    parser = argparse.ArgumentParser()
    parser.add_argument("--simulate", action="store_true", help="Force simulated ticks instead of real feed")
    args = parser.parse_args()

    # Initialize adapters and engine
    from trade_core.data_feed import feed_adapter

    # ensure execution adapter prints orders
    _wrap_execution_adapter()

    engine = feed_adapter.get_trading_engine()
    if engine is None:
        logging.getLogger(__name__).info("No engine registered; initializing default engine")
        engine = feed_adapter.initialize_default_engine()

    # attempt to start real feed unless simulate requested
    if not args.simulate:
        logging.getLogger(__name__).info("Starting data feed (real)")
        try:
            report = feed_adapter.start_feed()
            logging.getLogger(__name__).info("Feed start report: %s", report)
            status = report.get("websocket_status")
            if status != "connected":
                logging.getLogger(__name__).warning("Feed not connected (status=%s); falling back to simulate", status)
                _simulate_ticks(engine)
            else:
                logging.getLogger(__name__).info("Feed connected — running until interrupted (Ctrl-C)")
                # keep main thread alive while websocket runs in background
                def _sig_handler(signum, frame):
                    logging.getLogger(__name__).info("Shutting down on signal %s", signum)
                    sys.exit(0)

                signal.signal(signal.SIGINT, _sig_handler)
                signal.signal(signal.SIGTERM, _sig_handler)
                while True:
                    time.sleep(1)
        except KeyboardInterrupt:
            logging.getLogger(__name__).info("Interrupted by user")
    else:
        _simulate_ticks(engine)


if __name__ == "__main__":
    main()
