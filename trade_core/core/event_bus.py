"""Simple thread-safe event bus for TradeRoot.

Provides subscribe/unsubscribe/publish functionality using only standard library.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Any
import threading

# Event type constants
TICK_EVENT = "TICK_EVENT"
CANDLE_EVENT = "CANDLE_EVENT"
SIGNAL_EVENT = "SIGNAL_EVENT"
ORDER_EVENT = "ORDER_EVENT"
FILL_EVENT = "FILL_EVENT"


class EventBus:
    """Thread-safe event bus that allows multiple subscribers per event."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: Dict[str, List[Callable[[Any], None]]] = {}

    def subscribe(self, event_type: str, handler: Callable[[Any], None]) -> None:
        """Subscribe a handler to an event type."""
        with self._lock:
            self._subscribers.setdefault(event_type, []).append(handler)

    def unsubscribe(self, event_type: str, handler: Callable[[Any], None]) -> None:
        """Unsubscribe a handler from an event type."""
        with self._lock:
            handlers = self._subscribers.get(event_type)
            if not handlers:
                return
            try:
                handlers.remove(handler)
            except ValueError:
                pass

    def publish(self, event_type: str, data: Any) -> None:
        """Publish data to all handlers subscribed to event_type.

        Handlers are invoked in the publisher's thread. The subscriber list is
        copied under lock to allow concurrent subscribe/unsubscribe.
        """
        with self._lock:
            handlers = list(self._subscribers.get(event_type, []))

        for h in handlers:
            try:
                h(data)
            except Exception:
                # Keep publishing even if one handler fails
                try:
                    # attempt to provide some minimal feedback
                    import logging

                    logging.getLogger(__name__).exception("Event handler raised for %s", event_type)
                except Exception:
                    pass


# Module-level default bus
_default_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    global _default_bus
    if _default_bus is None:
        _default_bus = EventBus()
    return _default_bus
