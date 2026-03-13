import asyncio
import datetime
from pathlib import Path
from traderoot.events.event_bus import EventBus
from traderoot.events.events import OrderEvent, FillEvent, RiskRejectEvent
from traderoot.monitor.trade_logger import TradeLogger


def make_order(symbol: str, qty: float, price: float):
    return {"symbol": symbol, "qty": qty, "price": price}


def make_fill(symbol: str, quantity: float, price: float) -> FillEvent:
    return FillEvent(order_id="o", symbol=symbol, quantity=quantity, price=price, timestamp=datetime.datetime.utcnow())


def make_reject(symbol: str, reason: str) -> RiskRejectEvent:
    return RiskRejectEvent(order={"symbol": symbol}, reason=reason)


async def _run():
    tmp = Path('C:/temp/trades_debug.jsonl')
    if tmp.exists():
        tmp.unlink()
    bus = EventBus()
    t = TradeLogger(path=tmp, fmt='jsonl')
    t.register(bus)
    bus.start()
    bus.publish(OrderEvent(order=make_order('TST',1,100)))
    bus.publish(make_fill('TST',1,100))
    bus.publish(make_reject('TST','test_reason'))
    await asyncio.sleep(0.1)
    await bus.stop()
    print('log exists?', tmp.exists())
    if tmp.exists():
        print(tmp.read_text())


if __name__ == '__main__':
    asyncio.run(_run())
