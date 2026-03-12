"""Run a replay demo using the sample dataset and EMACrossStrategy.

Prints performance summary at the end.
"""
from __future__ import annotations

import os
import logging

import sys
import os

# Ensure project root is on sys.path when run as a script
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from trade_core.core.event_bus import get_event_bus, TICK_EVENT
from trade_core.backtest.replay_engine import ReplayEngine
from trade_core.engine.trading_engine import TradingEngine
from trade_core.market.candle_builder import CandleBuilder
from trade_core.signals.signal_engine import SignalEngine
from trade_core.signals.strategies.ema_cross_strategy import EMACrossStrategy
from trade_core.portfolio.portfolio_manager import PortfolioManager
from trade_core.risk.risk_manager import RiskManager
from trade_core.analytics.performance import PerformanceTracker


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--debug-replay", action="store_true", help="Enable step-mode debug replay")
    parser.add_argument("--max-ticks", type=int, default=None, help="Limit number of ticks to replay")
        parser.add_argument(
            "--force-close-ticks",
            type=int,
            default=0,
            help="Force candle close after N ticks when timestamps do not advance",
        )
    parser.add_argument("--candle-seconds", type=int, default=60, help="Candle timeframe in seconds for replay (small values create more candles)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.debug_replay else logging.INFO)

    csv_path = os.path.join('data', 'sample_data.csv')
    if not os.path.exists(csv_path):
        print(f"Sample data not found at {csv_path}")
        return

    bus = get_event_bus()

    # performance tracker subscribes to events
    perf = PerformanceTracker()

    # build engine (force-close after N ticks to ensure candles during replay)
        cb = CandleBuilder(timeframe_seconds=args.candle_seconds, force_close_after_ticks=(args.force_close_ticks or 10))
    # Use smaller EMA windows for demo to generate signals faster (demo-only tweak)
    strat = EMACrossStrategy(short_window=2, long_window=4)
    sig = SignalEngine(strat)
    port = PortfolioManager(starting_cash=10000.0)
    risk = RiskManager(max_position_size=1000, allow_short=False)
    engine = TradingEngine(cb, sig, risk, port, default_order_quantity=1.0)

    # subscribe engine to ticks
    bus.subscribe(TICK_EVENT, engine.receive_tick)

    # run replay (debug -> step mode)
    mode = 'step' if args.debug_replay else 'accelerated'
    replay = ReplayEngine(event_bus=bus, mode=mode, speed=20.0, portfolio=port, debug=args.debug_replay, max_ticks=args.max_ticks)
    replay.run(csv_path, background=False)

    print('\nReplay finished.\n')
    perf.print_summary()

    # print diagnostic counters from metrics
    try:
        from trade_core.monitoring.metrics import get_metrics

        m = get_metrics()
        snap = m.snapshot()
        print('\nDiagnostics:')
        print('  ticks_processed:', snap.get('ticks_received'))
        print('  candles_created:', snap.get('candles_closed'))
        print('  signals_generated:', snap.get('signals_generated'))
        print('  orders_sent:', snap.get('orders_sent'))
    except Exception:
        print('Failed to read metrics snapshot')


if __name__ == '__main__':
    main()
