"""Broker interface abstraction for live/paper execution.

Define a standard interface for placing and cancelling orders so different
connectors can be swapped without changing higher-level logic.
"""

from __future__ import annotations

from typing import Any


class BrokerInterface:
    def place_order(self, order: dict) -> dict:
        """Place an order and return execution stub/confirmation."""
        raise NotImplementedError

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an outstanding order."""
        raise NotImplementedError
