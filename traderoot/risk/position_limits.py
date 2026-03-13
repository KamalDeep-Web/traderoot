"""Position limits and exposure helpers."""

from __future__ import annotations

from typing import Any


class PositionLimits:
    def __init__(self, max_position: float | None = None) -> None:
        self.max_position = max_position

    def check(self, symbol: str, proposed_qty: float) -> bool:
        """Return True if proposed quantity is allowed by limits."""
        if self.max_position is None:
            return True
        return abs(proposed_qty) <= float(self.max_position)
