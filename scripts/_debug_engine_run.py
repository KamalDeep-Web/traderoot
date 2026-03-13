from traderoot.data_feed.market_stream import MarketDataStream
from traderoot.live.live_engine import LiveEngine
from traderoot.research.strategy import Strategy
from traderoot.brokers.paper_broker import PaperBroker
from traderoot.research.trade_ledger import TradeLedger
import asyncio

class TestStrategy(Strategy):
    def __init__(self, **p):
        super().__init__(**p)
        self.count = 0

    def on_bar(self, bar):
        self.count += 1
        if self.count == 1:
            return [{"symbol": bar.get("symbol"), "side": "BUY", "qty": 1.0, "price": bar.get("price")}]
        return None

if __name__ == '__main__':
    mds = MarketDataStream()
    mds.load_price_walk("TST", start_price=100.0, steps=3, seed=1)
    strategy = TestStrategy()
    broker = PaperBroker(starting_cash=10000.0)
    ledger = TradeLedger(initial_capital=10000.0)
    engine = LiveEngine(strategy=strategy, market_stream=mds, broker=broker, ledger=ledger)
    asyncio.run(engine.run(max_steps=3))
    print('EQUITY_CURVE:', ledger.equity_curve)
