"""Lightweight deterministic execution model for backtesting.

Provides commission, slippage, spread and optional partial fills.

Classes:
    ExecutionConfig: simple config container for execution parameters
    ExecutionModel: performs simulated execution of orders

The model is deterministic per-order by seeding its PRNG from the order id.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Any, Optional
from random import Random
from datetime import datetime, timezone

try:
    from trade_core.backtest.liquidity_model import LiquidityModel, LiquidityConfig
except Exception:
    LiquidityModel = None
    LiquidityConfig = None
try:
    from trade_core.backtest.market_impact_model import MarketImpactModel, MarketImpactConfig
except Exception:
    MarketImpactModel = None
    MarketImpactConfig = None


@dataclass
class ExecutionConfig:
    """Configuration for the ExecutionModel.

    commission_rate: proportion charged per filled notional (e.g. 0.0005 == 0.05%)
    slippage_bps: basis points of slippage applied against trader (bps / 10000)
    spread_bps: total quoted spread in basis points (split equally between bid/ask)
    allow_partial_fills: whether fills may be produced in multiple parts
    partial_fill_probability: probability in [0,1] that a given order will be partially filled when partials allowed
    latency_ms: optional latency in milliseconds (not used currently)
    seed: optional deterministic seed for PRNG behavior
    """

    commission_rate: float = 0.0005
    slippage_bps: float = 1.0
    spread_bps: float = 5.0
    allow_partial_fills: bool = False
    partial_fill_probability: float = 0.5
    latency_ms: Optional[int] = None
    seed: Optional[int] = None


class ExecutionModel:
    """Simulate order execution against a simple market model.

    Methods are lightweight and deterministic when given an order id (seeded PRNG).
    """

    def __init__(self, config: Optional[ExecutionConfig] = None) -> None:
        self.config = config or ExecutionConfig()
        # initialize a persistent liquidity model if available
        try:
            # prefer a shared default liquidity model if provided
            from trade_core.backtest.liquidity_model import get_default_liquidity_model

            self.liquidity_model = get_default_liquidity_model()
        except Exception:
            try:
                if LiquidityModel is not None:
                    lcfg = LiquidityConfig() if LiquidityConfig is not None else None
                    self.liquidity_model = LiquidityModel(lcfg)
                else:
                    self.liquidity_model = None
            except Exception:
                self.liquidity_model = None

    def execute_order(self, order: Dict[str, Any], market_price: float, latency_ms: int | None = None, market_volume: float | None = None) -> List[Dict[str, Any]]:
        """Execute an order and return a list of fill records.

        Each fill record contains at minimum: `filled_qty`, `fill_price`, `commission`.
        """
        # build deterministic RNG from order id where possible
        seed = self.config.seed
        oid = order.get("order_id")
        if seed is None and isinstance(oid, str) and len(oid) >= 8:
            try:
                seed = int(oid[:8], 16)
            except Exception:
                seed = 0

        rng = Random(seed)

        qty = float(order.get("quantity", 0.0))
        side = (order.get("side") or "BUY").upper()

        # determine liquidity limit if a model is available
        max_fill_allowed = qty
        if getattr(self, "liquidity_model", None) is not None:
            try:
                max_fill_allowed = self.liquidity_model.compute_fill_quantity(order, market_volume)
            except Exception:
                max_fill_allowed = qty

        # Decide if partial fills should occur
        partials = False
        if self.config.allow_partial_fills and rng.random() < float(self.config.partial_fill_probability):
            partials = True

        fills: List[Dict[str, Any]] = []

        if not partials:
            # if liquidity caps below requested qty, produce a single partial fill
            to_fill = qty if max_fill_allowed >= qty else max_fill_allowed
            if to_fill <= 0.0:
                return []
            fill_price = self._apply_spread_and_slippage(market_price, side, rng)
            # apply market impact if configured
            try:
                if getattr(self, "market_impact_model", None) is None and MarketImpactModel is not None:
                    self.market_impact_model = MarketImpactModel(MarketImpactConfig())
            except Exception:
                self.market_impact_model = None

            # determine available volume for impact calculation
            symbol = order.get("symbol")
            available_volume = None
            if getattr(self, "liquidity_model", None) is not None and symbol is not None:
                available_volume = getattr(self.liquidity_model, "remaining_volume_by_symbol", {}).get(symbol, market_volume)
            else:
                available_volume = market_volume

            if getattr(self, "market_impact_model", None) is not None:
                try:
                    fill_price = self.market_impact_model.apply_impact(order, available_volume, fill_price, side, executed_qty=to_fill)
                except Exception:
                    pass
            commission = abs(to_fill) * fill_price * float(self.config.commission_rate)
            ts = datetime.now(timezone.utc)
            if latency_ms is not None:
                from datetime import timedelta

                ts = ts + timedelta(milliseconds=int(latency_ms))
            fills.append({"filled_qty": to_fill, "fill_price": fill_price, "commission": commission, "ts": ts})
            return fills

        # partial fill simulation: split into 2-4 chunks deterministically
        parts = rng.randint(2, 4)
        remaining = min(qty, max_fill_allowed)
        for i in range(parts):
            if i == parts - 1:
                part_qty = remaining
            else:
                # each part gets a fraction between 20%-60% of remaining
                frac = 0.2 + rng.random() * 0.4
                part_qty = max(0.0, round(remaining * frac, 8))
                # ensure not zero
                if part_qty <= 0.0:
                    part_qty = round(remaining, 8)

            remaining = round(max(0.0, remaining - part_qty), 8)
            fill_price = self._apply_spread_and_slippage(market_price, side, rng)
            # apply market impact per-part
            try:
                if getattr(self, "market_impact_model", None) is None and MarketImpactModel is not None:
                    self.market_impact_model = MarketImpactModel(MarketImpactConfig())
            except Exception:
                self.market_impact_model = None

            symbol = order.get("symbol")
            available_volume = None
            if getattr(self, "liquidity_model", None) is not None and symbol is not None:
                available_volume = getattr(self.liquidity_model, "remaining_volume_by_symbol", {}).get(symbol, market_volume)
            else:
                available_volume = market_volume

            if getattr(self, "market_impact_model", None) is not None:
                try:
                    fill_price = self.market_impact_model.apply_impact(order, available_volume, fill_price, side, executed_qty=part_qty)
                except Exception:
                    pass
            commission = abs(part_qty) * fill_price * float(self.config.commission_rate)
            ts = datetime.now(timezone.utc)
            if latency_ms is not None:
                from datetime import timedelta

                ts = ts + timedelta(milliseconds=int(latency_ms))
            fills.append({"filled_qty": part_qty, "fill_price": fill_price, "commission": commission, "ts": ts})

            if remaining <= 1e-12:
                break

        return fills

    def _apply_spread_and_slippage(self, market_price: float, side: str, rng: Random) -> float:
        """Apply spread and slippage to market_price and return a simulated fill price.

        - Spread: split equally between bid/ask using `spread_bps`.
        - Slippage: a small adverse movement in basis points.
        """
        spread_frac = float(self.config.spread_bps) / 10000.0
        half = spread_frac / 2.0

        if side == "BUY":
            # buyer pays ask
            base = market_price * (1.0 + half)
            # adverse slippage increases price
            slip = float(self.config.slippage_bps) / 10000.0
            # add a small stochastic component within +/-25% of slip
            jitter = (rng.random() - 0.5) * 0.5 * slip
            final = base * (1.0 + slip + jitter)
        else:
            # seller receives bid
            base = market_price * (1.0 - half)
            slip = float(self.config.slippage_bps) / 10000.0
            # slippage moves price down for seller
            jitter = (rng.random() - 0.5) * 0.5 * slip
            final = base * (1.0 - slip + jitter)

        return float(final)

    # back-compat wrapper
    def _apply_spread(self, market_price: float, side: str) -> float:
        return self._apply_spread_and_slippage(market_price, side, Random(self.config.seed or 0))

    def _apply_slippage(self, price: float, side: str) -> float:
        # for API parity
        return price
