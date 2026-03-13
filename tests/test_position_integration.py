from __future__ import annotations

import datetime
import pytest

from traderoot.events.event_bus import EventBus
from traderoot.events.events import FillEvent
from traderoot.portfolio.live_position_manager import LivePositionManager


def make_fill(symbol: str, quantity: float, price: float) -> FillEvent:
    return FillEvent(order_id="o", symbol=symbol, quantity=quantity, price=price, timestamp=datetime.datetime.utcnow())


def test_position_updates_on_fill():
    bus = EventBus()
    pm = LivePositionManager()

    def _attach(event):
        pass

    import asyncio

    async def _run():
        bus.start()
        bus.subscribe(FillEvent, lambda e: pm.update_fill(e))
        bus.publish(make_fill("TST", 5.0, 100.0))
        bus.publish(make_fill("TST", 5.0, 110.0))
        await asyncio.sleep(0.02)
        await bus.stop()

    asyncio.run(_run())

    p = pm.get_position("TST")
    assert p["quantity"] == 10.0
    assert p["avg_price"] == pytest.approx((5 * 100.0 + 5 * 110.0) / 10.0)


def test_pnl_updates_after_fill():
    bus = EventBus()
    pm = LivePositionManager()
    import asyncio

    async def _run():
        bus.start()
        bus.subscribe(FillEvent, lambda e: pm.update_fill(e))
        # buy 10 @100
        bus.publish(make_fill("TST", 10.0, 100.0))
        # sell 5 @120 -> realize pnl on 5
        bus.publish(make_fill("TST", -5.0, 120.0))
        await asyncio.sleep(0.02)
        await bus.stop()

    asyncio.run(_run())

    p = pm.get_position("TST")
    # realized pnl should be positive: 5 * (120-100) = 100
    assert p["realized_pnl"] == pytest.approx(5.0 * 20.0)