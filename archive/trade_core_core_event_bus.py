"""Archived original trade_core/core/event_bus.py

Preserved for reference before replacing with unified adapter.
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
        with self._lock:
            self._subscribers.setdefault(event_type, []).append(handler)

    def unsubscribe(self, event_type: str, handler: Callable[[Any], None]) -> None:
        with self._lock:
            handlers = self._subscribers.get(event_type)
            if not handlers:
                return
            try:
                handlers.remove(handler)
            except ValueError:
                pass

    def publish(self, event_type: str, data: Any) -> None:
        with self._lock:
            handlers = list(self._subscribers.get(event_type, []))

        for h in handlers:
            try:
                h(data)
            except Exception:
                try:
                    import logging

                    logging.getLogger(__name__).exception("Event handler raised for %s", event_type)
                except Exception:
                    pass


# Module-level default bus (archived)
_default_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    global _default_bus
    if _default_bus is None:
        _default_bus = EventBus()
    return _default_bus
