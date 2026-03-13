from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Callable, Dict, Any, Iterable, List, Optional
from random import Random


class MarketDataStream:
    """Market data stream that can connect to real sources or simulate data.

    Methods:
        connect(): establish connection (no-op for simulator)
        subscribe(symbols): subscribe to symbols (simulator stores list)
        start_stream(callback): start streaming bars to callback(bar)

    The callback may be a coroutine function or regular function.
    """

    def __init__(self, bars: Optional[Iterable[Dict[str, Any]]] = None) -> None:
        self._bars: List[Dict[str, Any]] = list(bars) if bars is not None else []
        self._symbols: List[str] = []
        self._running = False

    def connect(self, endpoint: Optional[str] = None) -> None:
        """Connect to market data endpoint (simulator is no-op)."""
        return None

    def subscribe(self, symbols: Iterable[str]) -> None:
        self._symbols = list(symbols)

    async def start_stream(self, callback: Callable[[Dict[str, Any]], None | asyncio.Future] | None = None, event_bus: Any | None = None, interval: float = 0.0) -> None:
        """Start streaming stored bars to `callback` or publish MarketDataEvent to `event_bus`.

        If `interval` > 0 sleep between bars to simulate real-time.
        """
        from traderoot.events.events import MarketDataEvent

        self._running = True
        for bar in self._bars:
            if not self._running:
                break
            # publish to event bus if provided
            if event_bus is not None:
                try:
                    mde = MarketDataEvent(symbol=bar.get("symbol"), price=float(bar.get("price")), timestamp=bar.get("timestamp"))
                    event_bus.publish(mde)
                except Exception:
                    pass

            # also call callback for backward compatibility
            if callback is not None:
                if asyncio.iscoroutinefunction(callback):
                    await callback(bar)
                else:
                    callback(bar)

            if interval > 0:
                await asyncio.sleep(float(interval))

    def stop(self) -> None:
        self._running = False

    def load_price_walk(self, symbol: str, start_price: float = 100.0, steps: int = 100, drift: float = 0.0, vol: float = 1.0, seed: Optional[int] = None) -> None:
        rng = Random(seed or 0)
        ts = datetime.utcnow()
        price = float(start_price)
        bars: List[Dict[str, Any]] = []
        for i in range(int(steps)):
            price += drift + (rng.random() - 0.5) * vol
            bars.append({"timestamp": ts + timedelta(seconds=i), "symbol": symbol, "price": float(price)})
        self._bars = bars

    def set_bars(self, bars: Iterable[Dict[str, Any]]) -> None:
        self._bars = list(bars)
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
