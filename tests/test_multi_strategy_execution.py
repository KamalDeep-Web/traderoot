from __future__ import annotations

import asyncio

from traderoot.events.events import MarketDataEvent, SignalEvent
from traderoot.events.event_bus import EventBus
from traderoot.live.strategy_runner import StrategyRunner


def test_multi_strategy_produces_signals():
    async def _test():
        bus = EventBus()
        signals = []

        # simple mock strategies
        class S1:
            def on_bar(self, bar):
                return [{"symbol": bar.get("symbol"), "side": "BUY", "qty": 1.0, "price": bar.get("price")}]

        class S2:
            def on_bar(self, bar):
                return [{"symbol": bar.get("symbol"), "side": "SELL", "qty": 1.0, "price": bar.get("price")}]

        sr = StrategyRunner(strategies=[S1(), S2()])
        sr.register(bus)

        def _collect(se: SignalEvent):
            signals.append(se)

        bus.subscribe(SignalEvent, _collect)
        bus.start()

        # publish market data
        from datetime import datetime
        mde = MarketDataEvent(symbol="TST", price=123.4, timestamp=datetime.utcnow())
        bus.publish(mde)
        await bus._queue.join()
        await bus.stop()

        # expect two signal events (one per strategy)
        assert len(signals) == 2

    asyncio.run(_test())
