from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid

from traderoot.models.order import Order


@dataclass
class MarketDataEvent:
    symbol: str
    price: float
    timestamp: datetime


@dataclass
class SignalEvent:
    # flexible: strategies may emit one or more order-like dicts
    orders: List[Dict[str, Any]]


@dataclass
class OrderEvent:
    order: Dict[str, Any]
    # Flag set by the canonical risk component to indicate the order
    # was approved and may be routed to execution. Default False so
    # direct publishers cannot bypass risk checks.
    approved: bool = False
    # optional origin field to indicate manual execution source
    origin: Optional[str] = None


@dataclass
class FillEvent:
    order_id: str
    symbol: str
    quantity: float
    price: float
    timestamp: datetime


@dataclass
class RiskRejectEvent:
    # Backwards-compatible fields
    order: Optional[Dict[str, Any]] = None
    reason: Optional[str] = ""

    # Recommended structured fields for easier downstream handling
    symbol: Optional[str] = None
    strategy: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class TradeSuggestionEvent:
    symbol: str
    side: str
    entry_price: float
    quantity: float
    stop_loss: Optional[float]
    target_price: Optional[float]
    strategy_name: Optional[str]
    # additional required fields for decision support
    risk_reward_ratio: Optional[float] = None
    strategy_confidence: Optional[float] = None
    valid_until: Optional[datetime] = None
    # unique identifier for suggestion lifecycle tracking
    suggestion_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    # lifecycle state: PENDING, TRIGGERED, EXECUTED, MISSED, EXPIRED
    suggestion_state: str = "PENDING"
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class MissedTradeEvent:
    symbol: str
    entry_price: float
    reason: str
    strategy_name: Optional[str]
    suggestion_id: Optional[str] = None
    suggestion_state: str = "MISSED"
    timestamp: datetime = field(default_factory=datetime.utcnow)
