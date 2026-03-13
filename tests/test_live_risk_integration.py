from __future__ import annotations

import asyncio

from traderoot.events.event_bus import EventBus
from traderoot.events.events import SignalEvent
from traderoot.risk.live_risk_manager import LiveRiskManager
from traderoot.live.order_router import OrderRouter


class FakeBroker:
    def __init__(self):
        self.calls = []

    def submit_order(self, order):
        self.calls.append(order)
        return {"status": "filled", "order_id": "o1", "filled_qty": order.get("qty", order.get("quantity")), "fill_price": order.get("price")}


def publish_signal_and_wait(bus: EventBus, orders):
    received = []
    async def _run():
        bus.start()
        bus.publish(SignalEvent(orders=orders))
        await asyncio.sleep(0.02)

    asyncio.run(_run())


def test_order_exceeding_limits_rejected():
    bus = EventBus()
    risk = LiveRiskManager(max_order_value=50.0)
    risk.register(bus)
    broker = FakeBroker()
    router = OrderRouter(broker, risk_manager=risk)
    router.register(bus)

    publish_signal_and_wait(bus, [{"symbol": "TST", "side": "BUY", "qty": 100, "price": 20.0}])
    assert len(broker.calls) == 0


def test_valid_order_passes_through():
    bus = EventBus()
    risk = LiveRiskManager(max_order_value=10000.0)
    risk.register(bus)
    broker = FakeBroker()
    router = OrderRouter(broker, risk_manager=risk)
    router.register(bus)

    publish_signal_and_wait(bus, [{"symbol": "TST", "side": "BUY", "qty": 1, "price": 100.0}])
    assert len(broker.calls) == 1


def test_kill_switch_blocks_all_orders():
    bus = EventBus()
    risk = LiveRiskManager(max_daily_loss=10.0)
    risk.kill_switch = True
    risk.register(bus)
    broker = FakeBroker()
    router = OrderRouter(broker, risk_manager=risk)
    router.register(bus)

    publish_signal_and_wait(bus, [{"symbol": "TST", "side": "BUY", "qty": 1, "price": 100.0}])
    assert len(broker.calls) == 0
