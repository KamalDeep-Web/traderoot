from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List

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


@dataclass
class FillEvent:
    order_id: str
    symbol: str
    quantity: float
    price: float
    timestamp: datetime


@dataclass
class RiskRejectEvent:
    order: Dict[str, Any]
    reason: str
