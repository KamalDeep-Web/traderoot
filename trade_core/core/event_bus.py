from __future__ import annotations

"""Adapter shim: provide the legacy trade_core EventBus API while
delegating to the canonical asyncio-based EventBus in `traderoot`.

This adapter maintains backward compatibility for modules that use
string-typed events (e.g. `TICK_EVENT`) while publishing mapped
dataclass events to the async `traderoot` EventBus so the live stack
can consume the same traffic.
"""

from typing import Callable, Dict, List, Any
import threading
from datetime import datetime

# expose legacy string constants for compatibility
TICK_EVENT = "TICK_EVENT"
CANDLE_EVENT = "CANDLE_EVENT"
SIGNAL_EVENT = "SIGNAL_EVENT"
ORDER_EVENT = "ORDER_EVENT"
FILL_EVENT = "FILL_EVENT"


class _Adapter:
    """Adapter implementing legacy subscribe/publish but delegating to
    `traderoot.events.event_bus.EventBus` for async delivery.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: Dict[str, List[Callable[[Any], None]]] = {}
        # lazy import of canonical async bus
        self._async_bus = None

    def _ensure_async_bus(self):
        if self._async_bus is None:
            try:
                from traderoot.events.event_bus import EventBus as AsyncEventBus

                # module-scoped singleton
                if not hasattr(_Adapter, "_global_async_bus") or getattr(_Adapter, "_global_async_bus") is None:
                    setattr(_Adapter, "_global_async_bus", AsyncEventBus())
                self._async_bus = getattr(_Adapter, "_global_async_bus")
            except Exception:
                self._async_bus = None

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
        """Publish to legacy subscribers (sync) and also propagate to
        the canonical async EventBus as appropriate mapped dataclasses.
        """
        # 1) call legacy handlers synchronously
        with self._lock:
            handlers = list(self._subscribers.get(event_type, []))

        for h in handlers:
            try:
                h(data)
            except Exception:
                try:
                    import logging

                    logging.getLogger(__name__).exception("Legacy event handler raised for %s", event_type)
                except Exception:
                    pass

        # 2) propagate to async bus if available
        try:
            # lazy load and guard against missing module
            self._ensure_async_bus()
            if self._async_bus is None:
                return

            # map legacy string events to traderoot dataclasses
            from traderoot.events.events import MarketDataEvent, SignalEvent, OrderEvent, FillEvent

            if event_type in (TICK_EVENT, CANDLE_EVENT):
                # data expected to be dict-like: {symbol, price, timestamp}
                try:
                    ts = data.get("timestamp") if isinstance(data, dict) else None
                except Exception:
                    ts = None
                try:
                    # ensure timestamp is a datetime where possible
                    if isinstance(ts, (int, float)):
                        ts = datetime.fromtimestamp(float(ts))
                except Exception:
                    ts = None
                try:
                    mde = MarketDataEvent(symbol=data.get("symbol") if isinstance(data, dict) else getattr(data, "symbol", ""), price=float(data.get("price") if isinstance(data, dict) else getattr(data, "price", 0.0)), timestamp=ts or datetime.utcnow())
                    self._async_bus.publish(mde)
                except Exception:
                    pass
            elif event_type == SIGNAL_EVENT:
                try:
                    se = SignalEvent(orders=data if isinstance(data, list) or isinstance(data, dict) else getattr(data, "orders", []))
                    self._async_bus.publish(se)
                except Exception:
                    pass
            elif event_type == ORDER_EVENT:
                try:
                    oe = OrderEvent(order=data if isinstance(data, dict) else getattr(data, "order", {}))
                    self._async_bus.publish(oe)
                except Exception:
                    pass
            elif event_type == FILL_EVENT:
                try:
                    # data expected: dict with order_id,symbol,filled_qty,fill_price,timestamp
                    ts = None
                    try:
                        ts = data.get("timestamp") if isinstance(data, dict) else getattr(data, "timestamp", None)
                    except Exception:
                        ts = None
                    fe = FillEvent(order_id=(data.get("order_id") if isinstance(data, dict) else getattr(data, "order_id", "")), symbol=(data.get("symbol") if isinstance(data, dict) else getattr(data, "symbol", "")), quantity=float(data.get("filled_qty", data.get("quantity", 0.0)) if isinstance(data, dict) else getattr(data, "filled_qty", getattr(data, "quantity", 0.0))), price=float(data.get("fill_price", data.get("price", 0.0)) if isinstance(data, dict) else getattr(data, "fill_price", getattr(data, "price", 0.0))), timestamp=(ts if isinstance(ts, datetime) else datetime.utcnow()))
                    self._async_bus.publish(fe)
                except Exception:
                    pass
        except Exception:
            # don't let propagation failures interfere with legacy semantics
            return


# module-level singleton adapter
_default_bus: _Adapter | None = None


def get_event_bus() -> _Adapter:
    global _default_bus
    if _default_bus is None:
        _default_bus = _Adapter()
    return _default_bus
