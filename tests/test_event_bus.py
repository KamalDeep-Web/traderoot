from __future__ import annotations

from traderoot.events.event_bus import EventBus
import asyncio


def test_event_bus_publish_and_subscribe():
    async def _test():
        bus = EventBus()
        calls = []

        class E:
            pass

        def handler(e):
            calls.append(e)

        bus.subscribe(E, handler)
        bus.start()
        ev = E()
        bus.publish(ev)
        # wait for queue to be processed
        await bus._queue.join()
        await bus.stop()
        assert len(calls) == 1

    asyncio.run(_test())


def test_event_bus_multiple_subscribers():
    async def _test():
        bus = EventBus()
        calls = []

        class E:
            pass

        def h1(e):
            calls.append("h1")

        def h2(e):
            calls.append("h2")

        bus.subscribe(E, h1)
        bus.subscribe(E, h2)
        bus.start()
        bus.publish(E())
        await bus._queue.join()
        await bus.stop()
        assert "h1" in calls and "h2" in calls

    asyncio.run(_test())
