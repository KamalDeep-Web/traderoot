"""RiskEngine: enforce position and exposure rules in live trading.

The RiskEngine will provide APIs to check proposed orders, compute available
position sizing and enforce stop-loss / circuit breakers.
"""

from __future__ import annotations

from typing import Any


class RiskEngine:
    def __init__(self, limits: Any = None) -> None:
        self.limits = limits

    def authorize(self, order: dict) -> bool:
        """Return True if the order is within risk limits."""
        raise NotImplementedError
