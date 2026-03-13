from __future__ import annotations

from typing import Any, Dict, Optional
import logging

from traderoot.events.events import SignalEvent


class BaseStrategy:
    """Base strategy class all strategies should inherit from.

    Strategies must implement `on_market_data(event)` and must NOT place
    orders directly. Use `generate_signal()` to emit a `SignalEvent`.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None, event_bus: Optional[Any] = None) -> None:
        self.config = config or {}
        self.bus = event_bus
        self.logger = logging.getLogger(f"traderoot.strategy.{self.__class__.__name__}")

    def set_event_bus(self, event_bus: Any) -> None:
        self.bus = event_bus

    def on_market_data(self, event: Any) -> None:
        """Handle incoming market data event. Override in subclass.

        Should return a single order dict or list of orders (or None).
        """
        raise NotImplementedError()

    def generate_signal(self, orders: list | dict) -> None:
        """Publish a SignalEvent for the provided order(s).

        `orders` can be a single order dict or a list of order dicts.
        """
        if self.bus is None:
            self.logger.warning("EventBus not set on strategy; cannot publish signal")
            return
        payload = orders if isinstance(orders, list) else [orders]
        try:
            self.bus.publish(SignalEvent(orders=payload))
            self.logger.info("Signal emitted", extra={"orders": payload})
        except Exception:
            self.logger.exception("Failed to publish SignalEvent")
