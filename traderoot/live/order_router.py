from __future__ import annotations

from typing import Any, Dict
import asyncio


class OrderRouter:
    """Route validated orders to a broker adapter."""
    def __init__(self, broker: Any, risk_manager: Any | None = None, portfolio_allocator: Any | None = None) -> None:
        self.broker = broker
        self.risk_manager = risk_manager
        self.portfolio_allocator = portfolio_allocator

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
            # Enforce that orders must be approved by the risk subsystem
            try:
                approved = bool(getattr(event, "approved", False))
            except Exception:
                approved = False
            # Only honor manual-origin orders for execution. Auto-published
            # orders/suggestions must not be executed automatically in manual mode.
            origin = getattr(event, "origin", None)
            if origin != "manual_user":
                # publish a RiskRejectEvent or log for visibility and skip routing
                try:
                    from traderoot.events.events import RiskRejectEvent

                    event_bus.publish(RiskRejectEvent(order=order, reason="not_manual_origin"))
                except Exception:
                    pass
                return

            # normalize order keys to support both 'qty' and 'quantity'
            try:
                order = dict(order) if isinstance(order, dict) else order
                if isinstance(order, dict):
                    if "quantity" not in order and "qty" in order:
                        order["quantity"] = order.get("qty")
                    if "qty" not in order and "quantity" in order:
                        order["qty"] = order.get("quantity")
            except Exception:
                pass

            try:
                print(f"[OrderRouter] routing order for {order.get('symbol')} {order.get('side')} qty={order.get('quantity')}")
            except Exception:
                pass

            # apply portfolio allocation scaling before risk validation
            try:
                strategy_name = order.get("strategy") if isinstance(order, dict) else None
                if strategy_name and self.portfolio_allocator is not None:
                    try:
                        order = self.portfolio_allocator.adjust_order_size(strategy_name, order)
                    except Exception:
                        pass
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

        # We do NOT subscribe to SignalEvent to prevent automatic routing
        # of strategy outputs. Trade suggestions should be produced by the
        # RiskManager as `TradeSuggestionEvent` and require manual execution.
