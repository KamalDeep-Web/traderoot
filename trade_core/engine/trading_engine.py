from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from trade_core.market.candle_builder import CandleBuilder, Candle
from trade_core.signals.signal_engine import SignalEngine
from trade_core.risk.risk_manager import RiskManager
from trade_core.portfolio.portfolio_manager import PortfolioManager
from trade_core.monitoring.metrics import get_metrics, start_metrics_logger
from trade_core.execution.order_manager import OrderManager
from trade_core.core.event_bus import get_event_bus, TICK_EVENT, CANDLE_EVENT, SIGNAL_EVENT, ORDER_EVENT, FILL_EVENT

try:
    from trade_core.execution import execution_adapter
except Exception:  # pragma: no cover - adapter may be missing in tests
    execution_adapter = None

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


@dataclass
class OrderRequest:
    symbol: str
    quantity: float  # positive for buy, negative for sell
    price: float


class TradingEngine:
    """Orchestrates the trading pipeline.

    Pipeline:
        tick -> candle_builder -> signal_engine -> risk_manager -> execution_adapter -> portfolio_manager

    Parameters:
        candle_builder: CandleBuilder instance
        signal_engine: SignalEngine instance
        risk_manager: RiskManager instance
        portfolio: PortfolioManager instance
        default_order_quantity: default quantity per trade (units)
    """

    def __init__(
        self,
        candle_builder: CandleBuilder,
        signal_engine: SignalEngine,
        risk_manager: RiskManager,
        portfolio: PortfolioManager,
        default_order_quantity: float = 1.0,
    ) -> None:
        self.candle_builder = candle_builder
        self.signal_engine = signal_engine
        self.risk_manager = risk_manager
        self.portfolio = portfolio
        self.default_order_quantity = float(default_order_quantity)
        # metrics
        self._metrics = get_metrics()
        # start periodic metrics logger (daemon thread)
        try:
            start_metrics_logger(interval=10.0)
        except Exception:
            logger.exception("Failed to start metrics logger")
        # order manager (handles forwarding to execution adapter and portfolio notification)
        try:
            self.order_manager = OrderManager(self.portfolio)
        except Exception:
            logger.exception("Failed to initialize OrderManager")
            self.order_manager = None

    def receive_tick(self, tick: Dict[str, Any]) -> None:
        """Process an incoming tick through the pipeline.

        This method is non-blocking and treats execution adapter responses as immediate fills.
        """
        symbol = tick.get("symbol")
        price = float(tick.get("price", 0.0))
        logger.debug("TICK_EVENT received: %s", tick)
        logger.debug("Received tick for %s @ %s", symbol, price)
        try:
            self._metrics.incr("ticks_received")
        except Exception:
            logger.exception("Failed to increment ticks_received metric")

        # publish tick event
        try:
            get_event_bus().publish(TICK_EVENT, tick)
        except Exception:
            logger.exception("Failed to publish TICK_EVENT")

        candle = self.candle_builder.receive_tick(tick)
        if candle is None:
            logger.debug("No candle returned from CandleBuilder for %s", symbol)
            return

        logger.info("Candle closed for %s @ %s", symbol, candle.timestamp)
        logger.debug("Candle returned from CandleBuilder: %s", candle)
        try:
            self._metrics.incr("candles_closed")
        except Exception:
            logger.exception("Failed to increment candles_closed metric")
        # publish candle event (include symbol so subscribers can reset per-symbol state)
        try:
            get_event_bus().publish(CANDLE_EVENT, {"symbol": symbol, "candle": candle})
        except Exception:
            logger.exception("Failed to publish CANDLE_EVENT")

        # strategy
        signal = self.signal_engine.on_candle(candle)
        # lightweight stdout debug print for first ~20 signals in the trading engine
        try:
            _cnt = getattr(self, "_debug_trading_count", 0)
            if _cnt < 20:
                print("[TRADING DEBUG]", "symbol=", symbol, "signal=", signal)
                self._debug_trading_count = _cnt + 1
        except Exception:
            pass
        logger.info("Signal for %s: %s", symbol, signal)
        try:
            self._metrics.incr("signals_generated")
        except Exception:
            logger.exception("Failed to increment signals_generated metric")
        # publish signal event
        # SIGNAL_EVENT is published by SignalEngine (if configured to); avoid double-publishing here.

        # Skip the rest of the trading pipeline for HOLD signals
        if (signal or "").upper() == "HOLD":
            logger.info("No trade signal for %s (HOLD). Skipping risk check.", symbol)
            return

        # decide proposed quantity
        proposed_qty = self._determine_quantity(signal, symbol, candle.close)

        # risk check
        allowed = self.risk_manager.authorize(signal, symbol, proposed_qty, candle.close, self.portfolio)
        logger.info("Risk check for %s: %s", symbol, allowed)
        try:
            if not allowed:
                self._metrics.incr("risk_rejections")
        except Exception:
            logger.exception("Failed to increment risk_rejections metric")
        if not allowed:
            logger.info("Trade for %s rejected by RiskManager", symbol)
            return

        # prepare and submit order via OrderManager
        try:
            if self.order_manager is None:
                logger.warning("OrderManager not available; skipping order submission")
                return

            side = "BUY" if proposed_qty > 0 else "SELL"
            # pass candle volume to OrderManager so execution can consider liquidity
            submit_resp = self.order_manager.submit_order(symbol, side, abs(proposed_qty), candle.close, market_volume=getattr(candle, 'volume', None))
            logger.info("OrderManager submit response: %s", submit_resp)
            # publish order event
            try:
                get_event_bus().publish(ORDER_EVENT, submit_resp)
            except Exception:
                logger.exception("Failed to publish ORDER_EVENT")
            try:
                self._metrics.incr("orders_sent")
            except Exception:
                logger.exception("Failed to increment orders_sent metric")
            # If OrderManager reported an immediate filled status, handle notification via update_order_status
            oid = submit_resp.get("order_id")
            # If the adapter provided an immediate fill, update status
            resp = submit_resp.get("resp")
            if oid and resp and resp.get("status") in ("filled", "stub"):
                # treat stub as filled for Phase-A
                self.order_manager.update_order_status(oid, "FILLED", filled_qty=abs(proposed_qty))
                try:
                    self._metrics.incr("orders_filled")
                except Exception:
                    logger.exception("Failed to increment orders_filled metric")
                # publish fill event
                try:
                    get_event_bus().publish(FILL_EVENT, {"order_id": oid, "symbol": symbol, "filled_qty": abs(proposed_qty)})
                except Exception:
                    logger.exception("Failed to publish FILL_EVENT")
        except Exception:
            logger.exception("Failed during order submission flow")

    def _determine_quantity(self, signal: str, symbol: str, price: float) -> float:
        """Return the signed quantity for an order based on the signal.

        Positive quantity = buy, negative = sell.
        """
        s = signal.upper()
        if s == "BUY":
            return abs(self.default_order_quantity)
        if s == "SELL":
            return -abs(self.default_order_quantity)
        return 0.0

    def _send_order(self, order: OrderRequest) -> Dict[str, Any]:
        """Send an order via the execution adapter.

        Falls back to a no-op response if adapter is unavailable.
        """
        if execution_adapter is None:
            logger.warning("Execution adapter not available; skipping order placement")
            return {"status": "no-adapter"}

        fn = getattr(execution_adapter, "place_order_placeholder", None)
        if fn is None:
            logger.warning("Execution adapter has no place_order function; skipping")
            return {"status": "no-op"}

        order_dict = {"symbol": order.symbol, "quantity": order.quantity, "price": order.price}
        try:
            return fn(order_dict)
        except Exception as exc:
            logger.exception("Execution adapter raised an exception: %s", exc)
            return {"status": "error", "error": str(exc)}

    def _handle_fill(self, order: OrderRequest, resp: Optional[Dict[str, Any]]) -> None:
        """Update portfolio assuming the order was filled.

        For Phase-A adapters the execution response may be a stub; we treat non-error
        responses as immediate fills of the requested quantity.
        """
        status = (resp or {}).get("status")
        if status in ("error", "no-adapter"):
            logger.info("Order not filled: %s", status)
            return

        # treat as filled
        self.portfolio.update_on_fill(order.symbol, order.quantity, order.price)
        logger.info("Portfolio updated for %s: size=%s", order.symbol, self.portfolio.get_position_size(order.symbol))
        try:
            self._metrics.incr("orders_filled")
        except Exception:
            logger.exception("Failed to increment orders_filled metric")
