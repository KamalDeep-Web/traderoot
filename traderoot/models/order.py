from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Order:
    """Simple order dataclass used by live trading components."""

    symbol: str
    side: str  # 'BUY' or 'SELL'
    quantity: float
    price: float
    order_type: str = "MARKET"
    timestamp: datetime = field(default_factory=datetime.utcnow)
    order_id: Optional[str] = None
