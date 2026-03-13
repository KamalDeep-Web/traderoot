from __future__ import annotations

import asyncio
from traderoot.risk.live_risk_manager import LiveRiskManager
from traderoot.events.event_bus import EventBus
from traderoot.events.events import RiskRejectEvent


def test_validate_order_rejects_large_order():
    bus = EventBus()
    rejects = []
    bus.subscribe(RiskRejectEvent, lambda e: rejects.append(e))

    async def run_test():
        bus.start()
        rm = LiveRiskManager(max_order_value=1000.0, event_bus=bus)
        order = {"symbol": "TST", "qty": 100, "price": 20.0}
        ok = rm.validate_order(order)
        assert ok is False
        await asyncio.sleep(0.02)

    asyncio.run(run_test())
    assert len(rejects) >= 1


def test_update_pnl_engages_kill_switch_and_publishes():
    bus = EventBus()
    rejects = []
    bus.subscribe(RiskRejectEvent, lambda e: rejects.append(e))

    async def run_test():
        bus.start()
        rm = LiveRiskManager(max_daily_loss=50.0, event_bus=bus)
        rm.update_pnl(-60.0)
        await asyncio.sleep(0.02)

    asyncio.run(run_test())
    assert len(rejects) >= 1


def test_validate_order_allows_small_order():
    bus = EventBus()
    rejects = []
    bus.subscribe(RiskRejectEvent, lambda e: rejects.append(e))

    async def run_test():
        bus.start()
        rm = LiveRiskManager(max_order_value=100000.0, event_bus=bus)
        order = {"symbol": "TST", "qty": 1, "price": 10.0}
        ok = rm.validate_order(order)
        assert ok is True
        await asyncio.sleep(0.02)

    asyncio.run(run_test())
    assert len(rejects) == 0
