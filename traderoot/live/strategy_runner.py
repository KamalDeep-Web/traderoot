"""Strategy runner for live trading.

Manages lifecycle of strategy instances and exposes a simple `on_market_data`
handler used by the LiveTradingEngine. Multiple strategies can be registered
and driven from a single event source.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional
import asyncio


class StrategyRunner:
    """Manage one or more strategy instances and dispatch market data to them."""

    def __init__(self, strategies: Optional[Iterable[Any]] = None) -> None:
        self.strategies: List[Any] = list(strategies) if strategies is not None else []

    def initialize_strategies(self) -> None:
        for s in self.strategies:
            try:
                if hasattr(s, "on_start"):
                    s.on_start()
            except Exception:
                pass

    async def _invoke_strategy(self, s: Any, bar: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
        try:
            # prefer `on_market_data` interface from BaseStrategy; fallback to `on_bar` for backwards compatibility
            if asyncio.iscoroutinefunction(getattr(s, "on_market_data", None)):
                res = await s.on_market_data(bar)
            elif asyncio.iscoroutinefunction(getattr(s, "on_bar", None)):
                res = await s.on_bar(bar)
            else:
                # call synchronously (strategies should be fast); avoid executor complexity in tests
                if hasattr(s, "on_market_data"):
                    res = s.on_market_data(bar)
                else:
                    res = s.on_bar(bar)
            try:
                print(f"[StrategyRunner] strategy {getattr(s,'__class__',None).__name__} returned {res}")
            except Exception:
                pass
            if res:
                # normalize to list
                return res if isinstance(res, list) else [res]
        except Exception:
            return None

    async def on_market_data(self, bar: Dict[str, Any]) -> None:
        """Async handler that dispatches `bar` to all strategies concurrently.

        Each strategy's returned orders (if any) are published as a separate
        `SignalEvent` by this runner's registered event bus.
        """
        from traderoot.events.events import SignalEvent

        # concurrently invoke all strategies
        tasks = [self._invoke_strategy(s, bar) for s in self.strategies]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # for each strategy result, publish a SignalEvent with that strategy's orders
        for res in results:
            if isinstance(res, Exception) or res is None:
                continue
            # res is a list of order dicts
            try:
                try:
                    print(f"[StrategyRunner] preparing to publish SignalEvent; _event_bus_present={hasattr(self,'_event_bus') and self._event_bus is not None}")
                except Exception:
                    pass
                se = SignalEvent(orders=res)
                # event_bus may be injected when register() is called
                if hasattr(self, "_event_bus") and self._event_bus is not None:
                    try:
                        print(f"[StrategyRunner] publishing SignalEvent for {len(res)} orders")
                    except Exception:
                        pass
                    self._event_bus.publish(se)
            except Exception:
                continue

    async def execute_scheduled(self, scheduler: Any) -> None:
        """Execute all scheduled (strategy, bar) pairs from the provided scheduler.

        This pops tasks from the scheduler and invokes the strategy, publishing
        SignalEvent for each resulting order list as in `on_market_data`.
        """
        from traderoot.events.events import SignalEvent

        from traderoot.monitor.event_metrics import METRICS
        import time

        while True:
            item = scheduler.pop_next() if scheduler is not None else None
            if item is None:
                break
            strategy, bar = item
            try:
                start = time.time()
                res = await self._invoke_strategy(strategy, bar)
                duration_ms = int(max(0.0, (time.time() - start) * 1000.0))
                try:
                    METRICS.incr("scheduler_wait_ms", duration_ms)
                except Exception:
                    pass
                if not res:
                    continue
                se = SignalEvent(orders=res)
                if hasattr(self, "_event_bus") and self._event_bus is not None:
                    self._event_bus.publish(se)
            except Exception:
                continue

    def shutdown(self) -> None:
        for s in self.strategies:
            try:
                if hasattr(s, "on_finish"):
                    s.on_finish()
            except Exception:
                pass

    def register(self, event_bus: Any) -> None:
        """Register to MarketDataEvent and publish SignalEvent when strategies emit orders."""
        from traderoot.events.events import MarketDataEvent, SignalEvent
        # store event_bus for publishing inside async handlers
        self._event_bus = event_bus

        # inject event_bus into strategies that accept it
        for s in self.strategies:
            try:
                if hasattr(s, "set_event_bus"):
                    s.set_event_bus(event_bus)
                else:
                    setattr(s, "bus", event_bus)
            except Exception:
                pass

        async def _handler(event: MarketDataEvent) -> None:
            bar = {"timestamp": event.timestamp, "symbol": event.symbol, "price": event.price}
            try:
                # debug: indicate market data received
                print(f"[StrategyRunner] received market data for {bar.get('symbol')} at {bar.get('timestamp')}")
            except Exception:
                pass
            await self.on_market_data(bar)

        event_bus.subscribe(MarketDataEvent, _handler)
        try:
            # debug: report subscriber registration
            cnt = len(getattr(event_bus, "subscribers", {}).get(MarketDataEvent, []))
            print(f"[StrategyRunner] registered handler for MarketDataEvent, total={cnt}")
        except Exception:
            pass
