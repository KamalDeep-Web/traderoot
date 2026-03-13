from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from traderoot.events.events import RiskRejectEvent


class LiveRiskManager:
    """Realtime risk manager enforcing simple rules and publishing rejects.

    Parameters:
        max_position_size: maximum allowed position size per symbol (absolute qty)
        max_daily_loss: maximum allowed cumulative daily loss (positive number)
        max_order_value: maximum allowed single order value (price * qty)
        event_bus: optional EventBus to publish RiskRejectEvent
        get_position: optional callable(symbol) -> current_position_qty
    """

    def __init__(
        self,
        max_position_size: Optional[float] = None,
        max_daily_loss: Optional[float] = None,
        max_order_value: Optional[float] = None,
        event_bus: Optional[Any] = None,
        get_position: Optional[Callable[[str], float]] = None,
    ) -> None:
        self.max_position_size = float(max_position_size) if max_position_size is not None else None
        self.max_daily_loss = float(max_daily_loss) if max_daily_loss is not None else None
        self.max_order_value = float(max_order_value) if max_order_value is not None else None
        self.event_bus = event_bus
        self.get_position = get_position

        self.daily_pnl = 0.0
        self.kill_switch = False

    def _publish_reject(self, order: Dict[str, Any], reason: str) -> None:
        try:
            evt = RiskRejectEvent(order=order, reason=reason)
            if self.event_bus is not None:
                try:
                    self.event_bus.publish(evt)
                except Exception:
                    pass
            # keep local record for testing/inspection
            try:
                if not hasattr(self, "rejects"):
                    self.rejects = []
                self.rejects.append({"order": order, "reason": reason})
            except Exception:
                pass
        except Exception:
            pass

    def validate_order(self, order: Dict[str, Any]) -> bool:
        """Validate an order dict. Returns True if allowed, False if rejected.

        Order expected fields: `symbol`, `qty`, `price` (price optional if market)
        """
        if self.kill_switch:
            self._publish_reject(order, "kill_switch_engaged")
            return False

        try:
            qty = float(order.get("qty", 0.0))
        except Exception:
            qty = 0.0
        try:
            price = float(order.get("price", 0.0))
        except Exception:
            price = 0.0

        # check order value
        if self.max_order_value is not None:
            if (price * qty) > self.max_order_value:
                self._publish_reject(order, "exceeds_max_order_value")
                return False

        # check position size limit
        symbol = order.get("symbol")
        if self.max_position_size is not None and symbol is not None:
            current = 0.0
            if self.get_position is not None:
                try:
                    current = float(self.get_position(symbol) or 0.0)
                except Exception:
                    current = 0.0
            # assume order qty adds to absolute position for validation
            if abs(current + qty) > self.max_position_size:
                self._publish_reject(order, "exceeds_max_position_size")
                return False

        return True

    def update_pnl(self, pnl: float) -> None:
        """Update running daily PnL. If limit exceeded, engage kill switch and publish event."""
        try:
            self.daily_pnl += float(pnl)
        except Exception:
            return
        if self.max_daily_loss is not None:
            if -self.daily_pnl >= float(self.max_daily_loss):
                # engage kill switch
                self.kill_switch = True
                # publish a risk event with no order context
                self._publish_reject({}, "max_daily_loss_exceeded")

    def register(self, event_bus: Any) -> None:
        """Register this risk manager with an EventBus so it can publish events."""
        try:
            self.event_bus = event_bus
        except Exception:
            pass
