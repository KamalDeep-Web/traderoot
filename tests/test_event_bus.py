from __future__ import annotations

from traderoot.events.event_bus import EventBus


def test_event_bus_publish_and_subscribe():
    bus = EventBus()
    calls = []

    class E: pass

    def handler(e):
        calls.append(e)

    bus.subscribe(E, handler)
    ev = E()
    bus.publish(ev)
    assert len(calls) == 1

def test_event_bus_multiple_subscribers():
    bus = EventBus()
    calls = []

    class E: pass

    def h1(e): calls.append("h1")
    def h2(e): calls.append("h2")

    bus.subscribe(E, h1)
    bus.subscribe(E, h2)
    bus.publish(E())
    assert "h1" in calls and "h2" in calls
