from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Type

from traderoot.models.experiment_result import ExperimentResult


class WalkForwardOptimizer:
    """Simple walk-forward optimizer that performs rolling train/test optimizations.

    Args:
        strategy_lab: StrategyLab instance used to run sweeps and backtests.
        train_window: number of bars to use for training.
        test_window: number of bars to use for testing.
    """

    def __init__(self, strategy_lab: Any, train_window: int, test_window: int) -> None:
        self.strategy_lab = strategy_lab
        self.train_window = int(train_window)
        self.test_window = int(test_window)

    def run(self, strategy_class: Type[Any], data: Iterable[Dict[str, Any]], param_grid: Dict[str, Iterable[Any]]) -> List[ExperimentResult]:
        """Run walk-forward optimization over `data`.

        Data is expected to be an iterable of bar dicts with `timestamp` keys.
        Returns a list of ExperimentResult objects for each test window.
        """
        bars = list(data)
        # sort by timestamp if present
        try:
            bars.sort(key=lambda b: b.get("timestamp") or datetime.min)
        except Exception:
            pass

        n = len(bars)
        results: List[ExperimentResult] = []
        step = max(1, self.test_window)
        start = 0
        while start + self.train_window + self.test_window <= n:
            train = bars[start : start + self.train_window]
            test = bars[start + self.train_window : start + self.train_window + self.test_window]

            # run parameter sweep on training data
            sweep = self.strategy_lab.parameter_sweep(strategy_class, train, param_grid)
            best = self.strategy_lab.select_best(sweep, metric="sharpe_ratio")
            best_params = best.parameters if best is not None else (sweep[0].parameters if sweep else {})

            # evaluate best params on test
            res = self.strategy_lab.run_strategy(strategy_class, test, best_params)
            results.append(res)

            start += step

        return results
