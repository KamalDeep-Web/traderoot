import asyncio
import time

from traderoot.events.event_bus import EventBus
from traderoot.events.events import SignalEvent, OrderEvent, FillEvent, RiskRejectEvent
from traderoot.risk.risk_manager import RiskManager
from traderoot.live.order_router import OrderRouter


class _StubBroker:
    def __init__(self):
        self.orders = []

    def submit_order(self, order):
        # simulate immediate filled response
        oid = f"OID-{len(self.orders)+1}"
        self.orders.append(order)
        return {"status": "filled", "order_id": oid, "filled_qty": order.get("quantity", order.get("qty", 0)), "fill_price": order.get("price", 0)}


def _run_async(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def test_pipeline_integrity():
    async def _test():
        bus = EventBus()
        bus.start()
        broker = _StubBroker()
        risk = RiskManager()
        risk.register(bus)
        router = OrderRouter(broker, risk_manager=risk)
        router.register(bus)

        fills = []

        def on_fill(ev: FillEvent):
            fills.append(ev)

        bus.subscribe(FillEvent, on_fill)

        # publish a signal (risk manager should accept and router should fill)
        bus.publish(SignalEvent(orders=[{"symbol": "TST", "qty": 1, "side": "BUY", "price": 1.0}]))

        # wait briefly for processing
        await asyncio.sleep(0.2)
        assert len(fills) >= 1

    asyncio.run(_test())


def test_risk_bypass_rejected():
    async def _test():
        bus = EventBus()
        bus.start()
        broker = _StubBroker()
        risk = RiskManager()
        risk.register(bus)
        router = OrderRouter(broker, risk_manager=risk)
        router.register(bus)

        rejects = []

        def on_reject(ev: RiskRejectEvent):
            rejects.append(ev)

        bus.subscribe(RiskRejectEvent, on_reject)

        # publish an OrderEvent without approval
        bus.publish(OrderEvent(order={"symbol": "TST", "qty": 1, "side": "BUY", "price": 1.0}, approved=False))

        await asyncio.sleep(0.1)
        assert len(rejects) >= 1

    asyncio.run(_test())


def test_engine_startup_runs():
    async def _test():
        from traderoot.live.live_engine import LiveEngine
        from traderoot.data_feed.market_stream import MarketDataStream

        mds = MarketDataStream()
        mds.load_price_walk(symbol="TST", start_price=10.0, steps=10, vol=0.1)

        broker = _StubBroker()
        ledger = None

        engine = LiveEngine(strategies=None, market_stream=mds, broker=broker, ledger=ledger, risk_engine=None)
        await engine.run(max_steps=10)

    asyncio.run(_test())
