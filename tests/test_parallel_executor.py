from __future__ import annotations

from typing import Any

from traderoot.research.parallel_executor import ParallelExecutor
from traderoot.research.strategy import Strategy
from traderoot.models.experiment_result import ExperimentResult


class DummyStrategy(Strategy):
    def __init__(self, **params: Any) -> None:
        super().__init__(**params)

    def on_bar(self, bar: Any) -> Any:
        # simple no-op strategy
        return None


def make_experiment(strategy, params, data):
    return (strategy, params, data)


def test_parallel_executor_runs_experiments():
    exp1 = make_experiment(DummyStrategy, {}, [{"timestamp": None, "symbol": "T", "price": 1.0}])
    exp2 = make_experiment(DummyStrategy, {}, [{"timestamp": None, "symbol": "T", "price": 2.0}])
    pe = ParallelExecutor(workers=2)
    results = pe.run([exp1, exp2])
    assert isinstance(results, list)
    assert len(results) == 2
    assert all(isinstance(r, ExperimentResult) for r in results)
