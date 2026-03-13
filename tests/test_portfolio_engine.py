from __future__ import annotations

from datetime import datetime, timedelta

from traderoot.research.portfolio_engine import PortfolioEngine
from traderoot.research.strategy import Strategy
from traderoot.research.trade_ledger import TradeLedger


class BuyHoldStrategy(Strategy):
    def __init__(self, **params):
        super().__init__(**params)
        self._bought = False

    def on_bar(self, bar):
        if not self._bought:
            self._bought = True
            return [{"symbol": bar.get("symbol"), "side": "LONG", "qty": 1.0, "price": bar.get("price")}]
        return None


def make_bars(n=4):
    now = datetime.utcnow()
    return [{"timestamp": now + timedelta(minutes=i), "symbol": "P", "price": 100.0 + i} for i in range(n)]


def test_portfolio_engine_aggregation():
    strategies = [("s1", BuyHoldStrategy), ("s2", BuyHoldStrategy)]
    alloc = {"s1": 0.5, "s2": 0.5}
    pe = PortfolioEngine(strategies=strategies, allocation=alloc, ledger_class=TradeLedger, total_capital=10000.0)
    portfolio = pe.run(make_bars(4))
    assert hasattr(portfolio, "equity_curve")
    assert len(portfolio.equity_curve) >= 1
