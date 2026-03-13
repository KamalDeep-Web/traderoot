from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Type

from traderoot.models.experiment_result import ExperimentResult
from traderoot.research.strategy_lab import StrategyLab
from traderoot.research.trade_ledger import TradeLedger


class ExperimentRunner:
    """Run batches of strategy experiments using the existing StrategyLab.

    Simple wrapper that wires a `StrategyLab` using `TradeLedger` by default
    and exposes `run_single` and `run_grid` convenience methods.
    """

    def __init__(self, strategy_cls: Type[Any], data: Iterable[Dict[str, Any]], replay_engine: Optional[Any] = None, execution_simulator: Optional[Any] = None, ledger_class: Type[Any] = TradeLedger) -> None:
        self.strategy_cls = strategy_cls
        self.data = list(data) if data is not None else []
        self.replay_engine = replay_engine
        self.execution_simulator = execution_simulator
        self.ledger_class = ledger_class
        # internal StrategyLab instance
        self.lab = StrategyLab(replay_engine=self.replay_engine, execution_simulator=self.execution_simulator, ledger_class=self.ledger_class)

    def run_single(self, params: Dict[str, Any]) -> ExperimentResult:
        """Run one experiment with `params` and return ExperimentResult."""
        # StrategyLab expects a strategy class and iterable data
        return self.lab.run_strategy(self.strategy_cls, self.data, params)

    def run_grid(self, param_grid: Dict[str, Iterable[Any]]) -> List[ExperimentResult]:
        """Run parameter sweep using `param_grid` and return list of ExperimentResult.

        Example param_grid:
            {"lookback": [10,20], "threshold": [0.01, 0.02]}
        """
        return self.lab.parameter_sweep(self.strategy_cls, self.data, param_grid)
