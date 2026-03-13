from __future__ import annotations

from typing import Any

from traderoot.research.experiment_runner import ExperimentRunner
from traderoot.research.strategy import Strategy


class DummyStrategy(Strategy):
    def __init__(self, **params: Any) -> None:
        super().__init__(**params)

    def on_bar(self, bar: Any) -> Any:
        # no orders
        return None


def test_run_single_returns_experiment_result():
    runner = ExperimentRunner(DummyStrategy, data=[])
    res = runner.run_single({})
    assert res is not None
    assert hasattr(res, "metrics")


def test_run_grid_expands_parameters():
    runner = ExperimentRunner(DummyStrategy, data=[])
    grid = {"lookback": [5, 10], "threshold": [0.01, 0.02]}
    results = runner.run_grid(grid)
    assert isinstance(results, list)
    assert len(results) == 4


def test_integration_with_strategylab_does_not_fail():
    # use a tiny synthetic data series
    data = [{"timestamp": None, "symbol": "TST", "price": 100.0}]
    runner = ExperimentRunner(DummyStrategy, data=data)
    res = runner.run_single({"param": 1})
    assert res is not None
    assert isinstance(res.metrics, dict)
