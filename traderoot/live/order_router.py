from __future__ import annotations

from typing import Any, Dict
import asyncio


class OrderRouter:
    """Route validated orders to a broker adapter."""

    def __init__(self, broker: Any) -> None:
        self.broker = broker

    async def route(self, order: Dict[str, Any]) -> Dict[str, Any]:
        """Asynchronously route order to broker and return broker response."""
        # support both sync and async broker.submit_order implementations
        fn = getattr(self.broker, "submit_order", None) or getattr(self.broker, "place_order", None)
        if fn is None:
            raise RuntimeError("Broker does not expose submit_order/place_order")

        if asyncio.iscoroutinefunction(fn):
            resp = await fn(order)
        else:
            # run sync call in threadpool
            loop = asyncio.get_event_loop()
            resp = await loop.run_in_executor(None, lambda: fn(order))
        return resp
