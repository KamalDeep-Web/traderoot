import asyncio
import types
import pytest
from traderoot.portfolio.portfolio_allocator import PortfolioAllocator
from traderoot.live.order_router import OrderRouter
from traderoot.events.events import OrderEvent
from traderoot.events.event_bus import EventBus


class FakeBroker:
    def __init__(self):
        self.submitted = []

    def submit_order(self, order):
        # Record a shallow copy of the order
        self.submitted.append(dict(order))
        return {"status": "filled", "order_id": "fb1", "filled_qty": order.get("quantity", order.get("qty")), "fill_price": order.get("price")}


def test_order_router_scales_and_submits():
    alloc = PortfolioAllocator(1000)
    alloc.allocate("s1", 0.05)  # alloc = 50
    broker = FakeBroker()
    router = OrderRouter(broker=broker, portfolio_allocator=alloc)
    eb = EventBus()
    router.register(eb)
    handlers = eb.subscribers.get(OrderEvent, [])
    assert handlers, "no OrderEvent handlers registered"
    handler = handlers[-1]
    order = {"symbol": "A", "price": 10.0, "quantity": 20, "qty": 20, "strategy": "s1", "side": "buy"}
    # call handler directly in asyncio loop
    asyncio.run(handler(types.SimpleNamespace(order=order)))
    assert len(broker.submitted) == 1
    submitted = broker.submitted[0]
    assert submitted["quantity"] == 5.0 or submitted["qty"] == 5.0
