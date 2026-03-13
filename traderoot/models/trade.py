from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Trade:
    """Represents a single trade lifecycle.

    Attributes:
        symbol: Instrument symbol (e.g. 'AAPL').
        entry_time: Timestamp when trade was opened.
        exit_time: Timestamp when trade was closed, or None if open.
        entry_price: Fill price at entry.
        exit_price: Fill price at exit, or None if open.
        qty: Quantity traded (positive number).
        side: "LONG" or "SHORT".
        pnl: Realized profit and loss for the trade (0.0 until closed).
    """

    symbol: str
    entry_time: datetime
    exit_time: Optional[datetime]
    entry_price: float
    exit_price: Optional[float]
    qty: float
    side: str
    pnl: float = 0.0

    def is_open(self) -> bool:
        """Return True if the trade is still open (no exit_time)."""
        return self.exit_time is None
