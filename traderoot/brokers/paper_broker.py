"""PaperBroker: simple in-process broker for testing live strategies.

Implements `BrokerInterface` with deterministic, immediate fills and no
external connectivity. Useful for dry-run validation of the live stack.
"""

from __future__ import annotations

from typing import Dict, Any
from datetime import datetime

from .broker_interface import BrokerInterface


class PaperBroker(BrokerInterface):
    """In-memory paper broker that simulates immediate fills and maintains positions."""

    def __init__(self, starting_cash: float = 100000.0) -> None:
        self.cash: float = float(starting_cash)
        self.positions: Dict[str, float] = {}
        self.fills: Dict[str, Dict[str, Any]] = {}

    def connect(self) -> None:
        return None

    def submit_order(self, order: Dict[str, Any]) -> Dict[str, Any]:
        # immediate fill simulation
        oid = order.get("order_id") or datetime.utcnow().isoformat()
        qty = float(order.get("quantity", 0.0))
        price = float(order.get("price", 0.0))
        side = (order.get("side") or "BUY").upper()
        signed = qty if side == "BUY" else -qty

        # update positions and cash
        sym = order.get("symbol")
        self.positions[sym] = float(self.positions.get(sym, 0.0) + signed)
        self.cash -= signed * price

        fill = {"order_id": oid, "symbol": sym, "filled_qty": qty, "fill_price": price, "timestamp": datetime.utcnow().isoformat()}
        self.fills[oid] = fill
        return {"status": "filled", "order_id": oid, "filled_qty": qty, "fill_price": price}

    def cancel_order(self, order_id: str) -> bool:
        return True

    def get_positions(self) -> Dict[str, float]:
        return dict(self.positions)

    def get_account_equity(self) -> float:
        # simple equity = cash + sum(position * price). We do not have prices here,
        # return cash as proxy for demo purposes.
        return float(self.cash)
