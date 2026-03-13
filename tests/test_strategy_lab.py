from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Any, List

from traderoot.research.strategy import Strategy
from traderoot.research.strategy_lab import StrategyLab
from traderoot.research.trade_ledger import TradeLedger
from traderoot.models.experiment_result import ExperimentResult


class DummyStrategy(Strategy):
    """Very small test strategy that buys at first bar and sells at second."""

    def __init__(self, **params: Any) -> None:
        super().__init__(**params)
        self._state = 0

    def on_bar(self, bar: Dict[str, Any]):
        if self._state == 0:
            self._state = 1
            return [{"symbol": bar.get("symbol"), "side": "LONG", "qty": 1.0, "price": bar.get("price")}]
        else:
            self._state = 0
            return [{"symbol": bar.get("symbol"), "side": "SHORT", "qty": 1.0, "price": bar.get("price")}]


def generate_bars(n: int = 4) -> List[Dict[str, Any]]:
    now = datetime.utcnow()
    bars = []
    price = 100.0
    for i in range(n):
        bars.append({"timestamp": now + timedelta(minutes=i), "symbol": "TEST", "price": price + i * 1.0})
    return bars


def test_run_strategy_simple() -> None:
    bars = generate_bars(2)
    lab = StrategyLab(replay_engine=None, execution_simulator=None, ledger_class=TradeLedger)
    res = lab.run_strategy(DummyStrategy, bars, params={})
    assert res.strategy_name == "DummyStrategy"
    assert isinstance(res.metrics, dict)


def test_parameter_sweep_and_select_best() -> None:
    bars = generate_bars(3)
    lab = StrategyLab(replay_engine=None, execution_simulator=None, ledger_class=TradeLedger)
    grid = {"fast": [1, 2], "slow": [3]}
    results = lab.parameter_sweep(DummyStrategy, bars, grid)
    assert len(results) == 2
    best = lab.select_best(results, metric="sharpe_ratio")
    assert best is None or hasattr(best, "metrics")


def test_run_strategy_and_sweep_select_best_and_monte_carlo() -> None:
    # simple lab using in-memory ledger and no external simulator
    lab = StrategyLab(replay_engine=None, execution_simulator=None, ledger_class=TradeLedger)
    bars = generate_bars()
    res: ExperimentResult = lab.run_strategy(DummyStrategy, bars, params={})
    assert isinstance(res, ExperimentResult)
    # sweep over one param
    grid = {"p": [1, 2]}
    sweep = lab.parameter_sweep(DummyStrategy, bars, grid)
    assert isinstance(sweep, list)
    best = lab.select_best(sweep, metric="sharpe_ratio")
    assert (best is None) or isinstance(best, ExperimentResult)
    # monte carlo analysis
    stats = lab.monte_carlo_analysis(res, num_simulations=10)
    assert isinstance(stats, dict)
