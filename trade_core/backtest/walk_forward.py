"""Walk-forward optimization engine for TradeRoot.

Provides a simple walk-forward runner and a lightweight backtester used for
parameter selection and out-of-sample evaluation.

Design notes:
- This is intentionally lightweight and dependency-free (no pandas).
- It uses `CandleBuilder` + a strategy instance (Strategy.generate(candle)) to
  produce BUY/SELL/HOLD signals and simulates simple immediate fills at
  candle.close price.
- The optimizer performs a grid search over supplied parameter dicts.

API:
- WalkForward(...).run() -> returns structured report list per window.

"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
import math
import logging
import concurrent.futures
import importlib

from trade_core.market.candle_builder import CandleBuilder, Candle
from trade_core.signals.signal_engine import SignalEngine

logger = logging.getLogger(__name__)


@dataclass
class BacktestResult:
    equity_series: List[Tuple[datetime, float]]
    trades: List[Dict[str, Any]]
    pnl: float
    gross_profit: float
    gross_loss: float
    win_rate: float
    max_drawdown: float
    sharpe: float
    profit_factor: float


class SimpleBacktester:
    """Minimal backtester used by the walk-forward engine.

    - `strategy_factory` should be a callable returning an object with
      `generate(candle) -> str`.
    - Assumes immediate fills at candle.close and no transaction costs.
    """

    def __init__(
        self,
        records: List[Dict[str, Any]],
        strategy_factory: Callable[[], Any],
        timeframe_seconds: int = 60,
        starting_cash: float = 10000.0,
        order_size: float = 1.0,
    ) -> None:
        self.records = records
        self.strategy_factory = strategy_factory
        self.timeframe_seconds = int(timeframe_seconds)
        self.starting_cash = float(starting_cash)
        self.order_size = float(order_size)

    def run(self) -> BacktestResult:
        cb = CandleBuilder(timeframe_seconds=self.timeframe_seconds)
        strat = self.strategy_factory()
        se = SignalEngine(strat)

        cash = float(self.starting_cash)
        position = 0.0
        last_price = None

        equity_series: List[Tuple[datetime, float]] = []
        trades: List[Dict[str, Any]] = []

        for r in self.records:
            tick = {"symbol": r.get("symbol"), "price": r.get("price"), "volume": r.get("volume"), "timestamp": r.get("timestamp"), "raw": r.get("raw")}
            c = cb.receive_tick(tick)
            if c is None:
                continue
            # on candle close
            price = float(c.close)
            last_price = price
            signal = se.on_candle(c)

            # simple execution model: BUY sets position to +order_size, SELL to -order_size (flip position)
            if signal == "BUY":
                # buy order_size units (increase position)
                qty = self.order_size
                cost = qty * price
                if cash >= cost:
                    cash -= cost
                    position += qty
                    trades.append({"timestamp": c.timestamp, "symbol": getattr(c, "symbol", None), "side": "BUY", "qty": qty, "price": price})
            elif signal == "SELL":
                # sell all or order_size
                qty = min(abs(position), self.order_size) if position > 0 else self.order_size
                # if shorting allowed, we allow negative position; here we simply reduce positive position
                if position > 0 and qty > 0:
                    cash += qty * price
                    position -= qty
                    trades.append({"timestamp": c.timestamp, "symbol": getattr(c, "symbol", None), "side": "SELL", "qty": qty, "price": price})

            equity = cash + position * (last_price if last_price is not None else 0.0)
            equity_series.append((c.timestamp, equity))

        # compute metrics
        pnl = equity_series[-1][1] - self.starting_cash if equity_series else 0.0
        gross_profit = 0.0
        gross_loss = 0.0
        wins = 0
        losses = 0
        for t in trades:
            if t["side"] == "SELL":
                # find corresponding buy (naive matching FIFO)
                pass
        # simpler: compute trade-by-trade P&L by pairing sequential BUY then SELL
        paired_profits: List[float] = []
        stack: List[Dict[str, Any]] = []
        for t in trades:
            if t["side"] == "BUY":
                stack.append(t)
            elif t["side"] == "SELL":
                if stack:
                    b = stack.pop(0)
                    profit = (t["price"] - b["price"]) * min(b["qty"], t["qty"])  # realized profit
                    paired_profits.append(profit)
        for p in paired_profits:
            if p > 0:
                gross_profit += p
                wins += 1
            else:
                gross_loss += p
                losses += 1

        total_trades = wins + losses
        win_rate = (wins / total_trades) if total_trades > 0 else 0.0
        profit_factor = (gross_profit / abs(gross_loss)) if gross_loss != 0 else (math.inf if gross_profit > 0 else 0.0)

        # equity returns series (fractional returns)
        returns: List[float] = []
        for i in range(1, len(equity_series)):
            prev = equity_series[i - 1][1]
            cur = equity_series[i][1]
            if prev != 0:
                returns.append((cur - prev) / abs(prev))

        sharpe = 0.0
        if len(returns) >= 2:
            mean_r = sum(returns) / len(returns)
            std_r = (sum((x - mean_r) ** 2 for x in returns) / (len(returns) - 1)) ** 0.5
            if std_r > 0:
                sharpe = (mean_r / std_r) * (252 ** 0.5)

        # max drawdown
        max_dd = 0.0
        peak = -1e18
        for _, eq in equity_series:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak if peak > 0 else 0.0
            if dd > max_dd:
                max_dd = dd

        return BacktestResult(
            equity_series=equity_series,
            trades=trades,
            pnl=pnl,
            gross_profit=gross_profit,
            gross_loss=gross_loss,
            win_rate=win_rate,
            max_drawdown=max_dd,
            sharpe=sharpe,
            profit_factor=profit_factor,
        )


class WalkForward:
    """Run walk-forward optimization over rolling windows.

    Parameters:
    - records: list of tick dicts with 'timestamp' keys (datetime)
    - strategy_class: callable/class used to instantiate strategies (expects kwargs)
    - param_grid: iterable of parameter dicts to try during optimization
    - train_days/test_days/step_days: window sizes (days)
    - timeframe_seconds: candle timeframe applied during backtests
    """

    def __init__(
        self,
        records: List[Dict[str, Any]],
        strategy_class: Callable[..., Any],
        param_grid: Iterable[Dict[str, Any]],
        train_days: int = 30,
        test_days: int = 7,
        step_days: int = 7,
        timeframe_seconds: int = 60,
        order_size: float = 1.0,
    ) -> None:
        self.records = sorted(records, key=lambda r: r["timestamp"]) if records else []
        self.strategy_class = strategy_class
        self.param_grid = list(param_grid)
        self.train_days = int(train_days)
        self.test_days = int(test_days)
        self.step_days = int(step_days)
        self.timeframe_seconds = int(timeframe_seconds)
        self.order_size = float(order_size)
        self.workers = 1

    def _slice_window(self, start_ts: datetime, days: int) -> List[Dict[str, Any]]:
        end_ts = start_ts + timedelta(days=days)
        return [r for r in self.records if start_ts <= r["timestamp"] < end_ts]

    def _optimize_on_train(self, train_records: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], BacktestResult]:
        # Evaluate parameter grid, using ProcessPoolExecutor when workers>1.
        def _strategy_path(cls_or_callable):
            # return module:Class string for import in worker
            if isinstance(cls_or_callable, str):
                return cls_or_callable
            try:
                cls = cls_or_callable
                return f"{cls.__module__}:{cls.__name__}"
            except Exception:
                return None

        strat_path = _strategy_path(self.strategy_class)

        def _evaluate(params: Dict[str, Any]):
            # worker function executed in-process here; kept for ProcessPool
            # Import strategy class by path if provided as module:path
            try:
                if strat_path and ":" in strat_path:
                    mod_name, cls_name = strat_path.split(":", 1)
                    mod = importlib.import_module(mod_name)
                    StrategyCls = getattr(mod, cls_name)
                else:
                    StrategyCls = self.strategy_class
            except Exception:
                StrategyCls = self.strategy_class

            def factory():
                try:
                    return StrategyCls(**params)
                except Exception:
                    try:
                        return StrategyCls()
                    except Exception:
                        return StrategyCls  # fallback

            bt = SimpleBacktester(train_records, strategy_factory=factory, timeframe_seconds=self.timeframe_seconds, order_size=self.order_size)
            res = bt.run()
            return params, res

        best_params = None
        best_metric = -math.inf
        best_result: Optional[BacktestResult] = None

        if getattr(self, "workers", 1) and int(self.workers) > 1:
            # parallel execution
            with concurrent.futures.ProcessPoolExecutor(max_workers=int(self.workers)) as exe:
                futures = {exe.submit(_evaluate, params): params for params in self.param_grid}
                for fut in concurrent.futures.as_completed(futures):
                    try:
                        params, res = fut.result()
                    except Exception:
                        logger.exception("Worker evaluation failed for params: %s", futures.get(fut))
                        continue
                    score = res.pnl
                    if score > best_metric:
                        best_metric = score
                        best_params = params
                        best_result = res
        else:
            for params in self.param_grid:
                _, res = _evaluate(params)
                score = res.pnl
                if score > best_metric:
                    best_metric = score
                    best_params = params
                    best_result = res

        return best_params or {}, best_result

    def run(self) -> List[Dict[str, Any]]:
        if not self.records:
            return []
        results: List[Dict[str, Any]] = []
        start = self.records[0]["timestamp"]
        last_ts = self.records[-1]["timestamp"]

        cur_start = start
        while cur_start + timedelta(days=self.train_days + self.test_days) <= last_ts:
            train_start = cur_start
            train_records = self._slice_window(train_start, self.train_days)
            test_start = train_start + timedelta(days=self.train_days)
            test_records = self._slice_window(test_start, self.test_days)

            if not train_records or not test_records:
                cur_start = cur_start + timedelta(days=self.step_days)
                continue

            logger.info("WalkForward: training %s -> %s (records=%d), testing %s -> %s (records=%d)", train_start, train_start + timedelta(days=self.train_days), len(train_records), test_start, test_start + timedelta(days=self.test_days), len(test_records))

            best_params, train_res = self._optimize_on_train(train_records)

            # apply best params on test set
            def factory_best():
                try:
                    return self.strategy_class(**best_params)
                except Exception:
                    return self.strategy_class()

            bt_test = SimpleBacktester(test_records, strategy_factory=factory_best, timeframe_seconds=self.timeframe_seconds, order_size=self.order_size)
            test_res = bt_test.run()

            results.append({
                "train_start": train_start,
                "train_params": best_params,
                "train_pnl": train_res.pnl if train_res else None,
                "train_sharpe": train_res.sharpe if train_res else None,
                "test_start": test_start,
                "test_pnl": test_res.pnl,
                "test_sharpe": test_res.sharpe,
                "test_win_rate": test_res.win_rate,
                "test_max_drawdown": test_res.max_drawdown,
                "test_profit_factor": test_res.profit_factor,
            })

            cur_start = cur_start + timedelta(days=self.step_days)

        return results
*** End File