from __future__ import annotations

import asyncio
from traderoot.data_feed.alpaca_stream import AlpacaStream
from traderoot.events.event_bus import EventBus
from traderoot.events.events import MarketDataEvent


class FakeClient:
    def __init__(self, msgs):
        self._cb = None
        self._msgs = list(msgs)
        self._running = False

    def register_callback(self, cb):
        self._cb = cb

    async def run(self):
        self._running = True
        # simulate pushing messages
        for m in self._msgs:
            if not self._running:
                break
            if self._cb is not None:
                self._cb(m)
            await asyncio.sleep(0)

    async def stop(self):
        self._running = False


def test_alpaca_stream_publishes_market_events():
    msgs = [{"symbol": "TST", "price": 100.0, "timestamp": None}, {"symbol": "TST", "price": 101.0, "timestamp": None}]
    client = FakeClient(msgs)
    stream = AlpacaStream(client=client)

    bus = EventBus()
    received = []

    def handler(event: MarketDataEvent):
        received.append(event)

    bus.subscribe(MarketDataEvent, handler)

    async def _run():
        bus.start()
        await stream.start_stream(event_bus=bus, max_messages=2)
        # give event handlers a moment to execute
        await asyncio.sleep(0.02)

    asyncio.run(_run())

    assert len(received) == 2
    assert received[0].price == 100.0
