from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass
class Position:
    size: float = 0.0
    avg_price: float = 0.0


class PortfolioManager:
    """Tracks cash and positions per symbol.

    - `update_on_fill` should be called when an order fills to update state.
    - positions allow fractional sizes.
    """

    def __init__(self, starting_cash: float) -> None:
        if starting_cash < 0:
            raise ValueError("starting_cash must be non-negative")
        self._cash: float = float(starting_cash)
        self._positions: Dict[str, Position] = {}

    @property
    def available_cash(self) -> float:
        return self._cash

    def get_position(self, symbol: str) -> Position:
        return self._positions.get(symbol, Position())

    def get_position_size(self, symbol: str) -> float:
        return self.get_position(symbol).size

    def update_on_fill(self, symbol: str, quantity: float, price: float) -> None:
        """Update portfolio after an execution fill.

        Args:
            symbol: instrument symbol
            quantity: positive for buy, negative for sell
            price: fill price
        """
        if price < 0:
            raise ValueError("price must be non-negative")

        pos = self._positions.get(symbol)
        if pos is None:
            pos = Position()
            self._positions[symbol] = pos

        # update cash
        cost = quantity * price
        self._cash -= cost

        # update position average price
        new_size = pos.size + quantity
        if pos.size == 0 or quantity == 0:
            # starting fresh or no change
            pos.avg_price = price if new_size != 0 else 0.0
        else:
            # weighted avg when increasing in same direction
            if (pos.size > 0 and new_size > 0) or (pos.size < 0 and new_size < 0):
                total_notional = pos.avg_price * abs(pos.size) + price * abs(quantity)
                pos.avg_price = total_notional / abs(new_size)
            else:
                # reducing or flipping position -> set avg_price to fill price for remaining side
                pos.avg_price = price if new_size != 0 else 0.0

        pos.size = new_size
        # metrics hook (best-effort)
        try:
            from traderoot.monitor.event_metrics import METRICS

            try:
                METRICS.incr("portfolio_updates")
                # set simple portfolio value gauge as cash proxy
                METRICS.set("portfolio_value", int(self._cash))
            except Exception:
                pass
        except Exception:
            pass

    def portfolio_snapshot(self) -> Dict[str, Dict[str, float]]:
        """Return a lightweight snapshot of positions and cash."""
        return {
            "cash": self._cash,
            "positions": {s: {"size": p.size, "avg_price": p.avg_price} for s, p in self._positions.items()},
        }
