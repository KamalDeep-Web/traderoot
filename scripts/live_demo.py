"""Simple live demo that runs a strategy using simulated market data.

Run as: `python scripts/live_demo.py`
"""

from datetime import datetime

from traderoot.research.strategy import Strategy
from traderoot.live.market_data_stream import MarketDataStream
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
    # generate simple price walk
    mds = MarketDataStream()
    stream = mds.from_price_walk(symbol="DEMO", start_price=100.0, steps=10, vol=1.0, seed=42)

    strategy = DemoStrategy()
    broker = PaperBroker()
    ledger = TradeLedger(initial_capital=10000.0)

    engine = LiveEngine(strategy=strategy, market_stream=stream, broker=broker, ledger=ledger)
    engine.run()

    print("Equity curve:")
    for t, e in zip(ledger.timestamps, ledger.equity_curve):
        print(f"{t.isoformat()} -> {e}")


if __name__ == "__main__":
    main()
