from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Position:
    """Represents an open position for a single symbol.

    Attributes:
        symbol: Instrument symbol.
        qty: Position quantity (positive number).
        avg_price: Average entry price.
        side: "LONG" or "SHORT".
    """

    symbol: str
    qty: float
    avg_price: float
    side: str

    def unrealized_pnl(self, price: float) -> float:
        """Compute unrealized PnL given a current market price.

        For LONG positions: (price - avg_price) * qty
        For SHORT positions: (avg_price - price) * qty
        """
        if self.side.upper() == "LONG":
            return (price - self.avg_price) * self.qty
        return (self.avg_price - price) * self.qty
