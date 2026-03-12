"""Parameter optimization engine for TradeRoot.

Runs multiple backtests using `ReplayEngine` and `PerformanceTracker`.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Any, Iterable
import csv
import itertools
import importlib
import logging

from trade_core.backtest.replay_engine import ReplayEngine
from trade_core.analytics.performance import PerformanceTracker
from trade_core.core import event_bus as eb_mod

logger = logging.getLogger(__name__)


def _grid_to_combinations(grid: Dict[str, Iterable[Any]]) -> List[Dict[str, Any]]:
    keys = sorted(grid.keys())
    values = [list(grid[k]) for k in keys]
    combos = []
    for prod in itertools.product(*values):
        combos.append({k: v for k, v in zip(keys, prod)})
    return combos


class Optimizer:
    """Run backtests over a parameter grid.

    Args:
        strategy_factory: callable accepting `params: Dict` and returning a Strategy instance
        param_grid: dict of parameter name -> list of values
        mode/speed: passed to ReplayEngine
    """

    def __init__(self, strategy_factory: Callable[[Dict[str, Any]], Any], param_grid: Dict[str, Iterable[Any]], mode: str = "accelerated", speed: float = 10.0):
        self.strategy_factory = strategy_factory
        self.param_grid = param_grid
        self.mode = mode
        self.speed = float(speed)
        self.results: List[Dict[str, Any]] = []

    def run(self, csv_file: str) -> List[Dict[str, Any]]:
        """Run backtests for all parameter combinations on `csv_file`.

        Returns list of result records.
        """
        combos = _grid_to_combinations(self.param_grid)
        logger.info("Running optimizer with %d combinations", len(combos))

        # preserve original default bus
        original_bus = getattr(eb_mod, "_default_bus", None)

        for params in combos:
            logger.info("Running params: %s", params)

            # create fresh EventBus for isolation
            fresh_bus = eb_mod.EventBus()
            eb_mod._default_bus = fresh_bus

            # create PerformanceTracker (will subscribe to default bus)
            perf = PerformanceTracker()

            # create strategy via factory
            strategy = self.strategy_factory(params)

            # create trading stack tied to the fresh bus
            # build minimal engine components
            from trade_core.market.candle_builder import CandleBuilder
            from trade_core.signals.signal_engine import SignalEngine
            from trade_core.portfolio.portfolio_manager import PortfolioManager
            from trade_core.risk.risk_manager import RiskManager
            from trade_core.engine.trading_engine import TradingEngine

            cb = CandleBuilder(timedelta_seconds := None)  # placeholder
            # proper init
            from datetime import timedelta

            cb = CandleBuilder(timedelta(seconds=60))
            sig = SignalEngine(strategy)
            port = PortfolioManager(starting_cash=10000.0)
            risk = RiskManager(max_position_size=1000, allow_short=False)
            engine = TradingEngine(cb, sig, risk, port, default_order_quantity=1.0)

            # subscribe engine to ticks on fresh bus
            fresh_bus.subscribe(eb_mod.TICK_EVENT, engine.receive_tick)

            # run replay synchronously
            replay = ReplayEngine(event_bus=fresh_bus, mode=self.mode, speed=self.speed, portfolio=port)
            replay.run(csv_file, background=False)

            # collect metrics
            metrics = perf.get_metrics()
            record = {
                "params": params,
                "sharpe_ratio": metrics.get("sharpe_ratio"),
                "max_drawdown": metrics.get("max_drawdown"),
                "profit_factor": metrics.get("profit_factor"),
                "win_rate": metrics.get("win_rate"),
            }
            self.results.append(record)

            # restore original bus for safety before next combo
            eb_mod._default_bus = original_bus

        # ensure original bus restored
        eb_mod._default_bus = original_bus
        return self.results

    def best_by(self, metric: str) -> Dict[str, Any]:
        if not self.results:
            raise ValueError("No results available; run() first")
        # higher is better for all metrics here
        return max(self.results, key=lambda r: (r.get(metric) if r.get(metric) is not None else float("-inf")))

    def export_csv(self, path: str) -> None:
        if not self.results:
            raise ValueError("No results to export")
        keys = set()
        for r in self.results:
            keys.update(r["params"].keys())
        fieldnames = list(sorted(keys)) + ["sharpe_ratio", "max_drawdown", "profit_factor", "win_rate"]
        with open(path, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for r in self.results:
                row = {k: v for k, v in r["params"].items()}
                row.update({
                    "sharpe_ratio": r.get("sharpe_ratio"),
                    "max_drawdown": r.get("max_drawdown"),
                    "profit_factor": r.get("profit_factor"),
                    "win_rate": r.get("win_rate"),
                })
                writer.writerow(row)
