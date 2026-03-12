from __future__ import annotations

from typing import Optional
import logging

from trade_core.portfolio.portfolio_manager import PortfolioManager


logger = logging.getLogger(__name__)


class RiskManager:
    """Simple risk gate to validate signals before execution.

    Args:
        max_position_size: absolute maximum position size per symbol (units of quantity)
        allow_short: whether short positions are permitted
    """

    def __init__(self, max_position_size: float, allow_short: bool = False) -> None:
        if max_position_size <= 0:
            raise ValueError("max_position_size must be positive")
        self.max_position_size = float(max_position_size)
        self.allow_short = bool(allow_short)

    def authorize(
        self,
        signal: str,
        symbol: str,
        proposed_quantity: float,
        price: float,
        portfolio: PortfolioManager,
    ) -> bool:
        """Return True if the proposed trade is allowed.

        Args:
            signal: "BUY" / "SELL" / "HOLD"
            symbol: instrument symbol
            proposed_quantity: positive for buy, negative for sell
            price: expected price (used for cash checks)
            portfolio: current portfolio manager instance
        """
        if signal.upper() == "HOLD":
            logger.debug("Risk check: HOLD signal - rejecting", extra={
                "signal": signal,
                "symbol": symbol,
                "requested_qty": proposed_quantity,
                "current_position": portfolio.get_position_size(symbol),
                "max_position_size": self.max_position_size,
                "portfolio_cash": getattr(portfolio, 'available_cash', None),
            })
            return False

        if proposed_quantity == 0:
            logger.debug("Risk reject: invalid quantity", extra={
                "signal": signal,
                "symbol": symbol,
                "requested_qty": proposed_quantity,
                "current_position": portfolio.get_position_size(symbol),
                "max_position_size": self.max_position_size,
                "portfolio_cash": getattr(portfolio, 'available_cash', None),
            })
            return False

        current = portfolio.get_position_size(symbol)
        new_position = current + proposed_quantity

        # enforce absolute max position size
        if abs(new_position) > self.max_position_size:
            logger.info(
                "Risk reject: position limit exceeded",
                extra={
                    "signal": signal,
                    "symbol": symbol,
                    "requested_qty": proposed_quantity,
                    "current_position": current,
                    "new_position": new_position,
                    "max_position_size": self.max_position_size,
                    "portfolio_cash": getattr(portfolio, 'available_cash', None),
                },
            )
            return False

        # buy check: ensure sufficient cash
        if proposed_quantity > 0:
            cost = proposed_quantity * price
            if cost > portfolio.available_cash:
                logger.info(
                    "Risk reject: insufficient cash",
                    extra={
                        "signal": signal,
                        "symbol": symbol,
                        "requested_qty": proposed_quantity,
                        "cost": cost,
                        "available_cash": portfolio.available_cash,
                        "current_position": current,
                        "max_position_size": self.max_position_size,
                    },
                )
                return False

        # sell check: prevent initiating shorts if not allowed
        if proposed_quantity < 0 and not self.allow_short:
            # allowed to sell up to current long position only
            if -proposed_quantity > current:
                logger.info(
                    "Risk reject: short not allowed or insufficient long position",
                    extra={
                        "signal": signal,
                        "symbol": symbol,
                        "requested_qty": proposed_quantity,
                        "current_position": current,
                        "max_position_size": self.max_position_size,
                        "portfolio_cash": getattr(portfolio, 'available_cash', None),
                    },
                )
                return False

        return True
