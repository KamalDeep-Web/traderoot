from __future__ import annotations

from typing import Any, Dict, Iterable, Type
import time

from traderoot.research.experiment_runner import ExperimentRunner
from traderoot.models.experiment_result import ExperimentResult


class BacktestWorker:
    """Encapsulate execution of one experiment using ExperimentRunner.

    The worker is a thin wrapper that constructs an ExperimentRunner and
    executes a single experiment. It augments the returned ExperimentResult
    with runtime information collected from the local execution.
    """

    def __init__(self, strategy_cls: Type[Any], params: Dict[str, Any], data: Iterable[Dict[str, Any]]):
        self.strategy_cls = strategy_cls
        self.params = params or {}
        self.data = list(data) if data is not None else []

    def run(self) -> ExperimentResult:
        """Run a single backtest experiment and return an ExperimentResult.

        Reuses the existing ExperimentRunner/StrategyLab implementation so
        ledger metrics and equity curve are collected in the usual way.
        """
        t0 = time.time()
        runner = ExperimentRunner(self.strategy_cls, data=self.data)
        result = runner.run_single(self.params)
        runtime_ms = (time.time() - t0) * 1000.0

        # attach runtime metadata to metrics (best-effort)
        try:
            result.metrics = dict(result.metrics or {})
            result.metrics["runtime_ms"] = runtime_ms
        except Exception:
            # don't fail if metrics are not writable for some reason
            pass

        return result
