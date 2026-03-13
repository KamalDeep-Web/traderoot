from __future__ import annotations

import datetime
import asyncio

from traderoot.events.events import FillEvent
from traderoot.live.live_engine import LiveEngine


class DummyStream:
    def __init__(self, fills):
        self.fills = fills
        self._bars = []

    async def start_stream(self, event_bus=None, interval=0.0, max_steps=None):
        # publish fills directly to the event bus
        for f in self.fills:
            event_bus.publish(f)
            await asyncio.sleep(0.0)


def make_fill(symbol: str, quantity: float, price: float) -> FillEvent:
    return FillEvent(order_id="o", symbol=symbol, quantity=quantity, price=price, timestamp=datetime.datetime.utcnow())


def test_engine_registers_performance_monitor_and_updates_equity():
    fills = [make_fill("TST", 10.0, 100.0), make_fill("TST", -5.0, 120.0)]
    stream = DummyStream(fills)
    engine = LiveEngine(market_stream=stream)

    # run engine which will register PerformanceMonitor and process stream
    asyncio.run(engine.run(max_steps=1))

    eq = engine.get_equity_curve()
    # after fills: 0 -> -1000 -> -1000 + 600 = -400
    assert len(eq) >= 2
    assert eq[-1] == -400.0
    # drawdown should be negative
    dd = engine.get_drawdown()
    assert dd <= 0.0
