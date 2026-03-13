"""Position limits and exposure helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class PositionLimits:
    """Configuration for position and exposure limits."""

    max_position_size: Optional[float] = None
    max_portfolio_exposure: Optional[float] = None

    def check_order(self, current_position: float, proposed_qty: float, portfolio_equity: float | None = None) -> bool:
        """Return True if the proposed order respects configured limits.

        Args:
            current_position: current position size for the symbol (signed)
            proposed_qty: proposed signed quantity (positive buy, negative sell)
            portfolio_equity: current portfolio equity to check exposure (optional)
        """
        # check per-symbol max position
        if self.max_position_size is not None:
            new_pos = abs(current_position + proposed_qty)
            if new_pos > float(self.max_position_size):
                return False

        # check portfolio exposure
        if self.max_portfolio_exposure is not None and portfolio_equity is not None:
            # approximate exposure as notional of proposed order / equity
            notional = abs(proposed_qty)
            if portfolio_equity <= 0:
                return False
            exposure = notional / float(portfolio_equity)
            if exposure > float(self.max_portfolio_exposure):
                return False

        return True
