from traderoot.events.event_bus import EventBus
from traderoot.monitor.trade_logger import TradeLogger
from traderoot.events.events import OrderEvent, FillEvent, RiskRejectEvent
b = EventBus()
t = TradeLogger('C:/temp/trades_dbg.jsonl')
t.register(b)
print('keys:', [k.__name__ for k in b.subscribers.keys()])
for k,v in b.subscribers.items():
    print(k.__name__, '->', [getattr(h,'__name__',repr(h)) for h in v])
