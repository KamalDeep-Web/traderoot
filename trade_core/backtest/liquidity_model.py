"""Deterministic liquidity model for backtesting.

Simulates available tradable quantity based on market volume and configurable
constraints. Deterministic behavior is achieved by seeding from the order id.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Dict, Any
from random import Random
import logging

from trade_core.core.event_bus import get_event_bus, CANDLE_EVENT

logger = logging.getLogger(__name__)


@dataclass
class LiquidityConfig:
    """Configuration for liquidity constraints.

    max_volume_ratio: maximum fraction of market volume available to a single order
    min_fill_ratio: minimum acceptable fraction of order quantity for a fill to occur
    enable_liquidity_constraints: whether to enforce liquidity limits
    seed: optional seed for deterministic behavior
    """

    max_volume_ratio: float = 0.1
    min_fill_ratio: float = 0.2
    enable_liquidity_constraints: bool = True
    seed: Optional[int] = None


class LiquidityModel:
    """Compute fillable quantities given market volume and an order.

    The model is intentionally simple: it caps the maximum fill to
    `max_volume_ratio * market_volume`. If the capped quantity is smaller than
    `min_fill_ratio * order_qty`, the model returns 0 (no fill).

    Deterministic randomness (if used) is seeded from the order id so results
    are reproducible across runs.
    """

    def __init__(self, config: Optional[LiquidityConfig] = None) -> None:
        self.config = config or LiquidityConfig()
        # remaining tradable volume per symbol (resets on new candle)
        self.remaining_volume_by_symbol: Dict[str, float] = {}

        # subscribe to candle events to reset remaining volume per symbol
        try:
            bus = get_event_bus()
            bus.subscribe(CANDLE_EVENT, self._on_candle)
        except Exception:
            logger.exception("Failed to subscribe LiquidityModel to CANDLE_EVENT")

    def _seed(self, order: Dict[str, Any]) -> int:
        if self.config.seed is not None:
            return int(self.config.seed)
        oid = order.get("order_id")
        if isinstance(oid, str) and len(oid) >= 8:
            try:
                return int(oid[:8], 16)
            except Exception:
                return 0
        return 0

    def compute_fill_quantity(self, order: Dict[str, Any], market_volume: Optional[float]) -> float:
        """Return the maximum quantity that can be filled for `order` given `market_volume`.

        If `market_volume` is None or liquidity constraints are disabled, returns the
        full requested quantity.
        """
        qty = float(order.get("quantity", 0.0))
        symbol = order.get("symbol")

        # determine available volume for this symbol
        if symbol is not None and symbol in self.remaining_volume_by_symbol:
            available_volume = float(self.remaining_volume_by_symbol.get(symbol, 0.0))
        else:
            available_volume = market_volume if market_volume is not None else None
        if not self.config.enable_liquidity_constraints:
            return qty

        if available_volume is None or (isinstance(available_volume, (int, float)) and available_volume <= 0):
            # no volume information -> be conservative and allow min_fill_ratio of order
            max_fill = qty * float(self.config.min_fill_ratio)
        else:
            max_fill = float(self.config.max_volume_ratio) * float(available_volume)

        # deterministic small randomness could be applied here if desired
        # ensure we don't return more than requested
        allowed = min(qty, max_fill)

        # if allowed is below minimum acceptable fill, consider it unfillable
        if allowed < float(self.config.min_fill_ratio) * qty:
            return 0.0

        # consume allowed volume from remaining if symbol tracked
        if symbol is not None and symbol in self.remaining_volume_by_symbol:
            try:
                self.remaining_volume_by_symbol[symbol] = max(0.0, float(self.remaining_volume_by_symbol[symbol]) - allowed)
            except Exception:
                pass

        return float(allowed)

    def _on_candle(self, data: Any) -> None:
        """Reset remaining volume for the symbol when a new candle arrives.

        Accepts either a dict {'symbol':symbol,'candle':candle} or a candle-like object.
        """
        try:
            symbol = None
            volume = None
            if isinstance(data, dict):
                symbol = data.get("symbol")
                candle = data.get("candle")
                if candle is not None:
                    volume = getattr(candle, "volume", None)
                if volume is None:
                    volume = data.get("volume")
            else:
                # candle-like object; we can't determine symbol safely
                symbol = getattr(data, "symbol", None)
                volume = getattr(data, "volume", None)

            if symbol is None:
                return

            if volume is None:
                return

            self.remaining_volume_by_symbol[symbol] = float(volume)
        except Exception:
            logger.exception("Failed to reset liquidity for candle event")


# module-level default instance for shared state across execution model instances
_DEFAULT_LIQUIDITY_MODEL: LiquidityModel | None = None

def get_default_liquidity_model() -> LiquidityModel:
    global _DEFAULT_LIQUIDITY_MODEL
    if _DEFAULT_LIQUIDITY_MODEL is None:
        _DEFAULT_LIQUIDITY_MODEL = LiquidityModel(LiquidityConfig())
    return _DEFAULT_LIQUIDITY_MODEL
