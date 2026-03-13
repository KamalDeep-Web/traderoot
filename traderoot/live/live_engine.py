"""LiveEngine: simple real-time trading engine for Phase-E prototypes.

This lightweight engine drives a `market_stream` source, forwards bars to
the provided `strategy` (implements `Strategy`), and executes returned order
dicts via the provided `broker`. Executions are recorded to the `ledger`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional
import uuid


class LiveEngine:
    """Minimal live trading loop implementation for demos and paper trading.

    Args:
        strategy: Strategy instance implementing `on_bar`.
        market_stream: Iterable that yields bar dicts with `timestamp`, `symbol`, `price`.
        broker: Broker-like object implementing `place_order`.
        ledger: TradeLedger-like object to record trades and equity.
    """

    def __init__(self, strategy: Any, market_stream: Iterable[dict], broker: Any, ledger: Any, risk_engine: Optional[Any] = None) -> None:
        self.strategy = strategy
        self.market_stream = market_stream
        self.broker = broker
        self.ledger = ledger
        self.risk_engine = risk_engine
        self._running = False
        # event bus will be created when run() is invoked
        self.event_bus = None

    def run(self, max_steps: int | None = None) -> None:
        """Run the engine loop consuming bars from `market_stream`.

        This method is synchronous and intended for simple demos and tests.
        """
        # initialize event bus and register components
        from traderoot.events.event_bus import EventBus
        from traderoot.live.strategy_runner import StrategyRunner
        from traderoot.live.order_router import OrderRouter
        from traderoot.monitor.portfolio_monitor import PortfolioMonitor

        self.event_bus = EventBus()

        # if strategy is a runner or supports registration, register it
        try:
            if isinstance(self.strategy, StrategyRunner):
                self.strategy.register(self.event_bus)
            else:
                # wrap single strategy into runner
                sr = StrategyRunner(strategies=[self.strategy])
                sr.register(self.event_bus)
        except Exception:
            pass

        # register risk engine
        try:
            if self.risk_engine is not None and hasattr(self.risk_engine, "register"):
                self.risk_engine.register(self.event_bus)
        except Exception:
            pass

        # register order router
        try:
            orouter = OrderRouter(self.broker)
            orouter.register(self.event_bus)
        except Exception:
            orouter = None

        # register portfolio monitor
        try:
            pm = PortfolioMonitor()
            pm.register(self.event_bus, ledger=self.ledger)
        except Exception:
            pm = None

        # start streaming and let event-driven components process events
        # market_stream.start_stream will publish MarketDataEvent to the event bus
        self._running = True
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            coro = self.market_stream.start_stream(event_bus=self.event_bus, interval=0.0)
            loop.run_until_complete(coro)
        finally:
            loop.close()

    def stop(self) -> None:
        self._running = False

