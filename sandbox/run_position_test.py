import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from traderoot.events.event_bus import EventBus
from traderoot.events.events import FillEvent
from traderoot.portfolio.live_position_manager import LivePositionManager
import datetime

async def main():
    bus = EventBus()
    pm = LivePositionManager()
    bus.start()
    bus.subscribe(FillEvent, lambda e: pm.update_fill(e))
    bus.publish(FillEvent(order_id='o1', symbol='TST', quantity=5.0, price=100.0, timestamp=datetime.datetime.utcnow()))
    bus.publish(FillEvent(order_id='o2', symbol='TST', quantity=5.0, price=110.0, timestamp=datetime.datetime.utcnow()))
    await asyncio.sleep(0.05)
    await bus.stop()
    print('position:', pm.get_position('TST'))

if __name__ == '__main__':
    asyncio.run(main())
