"""Strategy runner for live trading.

Manages lifecycle of strategy instances and exposes a simple `on_market_data`
handler used by the LiveTradingEngine. Multiple strategies can be registered
and driven from a single event source.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional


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

    def on_market_data(self, bar: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Dispatch a market bar to all strategies and collect orders.

        Returns a flat list of orders produced by strategies.
        """
        orders: List[Dict[str, Any]] = []
        for s in self.strategies:
            try:
                res = s.on_bar(bar)
                if res:
                    if isinstance(res, list):
                        orders.extend(res)
                    else:
                        orders.append(res)
            except Exception:
                continue
        return orders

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

        def _handler(event: MarketDataEvent) -> None:
            bar = {"timestamp": event.timestamp, "symbol": event.symbol, "price": event.price}
            orders = self.on_market_data(bar)
            if orders:
                try:
                    se = SignalEvent(orders=orders)
                    event_bus.publish(se)
                except Exception:
                    pass

        event_bus.subscribe(MarketDataEvent, _handler)
