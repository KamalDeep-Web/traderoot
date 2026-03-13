from __future__ import annotations

from typing import Any

from traderoot.research.distributed_executor import DistributedExecutor
from traderoot.research.experiment_store import ExperimentStore
from traderoot.research.strategy import Strategy
from traderoot.models.experiment_result import ExperimentResult


class GoodStrategy(Strategy):
    def __init__(self, **params: Any) -> None:
        super().__init__(**params)

    def on_bar(self, bar: Any) -> Any:
        return None


class BadStrategy(Strategy):
    def __init__(self, **params: Any) -> None:
        # raise to simulate a worker-instantiation failure
        raise RuntimeError("bad strategy init")

    def on_bar(self, bar: Any) -> Any:
        return None


def test_distributed_executor_runs_experiments():
    exps = [
        (GoodStrategy, {}, [{"timestamp": None, "symbol": "TST", "price": 100.0}]),
        (GoodStrategy, {}, [{"timestamp": None, "symbol": "TST", "price": 101.0}]),
    ]
    de = DistributedExecutor(workers=2)
    results = de.run(exps)
    assert isinstance(results, list)
    assert len(results) == 2
    assert all(isinstance(r, ExperimentResult) for r in results)


def test_distributed_executor_handles_worker_failures_and_integrates_store():
    exps = [
        (GoodStrategy, {}, [{"timestamp": None, "symbol": "TST", "price": 100.0}]),
        (BadStrategy, {}, [{"timestamp": None, "symbol": "TST", "price": 101.0}]),
    ]
    store = ExperimentStore(db_path=":memory:")
    de = DistributedExecutor(workers=2, store=store)
    results = de.run(exps)
    # GoodStrategy should succeed; BadStrategy should be skipped
    assert any(isinstance(r, ExperimentResult) for r in results)
    # ensure store contains at least one experiment
    lst = store.list_experiments()
    assert len(lst) >= 1
    store.close()
