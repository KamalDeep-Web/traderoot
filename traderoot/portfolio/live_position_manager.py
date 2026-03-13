from __future__ import annotations

from typing import Dict, Any
from dataclasses import dataclass


@dataclass
class Position:
    quantity: float = 0.0
    avg_price: float = 0.0
    realized_pnl: float = 0.0
    last_price: float = 0.0


class LivePositionManager:
    """Track live positions per symbol and update on fills.

    - update_fill(fill_event): update internal position on a FillEvent
    - get_position(symbol): returns dict with `quantity`, `avg_price`,
      `realized_pnl`, and `unrealized_pnl` (uses last seen price)
    """

    def __init__(self) -> None:
        self._positions: Dict[str, Position] = {}

    def update_fill(self, fill_event: Any) -> None:
        """Update position state based on a FillEvent-like object.

        Expects fill_event to expose: `symbol`, `quantity`, `price`.
        `quantity` may be signed (positive = buy/long, negative = sell/cover).
        """
        symbol = getattr(fill_event, "symbol", None)
        if symbol is None:
            return

        qty = float(getattr(fill_event, "quantity", 0.0) or 0.0)
        price = float(getattr(fill_event, "price", 0.0) or 0.0)

        pos = self._positions.get(symbol)
        if pos is None:
            pos = Position()
            self._positions[symbol] = pos

        current_qty = pos.quantity
        current_avg = pos.avg_price

        # update last market/fill price
        pos.last_price = price

        # no existing position
        if current_qty == 0.0:
            pos.quantity = qty
            pos.avg_price = price if qty != 0.0 else 0.0
            return

        # same direction -> weighted average price
        if (current_qty > 0 and qty > 0) or (current_qty < 0 and qty < 0):
            new_qty = current_qty + qty
            if new_qty != 0.0:
                pos.avg_price = (current_qty * current_avg + qty * price) / new_qty
            else:
                pos.avg_price = 0.0
            pos.quantity = new_qty
            return

        # opposite direction -> closing or flipping
        # amount that actually closes the existing position
        if abs(qty) <= abs(current_qty):
            closed = abs(qty)
            if current_qty > 0:
                # closing long via sell
                pos.realized_pnl += closed * (price - current_avg)
            else:
                # closing short via buy
                pos.realized_pnl += closed * (current_avg - price)

            pos.quantity = current_qty + qty
            # if we closed fully, reset avg_price
            if abs(pos.quantity) < 1e-12:
                pos.quantity = 0.0
                pos.avg_price = 0.0
            return

        # flip: closed existing and open new position in opposite direction
        closed = abs(current_qty)
        if current_qty > 0:
            pos.realized_pnl += closed * (price - current_avg)
        else:
            pos.realized_pnl += closed * (current_avg - price)

        # new open quantity after flip
        new_qty = current_qty + qty
        pos.quantity = new_qty
        # set avg price for newly opened side to the fill price
        pos.avg_price = price if new_qty != 0.0 else 0.0

    def get_position(self, symbol: str) -> Dict[str, Any]:
        """Return a snapshot of the position for `symbol`.

        Returns: {quantity, avg_price, realized_pnl, unrealized_pnl}
        """
        pos = self._positions.get(symbol)
        if pos is None:
            return {"quantity": 0.0, "avg_price": 0.0, "realized_pnl": 0.0, "unrealized_pnl": 0.0}

        # unrealized pnl = (last_price - avg_price) * quantity
        unrealized = 0.0
        try:
            unrealized = (pos.last_price - pos.avg_price) * pos.quantity
        except Exception:
            unrealized = 0.0

        return {
            "quantity": float(pos.quantity),
            "avg_price": float(pos.avg_price),
            "realized_pnl": float(pos.realized_pnl),
            "unrealized_pnl": float(unrealized),
        }

    def get_all_positions(self) -> Dict[str, Dict[str, Any]]:
        """Return all tracked positions as a mapping symbol -> position snapshot."""
        out: Dict[str, Dict[str, Any]] = {}
        for sym, pos in self._positions.items():
            try:
                unrealized = (pos.last_price - pos.avg_price) * pos.quantity
            except Exception:
                unrealized = 0.0
            out[sym] = {
                "quantity": float(pos.quantity),
                "avg_price": float(pos.avg_price),
                "realized_pnl": float(pos.realized_pnl),
                "unrealized_pnl": float(unrealized),
            }
        return out
