import asyncio
import datetime
from traderoot.events.events import FillEvent
from traderoot.live.live_engine import LiveEngine

class DummyStream:
    def __init__(self, fills):
        self.fills = fills
        self._bars = []
    async def start_stream(self, event_bus=None, interval=0.0, max_steps=None):
        for f in self.fills:
            event_bus.publish(f)
            await asyncio.sleep(0.0)


def make_fill(symbol, qty, price):
    return FillEvent(order_id='o', symbol=symbol, quantity=qty, price=price, timestamp=datetime.datetime.utcnow())

async def main():
    fills = [make_fill('TST', 10.0, 100.0), make_fill('TST', -5.0, 120.0)]
    stream = DummyStream(fills)
    engine = LiveEngine(market_stream=stream)
    await engine.run(max_steps=1)
    print('perf exists:', hasattr(engine, 'performance_monitor'))
    pm = getattr(engine, 'performance_monitor', None)
    print('perf obj:', pm)
    if pm is not None:
        print('equity_series:', getattr(pm, 'equity_series', None))

    # inspect event bus subscribers for FillEvent
    subs = getattr(engine.event_bus, 'subscribers', None)
    print('subscribers keys:', list(subs.keys()))
    import inspect
    handlers = subs.get(type(make_fill('TST',1,1)), [])
    print('handlers for FillEvent count:', len(handlers))
    for h in handlers:
        print('handler:', h, 'iscorofunc:', inspect.iscoroutinefunction(h))

if __name__ == '__main__':
    asyncio.run(main())
