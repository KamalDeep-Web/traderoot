"""PaperBroker: simple in-process broker for testing live strategies.

Implements `BrokerInterface` with deterministic, immediate fills and no
external connectivity. Useful for dry-run validation of the live stack.
"""

from __future__ import annotations

from typing import Dict, Any
from datetime import datetime

from .broker_interface import BrokerInterface
try:
    # centralized settings
    from traderoot.config.config_loader import load_config
    from trade_core.backtest.execution_model import ExecutionConfig as BacktestExecutionConfig, ExecutionModel
except Exception:
    load_config = None
    BacktestExecutionConfig = None
    ExecutionModel = None


class PaperBroker(BrokerInterface):
    """In-memory paper broker that simulates immediate fills and maintains positions."""

    def __init__(self, starting_cash: float = 100000.0) -> None:
        self.cash: float = float(starting_cash)
        self.positions: Dict[str, float] = {}
        self.fills: Dict[str, Dict[str, Any]] = {}

    def connect(self) -> None:
        return None

    def submit_order(self, order: Dict[str, Any]) -> Dict[str, Any]:
        # use centralized ExecutionModel for simulated execution (slippage, latency)
        oid = order.get("order_id") or datetime.utcnow().isoformat()
        order = dict(order) if isinstance(order, dict) else order
        order["order_id"] = oid
        qty = float(order.get("quantity", order.get("qty", 0.0)))
        price = float(order.get("price", order.get("limit_price", 0.0)))
        side = (order.get("side") or "BUY").upper()

        try:
            # load settings and map to backtest execution config where available
            cfg = None
            if load_config is not None:
                settings = load_config()
                ex = settings.execution
                # map our settings to the backtest ExecutionConfig fields
                try:
                    # create a compatible ExecutionConfig for trade_core.backtest
                    cfg = BacktestExecutionConfig(
                        commission_rate=getattr(BacktestExecutionConfig, 'commission_rate', 0.0005),
                        slippage_bps=float(ex.slippage) * 10000.0,
                        spread_bps=getattr(BacktestExecutionConfig, 'spread_bps', 5.0),
                        allow_partial_fills=bool(ex.allow_partial_fills),
                        partial_fill_probability=float(ex.fill_probability),
                        latency_ms=int(ex.latency_ms) if ex.latency_ms is not None else None,
                    )
                except Exception:
                    cfg = BacktestExecutionConfig()

            if ExecutionModel is not None:
                model = ExecutionModel(cfg) if cfg is not None else ExecutionModel()
                fills = model.execute_order(order, market_price=price)
            else:
                raise Exception("ExecutionModel not available")
        except Exception:
            # fallback: immediate fill with no slippage
            fills = [{"filled_qty": qty, "fill_price": price, "commission": 0.0, "ts": datetime.utcnow()}]

        total_filled = 0.0
        last_price = price
        for f in fills:
            filled = float(f.get("filled_qty", 0.0))
            fprice = float(f.get("fill_price", price))
            total_filled += filled
            last_price = fprice

            # update positions and cash per fill
            sym = order.get("symbol")
            signed = filled if side == "BUY" else -filled
            self.positions[sym] = float(self.positions.get(sym, 0.0) + signed)
            try:
                self.cash -= signed * fprice
            except Exception:
                pass

        # If model produced partial fills, complete the remainder immediately
        if total_filled < qty:
            remaining = qty - total_filled
            # apply remaining as immediate fill at last_price
            try:
                sym = order.get("symbol")
                signed = remaining if side == "BUY" else -remaining
                self.positions[sym] = float(self.positions.get(sym, 0.0) + signed)
                try:
                    self.cash -= signed * last_price
                except Exception:
                    pass
            except Exception:
                pass
            total_filled += remaining

        # record last fill summary
        self.fills[oid] = {"order_id": oid, "symbol": order.get("symbol"), "filled_qty": total_filled, "fill_price": last_price, "timestamp": datetime.utcnow().isoformat()}

        status = "filled" if total_filled >= qty else ("partial" if total_filled > 0 else "no-fill")
        return {"status": status, "order_id": oid, "filled_qty": total_filled, "fill_price": last_price}

    def cancel_order(self, order_id: str) -> bool:
        return True

    def get_positions(self) -> Dict[str, float]:
        return dict(self.positions)

    def get_account_equity(self) -> float:
        # simple equity = cash + sum(position * price). We do not have prices here,
        # return cash as proxy for demo purposes.
        return float(self.cash)
