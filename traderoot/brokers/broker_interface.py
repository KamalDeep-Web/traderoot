"""Broker interface abstraction for live/paper execution.

Defines the standard methods expected from broker connectors used by the
LiveTradingEngine and OrderRouter.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BrokerInterface(ABC):
    @abstractmethod
    def connect(self) -> None:
        pass

    @abstractmethod
    def submit_order(self, order: Dict[str, Any]) -> Dict[str, Any]:
        """Submit an order and return execution/confirmation."""

    @abstractmethod
    def cancel_order(self, order_id: str) -> bool:
        pass

    @abstractmethod
    def get_positions(self) -> Dict[str, float]:
        pass

    @abstractmethod
    def get_account_equity(self) -> float:
        pass

