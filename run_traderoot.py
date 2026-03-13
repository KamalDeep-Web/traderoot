"""Project entrypoint to run TradeRoot LiveEngine.

Usage: python run_traderoot.py [--config PATH] [--steps N]

This script composes the available components (MarketDataStream, PaperBroker,
PortfolioAllocator, StrategyConfigLoader) and starts `LiveEngine`.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
from pathlib import Path


def _setup_logging():
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler.setFormatter(fmt)
    root.handlers[:] = [handler]


def main() -> None:
    _setup_logging()

    # initialize metrics exporter if available
    try:
        from traderoot.metrics.metrics_collector import initialize_metrics

        initialize_metrics()
    except Exception:
        pass

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", help="Path to strategy YAML config", default="strategies.yaml")
    parser.add_argument("--steps", type=int, help="Max market steps to run (demo)", default=10)
    parser.add_argument("--capital", type=float, help="Total capital for PortfolioAllocator", default=100000.0)
    args = parser.parse_args()

    # import local modules
    try:
        from traderoot.live.live_engine import LiveEngine
        from traderoot.data_feed.market_stream import MarketDataStream
        from traderoot.brokers.paper_broker import PaperBroker
        from traderoot.research.trade_ledger import TradeLedger
        from traderoot.portfolio.portfolio_allocator import PortfolioAllocator
        from traderoot.live.strategy_config_loader import load_config
        from traderoot.live.strategy_manager import StrategyManager
    except Exception as exc:
        logging.getLogger(__name__).exception("Failed to import core modules: %s", exc)
        return

    # prepare market stream (simulated) and demo bars
    mds = MarketDataStream()
    # default simple price walk for demo usage
    try:
        mds.load_price_walk(symbol="DEMO", start_price=100.0, steps=max(1, args.steps), vol=1.0, seed=42)
    except Exception:
        pass

    # setup broker and ledger
    broker = PaperBroker()
    ledger = TradeLedger(initial_capital=args.capital) if hasattr(TradeLedger, '__init__') else None

    # portfolio allocator
    allocator = PortfolioAllocator(args.capital)

    # StrategyManager will be used to register strategies
    sm = StrategyManager(allocator=allocator)

    # attempt to load strategies from config
    config_path = Path(args.config)
    registered = 0
    if config_path.exists():
        try:
            logging.getLogger(__name__).info("Loading strategies from %s", str(config_path))
            registered = load_config(str(config_path), sm)
        except Exception:
            logging.getLogger(__name__).exception("Failed to load strategy config")

    strategies = []
    if registered > 0:
        for name in sm.list_strategies():
            # retrieve underlying instance by name if StrategyManager stores it
            try:
                # StrategyManager keeps internal registry; access private dict
                inst = getattr(sm, '_strategies', {}).get(name)
                if inst is not None:
                    strategies.append(inst)
            except Exception:
                continue

    # fallback: simple TestStrategy if no strategies found
    if not strategies:
        try:
            from traderoot.research.strategy import Strategy

            class TestStrategy(Strategy):
                def __init__(self, **p):
                    super().__init__(**p)
                    self.count = 0

                def on_bar(self, bar):
                    self.count += 1
                    if self.count == 1:
                        return [{"symbol": bar.get("symbol"), "side": "BUY", "qty": 1.0, "price": bar.get("price")}]
                    return None

            strategies = [TestStrategy()]
            logging.getLogger(__name__).info("No config found — using TestStrategy demo")
        except Exception:
            logging.getLogger(__name__).exception("Failed to instantiate TestStrategy")

    # instantiate engine
    engine = LiveEngine(strategies=strategies, market_stream=mds, broker=broker, ledger=ledger, portfolio_allocator=allocator)

    # run engine
    try:
        asyncio.run(engine.run(max_steps=args.steps))
    except Exception:
        logging.getLogger(__name__).exception("LiveEngine raised an exception")


if __name__ == "__main__":
    main()
