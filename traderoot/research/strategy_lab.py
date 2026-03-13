from __future__ import annotations

from datetime import datetime
from itertools import product
from typing import Any, Dict, Iterable, List, Optional, Type

import numpy as np

from traderoot.models.experiment_result import ExperimentResult
from traderoot.research.monte_carlo import MonteCarloTester
from traderoot.research.strategy import Strategy


class StrategyLab:
    """Environment to run strategies, parameter sweeps and robustness tests."""

    def __init__(self, replay_engine: Any, execution_simulator: Any, ledger_class: Type[Any]) -> None:
        self.replay_engine = replay_engine
        self.execution_simulator = execution_simulator
        self.ledger_class = ledger_class
        self.results: List[ExperimentResult] = []

    def run_strategy(self, strategy_class: Type[Strategy], data: Iterable[Dict[str, Any]], params: Dict[str, Any]) -> ExperimentResult:
        """Run a single strategy over `data` and return ExperimentResult.

        `data` is an iterable of bar dicts with at minimum `timestamp`, `symbol`, `price`.
        Strategies may return a list of order dicts from `on_bar`; lab will execute
        these against the provided ledger using a simple execution model when no
        external simulator is provided.
        """
        ledger = self.ledger_class()
        strategy = strategy_class(**params)
        strategy.on_start()

        for bar in data:
            # call strategy
            try:
                orders = strategy.on_bar(bar)
            except Exception:
                orders = None

            # execute orders if any
            if orders:
                for o in orders:
                    sym = o.get("symbol")
                    side = (o.get("side") or "LONG").upper()
                    qty = float(o.get("qty", 1.0))
                    price = float(o.get("price", bar.get("price", 0.0)))
                    ts = bar.get("timestamp") or datetime.utcnow()

                    # If an execution simulator is provided, prefer it
                    if self.execution_simulator is not None:
                        try:
                            # simulator expected to expose open_trade/close_trade like API
                            if side == "LONG":
                                self.execution_simulator.open_trade(sym, price, qty, "LONG", ts)
                            else:
                                self.execution_simulator.open_trade(sym, price, qty, "SHORT", ts)
                        except Exception:
                            # fallback to ledger
                            if side == "LONG":
                                ledger.open_trade(sym, price, qty, "LONG", ts)
                            else:
                                ledger.open_trade(sym, price, qty, "SHORT", ts)
                    else:
                        # simple in-ledger execution: open/close based on presence
                        if side == "LONG":
                            if sym in ledger.open_positions:
                                # if already open, close then reopen
                                ledger.close_trade(sym, price, ts)
                                ledger.open_trade(sym, price, qty, "LONG", ts)
                            else:
                                ledger.open_trade(sym, price, qty, "LONG", ts)
                        else:
                            if sym in ledger.open_positions:
                                ledger.close_trade(sym, price, ts)
                            else:
                                ledger.open_trade(sym, price, qty, "SHORT", ts)

            # update equity each bar using current market price
            try:
                ts = bar.get("timestamp") or datetime.utcnow()
                ledger.update_equity(timestamp=ts, market_prices={bar.get("symbol"): bar.get("price")})
            except Exception:
                pass

        strategy.on_finish()

        metrics = ledger.summary()
        # include raw trades list for downstream analysis
        metrics["trades"] = [
            {"symbol": t.symbol, "entry_time": t.entry_time.isoformat() if t.entry_time else None, "exit_time": t.exit_time.isoformat() if t.exit_time else None, "entry_price": t.entry_price, "exit_price": t.exit_price, "qty": t.qty, "side": t.side, "pnl": t.pnl}
            for t in ledger.trades
        ]

        result = ExperimentResult(strategy_name=strategy_class.__name__, parameters=params, metrics=metrics, equity_curve=list(ledger.equity_curve), timestamp=datetime.utcnow())
        self.results.append(result)
        return result

    def parameter_sweep(self, strategy_class: Type[Strategy], data: Iterable[Dict[str, Any]], param_grid: Dict[str, Iterable[Any]]) -> List[ExperimentResult]:
        """Run experiments over grid of parameters and return list of results."""
        keys = list(param_grid.keys())
        values = [list(param_grid[k]) for k in keys]
        results: List[ExperimentResult] = []
        for combo in product(*values):
            params = dict(zip(keys, combo))
            res = self.run_strategy(strategy_class, data, params)
            results.append(res)
        return results

    def select_best(self, results: List[ExperimentResult], metric: str) -> Optional[ExperimentResult]:
        """Select the experiment with the highest `metric` value."""
        best = None
        best_val = -np.inf
        for r in results:
            val = r.metrics.get(metric)
            if val is None:
                continue
            try:
                fv = float(val)
            except Exception:
                continue
            if fv > best_val:
                best_val = fv
                best = r
        return best

    def monte_carlo_analysis(self, result: ExperimentResult, num_simulations: int = 1000) -> Dict[str, Any]:
        """Run Monte Carlo robustness tests on an ExperimentResult using trade shuffles."""
        trades = result.metrics.get("trades", [])
        tester = MonteCarloTester(num_simulations=num_simulations)
        stats = tester.simulate_trade_shuffle(trades)
        return stats
