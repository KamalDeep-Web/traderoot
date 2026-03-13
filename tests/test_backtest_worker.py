from __future__ import annotations

from typing import Any

from traderoot.research.backtest_worker import BacktestWorker
from traderoot.research.strategy import Strategy
from traderoot.models.experiment_result import ExperimentResult


class DummyTradeStrategy(Strategy):
    def __init__(self, **params: Any) -> None:
        super().__init__(**params)

    def on_bar(self, bar: Any) -> Any:
        # always emit a simple LONG order to exercise ledger execution
        return [{"symbol": bar.get("symbol"), "side": "LONG", "qty": 1.0, "price": bar.get("price")}]


def test_backtest_worker_runs_and_returns_experiment_result():
    data = [
        {"timestamp": None, "symbol": "TST", "price": 100.0},
        {"timestamp": None, "symbol": "TST", "price": 110.0},
    ]
    worker = BacktestWorker(DummyTradeStrategy, params={}, data=data)
    res = worker.run()
    assert isinstance(res, ExperimentResult)
    assert isinstance(res.metrics, dict)
    assert "trades" in res.metrics
    assert len(res.equity_curve) >= 1
    assert "runtime_ms" in res.metrics
