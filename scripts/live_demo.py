"""Simple live demo that runs a strategy using simulated market data.

Run as: `python scripts/live_demo.py`
"""

from datetime import datetime

from traderoot.research.strategy import Strategy
from traderoot.data_feed.market_stream import MarketDataStream
from traderoot.live.live_engine import LiveEngine
from traderoot.brokers.paper_broker import PaperBroker
from traderoot.research.trade_ledger import TradeLedger


class DemoStrategy(Strategy):
    """A minimal strategy: buy on first bar, sell on third bar."""

    def __init__(self, **params):
        super().__init__(**params)
        self.count = 0

    def on_bar(self, bar):
        self.count += 1
        if self.count == 1:
            return [{"symbol": bar.get("symbol"), "side": "LONG", "qty": 1.0, "price": bar.get("price")}]
        if self.count == 3:
            return [{"symbol": bar.get("symbol"), "side": "SHORT", "qty": 1.0, "price": bar.get("price")}]
        return None


def main() -> None:
    # generate simple price walk (use data_feed MarketDataStream which supports async start_stream)
    mds = MarketDataStream()
    mds.load_price_walk(symbol="DEMO", start_price=100.0, steps=10, vol=1.0, seed=42)

    # define two simple demo strategies
    class MomentumStrategy(Strategy):
        def __init__(self, **p):
            super().__init__(**p)
            self.prev = None

        def on_bar(self, bar):
            price = float(bar.get("price"))
            if self.prev is None:
                self.prev = price
                return [{"symbol": bar.get("symbol"), "side": "BUY", "qty": 1.0, "price": price}]
            self.prev = price
            return None

    class MeanReversionStrategy(Strategy):
        def __init__(self, **p):
            super().__init__(**p)
            self.count = 0

        def on_bar(self, bar):
            self.count += 1
            price = float(bar.get("price"))
            # sell on second bar for demo
            if self.count == 2:
                return [{"symbol": bar.get("symbol"), "side": "SELL", "qty": 1.0, "price": price}]
            return None

    strategy = DemoStrategy()
    broker = PaperBroker()
    ledger = TradeLedger(initial_capital=10000.0)

    # run engine with two strategies concurrently
    engine = LiveEngine(strategies=[MomentumStrategy(), MeanReversionStrategy()], market_stream=mds, broker=broker, ledger=ledger)
    import asyncio
    asyncio.run(engine.run())

    print("Equity curve:")
    for t, e in zip(ledger.timestamps, ledger.equity_curve):
        print(f"{t.isoformat()} -> {e}")


if __name__ == "__main__":
    main()
