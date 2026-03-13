from __future__ import annotations

from datetime import datetime, timedelta

from traderoot.research.walk_forward import WalkForwardOptimizer
from traderoot.research.strategy_lab import StrategyLab
from traderoot.research.trade_ledger import TradeLedger
from traderoot.research.strategy import Strategy


class DummyStrategy(Strategy):
    def on_bar(self, bar):
        return None


def make_bars(n=100):
    now = datetime.utcnow()
    return [{"timestamp": now + timedelta(days=i), "symbol": "X", "price": 100.0 + i} for i in range(n)]


def test_walk_forward_segments():
    bars = make_bars(60)
    lab = StrategyLab(replay_engine=None, execution_simulator=None, ledger_class=TradeLedger)
    wfo = WalkForwardOptimizer(strategy_lab=lab, train_window=30, test_window=10)
    results = wfo.run(DummyStrategy, bars, param_grid={"p": [1, 2]})
    assert isinstance(results, list)
    # expect at least one test period
    assert len(results) >= 1
