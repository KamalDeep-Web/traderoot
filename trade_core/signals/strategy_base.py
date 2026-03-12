"""Strategy base interface for TradeRoot SignalEngine.

Strategies should implement `generate(candle) -> str` and return one of:
    - "BUY"
    - "SELL"
    - "HOLD"

SignalEngine uses a strategy instance by calling `strategy.generate(candle)` for
each incoming candle. Strategies may maintain internal state (e.g., price
history, indicators) and should be safe to use in a single-threaded signal
generation context.
"""
from __future__ import annotations

from typing import Any


class Strategy:
    """Base strategy class.

    Subclass and override `generate` to implement strategy logic.
    """

    def generate(self, candle: Any) -> str:
        """Generate a trading signal for the provided `candle`.

        Args:
            candle: an object with at least `open, high, low, close, volume, timestamp`

        Returns:
            One of: "BUY", "SELL", "HOLD".
        """
        raise NotImplementedError()
