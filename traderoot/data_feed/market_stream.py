"""Market stream connectors for websocket and streaming APIs.

This module will manage subscriptions, parsing and dispatch of live ticks.
"""

from __future__ import annotations

from typing import Any


class MarketStream:
    def connect(self, endpoint: str) -> None:
        """Connect to the market data endpoint."""
        raise NotImplementedError

    def subscribe(self, symbol: str) -> None:
        """Subscribe to a symbol's tick/candle stream."""
        raise NotImplementedError
