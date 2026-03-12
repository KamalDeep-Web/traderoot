"""Performance tracking for TradeRoot backtests.

Tracks realized P&L, trade counts, equity curve and basic metrics.
Subscribes to EventBus events (`FILL_EVENT` and `TICK_EVENT`) to update state.
"""
from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Deque, Dict, List, Optional
import math
import logging

from trade_core.core.event_bus import get_event_bus, FILL_EVENT, TICK_EVENT

logger = logging.getLogger(__name__)


@dataclass
class TradeRecord:
    symbol: str
    side: str
    quantity: float
    price: float
    timestamp: datetime
    pnl: Optional[float] = None


class PerformanceTracker:
    """Thread-safe performance tracker.

    Uses simple FIFO lot-matching per symbol to calculate realized P&L on sells.
    """

    def __init__(self):
        self._lock = threading.Lock()

        # trade stats
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        self.total_profit = 0.0
        self.total_loss = 0.0

        # equity curve: list of (timestamp, equity)
        self.equity_curve: List[tuple[datetime, float]] = []

        # open lots per symbol for FIFO matching: deque of (qty, price)
        self._lots: Dict[str, Deque[tuple[float, float]]] = {}

        # latest market prices
        self._prices: Dict[str, float] = {}

        # subscribe to events
        bus = get_event_bus()
        bus.subscribe(FILL_EVENT, self._on_fill)
        bus.subscribe(TICK_EVENT, self._on_tick)

    # --- event handlers ---
    def _on_tick(self, data: dict) -> None:
        try:
            symbol = data.get("symbol")
            price = float(data.get("price", 0.0))
        except Exception:
            return
        with self._lock:
            self._prices[symbol] = price

    def _on_fill(self, data: dict) -> None:
        # Expected payload: {'order_id':..., 'symbol':..., 'filled_qty': qty}
        order_id = data.get("order_id")
        symbol = data.get("symbol")
        filled_qty = float(data.get("filled_qty", 0.0))
        ts = datetime.now(timezone.utc)

        if not symbol or filled_qty == 0:
            return

        # attempt to get order details from order manager dynamically
        try:
            from trade_core.execution.order_manager import OrderManager
            from importlib import import_module

            # import order_manager module to access instances if needed
            # We assume OrderManager instances register orders accessible via import
        except Exception:
            pass

        # Try to infer side and price via OrderManager lookup
        side = None
        price = None
        try:
            from trade_core.execution import order_manager as om_mod
            # search for order in known managers (best-effort)
            # If tests use OrderManager instance inside TradingEngine, it will be found via module import
            # Try to find order by iterating objects in module (best-effort, not guaranteed)
            if hasattr(om_mod, "OrderManager"):
                # if there is a global manager variable, try common names
                possible_names = ["order_manager", "OM", "order_manager_instance"]
                for n in possible_names:
                    mgr = getattr(om_mod, n, None)
                    if mgr and hasattr(mgr, "get_order"):
                        ord_obj = mgr.get_order(order_id)
                        if ord_obj:
                            side = ord_obj.side
                            price = ord_obj.price
                            break
        except Exception:
            pass

        # As fallback, try to import trading_engine to inspect its OrderManager
        if side is None or price is None:
            try:
                import importlib
                te = importlib.import_module("trade_core.engine.trading_engine")
                mgr = getattr(te, "OrderManager", None) or getattr(te, "order_manager", None) or getattr(te, "order_manager_instance", None) or getattr(te, "execution_adapter", None)
            except Exception:
                mgr = None
            try:
                # prefer engine instance if present
                emgr = getattr(te, "order_manager", None)
                if emgr and hasattr(emgr, "get_order"):
                    ord_obj = emgr.get_order(order_id)
                    if ord_obj:
                        side = ord_obj.side
                        price = ord_obj.price
            except Exception:
                pass

        # If still missing price, use last market price
        with self._lock:
            if price is None:
                price = self._prices.get(symbol, 0.0)

        if price is None:
            price = 0.0

        # Now process the fill
        pnl_total = 0.0
        realized_pnls: List[float] = []
        with self._lock:
            lots = self._lots.setdefault(symbol, deque())
            if side and side.upper() == "BUY":
                # add lot
                lots.append((filled_qty, price))
                # no realized pnl on buy
            else:
                # SELL -> consume lots FIFO and compute realized pnl
                remaining = filled_qty
                while remaining > 0 and lots:
                    lot_qty, lot_price = lots[0]
                    take = min(remaining, lot_qty)
                    pnl = take * (price - lot_price)
                    pnl_total += pnl
                    realized_pnls.append(pnl)
                    remaining -= take
                    if take == lot_qty:
                        lots.popleft()
                    else:
                        lots[0] = (lot_qty - take, lot_price)

            # update trade counts: count this fill as a trade
            self.total_trades += 1

            # classify realized pnl into wins/losses
            for r in realized_pnls:
                if r > 0:
                    self.winning_trades += 1
                    self.total_profit += r
                elif r < 0:
                    self.losing_trades += 1
                    self.total_loss += abs(r)

            # record trade record (optional)
            # update equity curve: compute equity = cash + sum(lots*price)
            # For cash, we cannot reliably query cash here; best-effort: try to access PortfolioManager
            cash = None
            try:
                import importlib
                te = importlib.import_module("trade_core.engine.trading_engine")
                pm = getattr(te, "portfolio", None) or getattr(te, "portfolio_manager", None)
                if pm and hasattr(pm, "portfolio_snapshot"):
                    snap = pm.portfolio_snapshot()
                    cash = float(snap.get("cash", 0.0))
            except Exception:
                cash = None

            # compute positions value using market price if available else lot price
            pos_value = 0.0
            for sym, dq in self._lots.items():
                last_price = self._prices.get(sym)
                for q, p in dq:
                    val_price = last_price if last_price is not None else p
                    pos_value += q * val_price

            equity = None
            if cash is not None:
                equity = cash + pos_value
            else:
                # fallback: sum of realized pnl over time + pos value
                equity = pos_value + (self.total_profit - self.total_loss)

            self.equity_curve.append((datetime.now(timezone.utc), equity))

        # update totals logged
        logger.info("PERF fill symbol=%s qty=%s price=%s pnl=%s equity=%s", symbol, filled_qty, price, pnl_total, equity)

    # --- metrics / reports ---
    def get_metrics(self) -> Dict[str, float]:
        with self._lock:
            win_rate = (self.winning_trades / self.total_trades) if self.total_trades else 0.0
            profit_factor = (self.total_profit / self.total_loss) if self.total_loss else (float("inf") if self.total_profit > 0 else 0.0)
            max_dd = self._compute_max_drawdown()
            sharpe = self._compute_sharpe_ratio()

            return {
                "total_trades": float(self.total_trades),
                "winning_trades": float(self.winning_trades),
                "losing_trades": float(self.losing_trades),
                "total_profit": float(self.total_profit),
                "total_loss": float(self.total_loss),
                "win_rate": win_rate,
                "profit_factor": profit_factor,
                "max_drawdown": max_dd,
                "sharpe_ratio": sharpe,
            }

    def _compute_max_drawdown(self) -> float:
        # equity_curve: list of (ts, equity)
        with self._lock:
            values = [e for _, e in self.equity_curve if e is not None]
        if not values:
            return 0.0
        peak = values[0]
        max_dd = 0.0
        for v in values:
            if v > peak:
                peak = v
            dd = (v - peak) / peak if peak != 0 else 0.0
            if dd < max_dd:
                max_dd = dd
        return max_dd * 100.0

    def _compute_sharpe_ratio(self) -> float:
        # simplified: mean(return) / std(return) * sqrt(252) where returns are daily pct changes
        with self._lock:
            values = [e for _, e in self.equity_curve if e is not None]
        if len(values) < 2:
            return 0.0
        returns = []
        for i in range(1, len(values)):
            prev = values[i - 1]
            cur = values[i]
            if prev == 0:
                continue
            returns.append((cur - prev) / prev)
        if not returns:
            return 0.0
        mean_r = sum(returns) / len(returns)
        var = sum((r - mean_r) ** 2 for r in returns) / len(returns)
        std = math.sqrt(var)
        if std == 0:
            return float("inf") if mean_r > 0 else 0.0
        # annualize assuming returns are per-step; can't know step freq—skip annualization
        return mean_r / std

    def print_summary(self) -> None:
        m = self.get_metrics()
        print("Total trades:", int(m["total_trades"]))
        print("Win rate:", f"{m['win_rate']*100:.1f}%")
        pf = m["profit_factor"]
        print("Profit factor:", f"{pf:.2f}" if pf != float("inf") else "inf")
        print("Max drawdown:", f"{m['max_drawdown']:.2f}%")
        print("Sharpe ratio:", f"{m['sharpe_ratio']:.2f}")
