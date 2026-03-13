"""PaperBroker: simple in-process broker for testing live strategies.

Implements `BrokerInterface` with deterministic, immediate fills and no
external connectivity. Useful for dry-run validation of the live stack.
"""

from __future__ import annotations

from typing import Any

from .broker_interface import BrokerInterface


class PaperBroker(BrokerInterface):
    def place_order(self, order: dict) -> dict:
        # immediate simulated fill
        return {"status": "filled", "order_id": order.get("order_id"), "filled_qty": order.get("quantity"), "fill_price": order.get("price")}

    def cancel_order(self, order_id: str) -> bool:
        return True
