from __future__ import annotations

from datetime import datetime, timedelta

from traderoot.research.genetic_optimizer import GeneticOptimizer
from traderoot.research.strategy_lab import StrategyLab
from traderoot.research.trade_ledger import TradeLedger
from traderoot.research.strategy import Strategy


class DummyStrategy(Strategy):
    def on_bar(self, bar):
        return None


def make_bars(n=10):
    now = datetime.utcnow()
    return [{"timestamp": now + timedelta(minutes=i), "symbol": "G", "price": 100.0 + i} for i in range(n)]


def test_genetic_optimizer_basic():
    lab = StrategyLab(replay_engine=None, execution_simulator=None, ledger_class=TradeLedger)
    go = GeneticOptimizer(population_size=6, generations=3, mutation_rate=0.2, strategy_lab=lab)
    space = {"fast": (5, 10), "slow": (20, 30)}
    best = go.optimize(DummyStrategy, make_bars(5), space)
    assert isinstance(best, dict)
    assert set(best.keys()) == set(space.keys())
