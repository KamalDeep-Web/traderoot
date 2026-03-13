from __future__ import annotations

import datetime
import pytest

from traderoot.events.event_bus import EventBus
from traderoot.events.events import FillEvent
from traderoot.monitor.performance_monitor import PerformanceMonitor


def make_fill(symbol: str, quantity: float, price: float) -> FillEvent:
    return FillEvent(order_id="o", symbol=symbol, quantity=quantity, price=price, timestamp=datetime.datetime.utcnow())


def test_initial_equity_zero():
    pm = PerformanceMonitor()
    assert pm.get_equity() == 0.0
    assert pm.get_drawdown() == 0.0


def test_update_on_fill_via_eventbus():
    bus = EventBus()
    pm = PerformanceMonitor()

    async def _run():
        bus.start()
        bus.subscribe(FillEvent, lambda e: pm.update_fill(e))
        bus.publish(make_fill("TST", 10.0, 100.0))
        bus.publish(make_fill("TST", -5.0, 120.0))
        # allow processing
        import asyncio

        await asyncio.sleep(0.02)
        await bus.stop()

    # run the event-driven sequence
    import asyncio

    asyncio.run(_run())

    # equity after: start 0 -> buy 10 @100 => -1000 -> sell 5 @120 => +600 => -400
    assert pm.get_equity() == pytest.approx(-400.0)


def test_drawdown_calculation():
    pm = PerformanceMonitor()
    # emulate equity points
    pm.record_equity(1000.0)
    pm.record_equity(1200.0)
    pm.record_equity(800.0)
    # peak 1200 -> drawdown = (800-1200)/1200 = -0.3333
    assert pm.get_drawdown() == pytest.approx((800.0 - 1200.0) / 1200.0)
