from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable, Dict, Any, Generator
from random import Random


class MarketDataStream:
    """Simple in-memory market data stream generator for demos.

    Can be constructed from a provided list of bars or by generating a
    synthetic random-walk price series for a symbol.
    """

    def __init__(self, bars: Iterable[Dict[str, Any]] | None = None) -> None:
        if bars is not None:
            self._bars = list(bars)
        else:
            self._bars = []

    def from_price_walk(self, symbol: str, start_price: float = 100.0, steps: int = 100, drift: float = 0.0, vol: float = 1.0, seed: int | None = None) -> Generator[Dict[str, Any], None, None]:
        rng = Random(seed or 0)
        ts = datetime.utcnow()
        price = float(start_price)
        for i in range(int(steps)):
            # random walk
            price += drift + (rng.random() - 0.5) * vol
            yield {"timestamp": ts + timedelta(seconds=i), "symbol": symbol, "price": float(price)}

    def __iter__(self):
        return iter(self._bars)
