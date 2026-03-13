from __future__ import annotations

from typing import Any, Dict
import asyncio


class OrderRouter:
    """Route validated orders to a broker adapter."""
    def __init__(self, broker: Any, risk_manager: Any | None = None) -> None:
        self.broker = broker
        self.risk_manager = risk_manager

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

    def register(self, event_bus: Any) -> None:
        """Subscribe to OrderEvent and route to broker, publishing FillEvent on fills."""
        from traderoot.events.events import OrderEvent, FillEvent
        import datetime

        async def _handle_order(event: OrderEvent) -> None:
            order = event.order
            try:
                print(f"[OrderRouter] routing order for {order.get('symbol')} {order.get('side')} qty={order.get('quantity')}")
            except Exception:
                pass

            # perform risk validation if available
            try:
                if self.risk_manager is not None:
                    allowed = True
                    try:
                        allowed = bool(self.risk_manager.validate_order(order))
                    except Exception:
                        allowed = False
                    if not allowed:
                        # publish a RiskRejectEvent to the bus for visibility
                        from traderoot.events.events import RiskRejectEvent

                        try:
                            event_bus.publish(RiskRejectEvent(order=order, reason="rejected_by_risk_manager"))
                        except Exception:
                            pass
                        return
            except Exception:
                pass

            resp = await self.route(order)
            # if filled, publish FillEvent
            if resp and resp.get("status") == "filled":
                try:
                    fe = FillEvent(order_id=resp.get("order_id"), symbol=order.get("symbol"), quantity=float(resp.get("filled_qty", 0.0)), price=float(resp.get("fill_price", order.get("price", 0.0))), timestamp=datetime.datetime.utcnow())
                    event_bus.publish(fe)
                except Exception:
                    pass

        # subscribe the coroutine handler directly so EventBus will await it
        event_bus.subscribe(OrderEvent, _handle_order)

        # also subscribe to SignalEvent so we can route strategy outputs directly
        from traderoot.events.events import SignalEvent

        async def _handle_signal(event: SignalEvent) -> None:
            for o in getattr(event, "orders", []) or []:
                await _handle_order(type("E", (), {"order": o}))

        event_bus.subscribe(SignalEvent, _handle_signal)
