from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Optional, List, Any
import threading
import uuid
import logging
from trade_core.core.event_bus import get_event_bus, ORDER_EVENT, FILL_EVENT, TICK_EVENT, CANDLE_EVENT
try:
    from traderoot.monitor.event_metrics import METRICS
except Exception:
    METRICS = None

from typing import Tuple

def _get_execution_adapter():
    try:
        # import at call-time so tests can monkeypatch modules
        import importlib
        # Prefer execution_adapter exposed by trading engine (allows tests to monkeypatch there)
        try:
            te_mod = importlib.import_module("trade_core.engine.trading_engine")
            ex = getattr(te_mod, "execution_adapter", None)
            if ex is not None:
                return ex
        except Exception:
            pass

        mod = importlib.import_module("trade_core.execution.execution_adapter")
        return mod
    except Exception:
        return None

logger = logging.getLogger(__name__)


@dataclass
class Order:
    order_id: str
    symbol: str
    side: str  # 'BUY' or 'SELL'
    quantity: float
    price: float
    order_type: str = "MARKET"  # MARKET, LIMIT, STOP, STOP_LIMIT
    limit_price: float | None = None
    stop_price: float | None = None
    status: str = "NEW"
    filled_qty: float = 0.0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class OrderManager:
    """Manage order lifecycle and forward orders to the execution adapter.

    Args:
        portfolio: PortfolioManager instance used for fill notifications.
    """

    OPEN_STATUSES = {"NEW", "SENT", "PARTIALLY_FILLED", "OPEN"}

    def __init__(self, portfolio: Any) -> None:
        self._lock = threading.Lock()
        self._orders: Dict[str, Order] = {}
        # map symbol+side to active order_id to prevent duplicates
        self._active_by_symbol_side: Dict[str, str] = {}
        self._portfolio = portfolio
        # subscribe to market events to evaluate limit/stop triggers
        try:
            bus = get_event_bus()
            bus.subscribe(TICK_EVENT, self._on_market_event)
            bus.subscribe(CANDLE_EVENT, self._on_market_event)
        except Exception:
            logger.exception("Failed to subscribe OrderManager to market events")

    def _key(self, symbol: str, side: str) -> str:
        return f"{symbol}:{side}".upper()

    def submit_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        market_volume: float | None = None,
        order_type: str = "MARKET",
        limit_price: float | None = None,
        stop_price: float | None = None,
    ) -> Dict[str, Any]:
        """Submit an order and forward to execution adapter.

        Returns a dict with `order_id` and `status` and adapter `resp` when available.
        Duplicate orders (same symbol+side while open) are rejected.
        """
        side_u = side.upper()
        key = self._key(symbol, side_u)
        with self._lock:
            if key in self._active_by_symbol_side:
                logger.info("Duplicate active order prevented for %s %s", symbol, side_u)
                return {"status": "rejected", "reason": "duplicate_active", "order_id": None}

            order_id = uuid.uuid4().hex
            order = Order(order_id=order_id, symbol=symbol, side=side_u, quantity=quantity, price=price, order_type=order_type.upper(), limit_price=limit_price, stop_price=stop_price, status="NEW")
            self._orders[order_id] = order
            self._active_by_symbol_side[key] = order_id

        # lightweight stdout debug print for first ~20 orders
        try:
            _oc = getattr(self, "_debug_order_count", 0)
            if _oc < 20:
                print("[ORDER DEBUG]", "symbol=", symbol, "side=", side_u, "qty=", quantity)
                self._debug_order_count = _oc + 1
        except Exception:
            pass
        # track order submitted metric
        try:
            if METRICS is not None:
                METRICS.incr("orders_submitted")
        except Exception:
            pass

        # If the order is not a market order, keep it open until triggered
        if order.order_type != "MARKET":
            with self._lock:
                o = self._orders.get(order_id)
                if o:
                    o.status = "OPEN"
                    o.updated_at = datetime.now(timezone.utc)
            return {"order_id": order_id, "status": "OPEN", "resp": {"status": "queued"}}

        # forward to execution adapter (import at call-time so tests can monkeypatch)
        # Prefer using a backtest execution model when available (deterministic, configurable)
        resp = None

        # Prefer a live execution adapter (allows tests to monkeypatch the adapter
        # on the trading engine module). If adapter exists and exposes
        # `place_order_placeholder`, use it and return its response. Otherwise
        # fall back to the (deterministic) backtest ExecutionModel when present.
        try:
            ex_adapter = _get_execution_adapter()
        except Exception:
            ex_adapter = None

        # mark as SENT by default for market orders
        with self._lock:
            o = self._orders.get(order_id)
            if o:
                o.status = "SENT"
                o.updated_at = datetime.now(timezone.utc)

        # If an adapter is available prefer it over the backtest model
        if ex_adapter is not None:
            fn = getattr(ex_adapter, "place_order_placeholder", None)
            if fn is not None:
                try:
                    resp = fn({"symbol": symbol, "quantity": quantity, "price": price, "side": side_u, "order_id": order_id})
                except Exception as e:
                    logger.exception("Execution adapter raised: %s", e)
                    resp = {"status": "error", "error": str(e)}

                # update status to SENT unless adapter returned error
                with self._lock:
                    o = self._orders.get(order_id)
                    if o:
                        o.status = "SENT" if resp and resp.get("status") not in ("error",) else "REJECTED"
                        o.updated_at = datetime.now(timezone.utc)

                return {"order_id": order_id, "status": o.status if o else "unknown", "resp": resp}

        try:
            from trade_core.backtest.execution_model import ExecutionModel, ExecutionConfig

            cfg = ExecutionConfig()
            model = ExecutionModel(cfg)
        except Exception:
            model = None

        if model is not None:
            # Simulate execution using the model and emit fill events per returned fill
            try:
                order_payload = {"order_id": order_id, "symbol": symbol, "side": side_u, "quantity": quantity, "price": price, "market_volume": market_volume}
                # optionally apply latency model if available
                latency_ms = None
                try:
                    from trade_core.backtest.latency_model import LatencyModel, LatencyConfig

                    lcfg = LatencyConfig()
                    lmodel = LatencyModel(lcfg)
                    latency_ms = lmodel.apply_latency(order_payload)
                except Exception:
                    latency_ms = None

                fills = model.execute_order(order_payload, market_price=price, latency_ms=latency_ms)
                resp = {"status": "executed", "fills": fills}

                total_filled = 0.0
                for f in fills:
                    filled = float(f.get("filled_qty", 0.0))
                    total_filled += filled

                    # update internal order record
                    with self._lock:
                        order_obj = self._orders.get(order_id)
                        if order_obj:
                            order_obj.filled_qty = float(order_obj.filled_qty or 0.0) + filled
                            order_obj.updated_at = datetime.now(timezone.utc)
                            order_obj.status = "PARTIALLY_FILLED" if order_obj.filled_qty < order_obj.quantity else "FILLED"
                            if order_obj.status == "FILLED":
                                key = self._key(order_obj.symbol, order_obj.side)
                                if key in self._active_by_symbol_side and self._active_by_symbol_side.get(key) == order_id:
                                    del self._active_by_symbol_side[key]

                    # notify portfolio for this fill (signed quantity)
                    try:
                        signed = filled if side_u == "BUY" else -filled
                        self._portfolio.update_on_fill(symbol, signed, f.get("fill_price", price))
                    except Exception:
                        logger.exception("Failed to notify portfolio on simulated fill for %s", order_id)

                    # publish fill event for each simulated fill
                    try:
                        get_event_bus().publish(FILL_EVENT, {"order_id": order_id, "symbol": symbol, "filled_qty": filled, "fill_price": f.get("fill_price"), "commission": f.get("commission")})
                    except Exception:
                        logger.exception("Failed to publish FILL_EVENT from ExecutionModel for %s", order_id)

            except Exception:
                logger.exception("ExecutionModel raised during execute_order for %s", order_id)
                resp = {"status": "error", "error": "execution_model_failed"}

            with self._lock:
                o = self._orders.get(order_id)
                if o:
                    o.status = "FILLED" if float(o.filled_qty or 0.0) >= float(o.quantity) else o.status

            return {"order_id": order_id, "status": o.status if o else "unknown", "resp": resp}

        # Fallback: call existing execution adapter if present
        ex_adapter = _get_execution_adapter()
        if ex_adapter is None:
            logger.debug("Execution adapter missing; not sending order %s", order_id)
            resp = {"status": "no-adapter"}
        else:
            fn = getattr(ex_adapter, "place_order_placeholder", None)
            if fn is None:
                resp = {"status": "no-op"}
            else:
                try:
                    resp = fn({"symbol": symbol, "quantity": quantity, "price": price, "side": side_u, "order_id": order_id})
                except Exception as e:
                    logger.exception("Execution adapter raised: %s", e)
                    resp = {"status": "error", "error": str(e)}

        # update status to SENT unless adapter returned error
        with self._lock:
            o = self._orders.get(order_id)
            if o:
                o.status = "SENT" if resp and resp.get("status") not in ("error",) else "REJECTED"
                o.updated_at = datetime.now(timezone.utc)

        return {"order_id": order_id, "status": o.status if o else "unknown", "resp": resp}

    def _on_market_event(self, data: Any) -> None:
        """Handle incoming market events (tick or candle) and check OPEN orders for triggers."""
        # determine current market price and volume
        price = None
        volume = None
        try:
            if isinstance(data, dict):
                price = data.get("price")
                volume = data.get("volume")
            else:
                # assume Candle-like
                price = getattr(data, "close", None)
                volume = getattr(data, "volume", None)
        except Exception:
            return

        if price is None:
            return

        # snapshot open orders
        with self._lock:
            open_orders = [o for o in list(self._orders.values()) if o.status == "OPEN"]

        for order in open_orders:
            try:
                triggered, action = self._evaluate_trigger(order, price)
                if not triggered:
                    continue

                # action may be 'TO_MARKET' or 'TO_LIMIT' or 'EXECUTE'
                if action == "TO_MARKET":
                    # convert to market and execute
                    with self._lock:
                        order.order_type = "MARKET"
                        order.status = "SENT"
                        order.updated_at = datetime.now(timezone.utc)
                    self._execute_order(order, price, market_volume=volume)
                elif action == "TO_LIMIT":
                    # convert STOP_LIMIT to LIMIT; keep OPEN and check immediate execution
                    with self._lock:
                        order.order_type = "LIMIT"
                        order.updated_at = datetime.now(timezone.utc)
                    # after conversion, immediately evaluate if limit condition satisfied
                    triggered_now, _ = self._evaluate_trigger(order, price)
                    if triggered_now:
                        with self._lock:
                            order.status = "SENT"
                            order.updated_at = datetime.now(timezone.utc)
                        self._execute_order(order, price, market_volume=volume)
                else:
                    # direct execute (e.g., LIMIT triggered)
                    with self._lock:
                        order.status = "SENT"
                        order.updated_at = datetime.now(timezone.utc)
                    self._execute_order(order, price, market_volume=volume)
            except Exception:
                logger.exception("Error handling market event for order %s", order.order_id)

    def _evaluate_trigger(self, order: Order, market_price: float) -> tuple[bool, str]:
        """Return (triggered, action) for the order given market_price.

        action: 'EXECUTE' -> execute as-is, 'TO_MARKET' -> convert to market then execute,
                'TO_LIMIT' -> convert STOP_LIMIT to LIMIT, or '' for no action.
        """
        ot = (order.order_type or "").upper()
        side = order.side.upper()

        if ot == "LIMIT":
            if order.limit_price is None:
                return False, ""
            if side == "BUY" and market_price <= float(order.limit_price):
                return True, "EXECUTE"
            if side == "SELL" and market_price >= float(order.limit_price):
                return True, "EXECUTE"
            return False, ""

        if ot == "STOP":
            if order.stop_price is None:
                return False, ""
            if side == "BUY" and market_price >= float(order.stop_price):
                return True, "TO_MARKET"
            if side == "SELL" and market_price <= float(order.stop_price):
                return True, "TO_MARKET"
            return False, ""

        if ot == "STOP_LIMIT":
            if order.stop_price is None:
                return False, ""
            if side == "BUY" and market_price >= float(order.stop_price):
                return True, "TO_LIMIT"
            if side == "SELL" and market_price <= float(order.stop_price):
                return True, "TO_LIMIT"
            return False, ""

        return False, ""

    def _execute_order(self, order: Order, market_price: float, market_volume: float | None = None) -> None:
        """Execute (or attempt) the provided order using ExecutionModel and publish fills."""
        order_id = order.order_id
        side_u = order.side

        # compute remaining quantity
        remaining = float(max(0.0, order.quantity - (order.filled_qty or 0.0)))
        if remaining <= 0.0:
            return

        # build payload using remaining quantity
        order_payload = {"order_id": order_id, "symbol": order.symbol, "side": side_u, "quantity": remaining, "price": order.price, "market_volume": market_volume}

        # get execution model
        try:
            from trade_core.backtest.execution_model import ExecutionModel, ExecutionConfig

            cfg = ExecutionConfig()
            model = ExecutionModel(cfg)
        except Exception:
            model = None

        # determine latency
        latency_ms = None
        try:
            from trade_core.backtest.latency_model import LatencyModel, LatencyConfig

            lcfg = LatencyConfig()
            lmodel = LatencyModel(lcfg)
            latency_ms = lmodel.apply_latency(order_payload)
        except Exception:
            latency_ms = None

        if model is None:
            # fallback to adapter if model missing
            ex_adapter = _get_execution_adapter()
            if ex_adapter is None:
                logger.debug("No execution model or adapter for order %s", order_id)
                return
            fn = getattr(ex_adapter, "place_order_placeholder", None)
            if fn is None:
                logger.debug("Execution adapter missing place_order for %s", order_id)
                return
            try:
                resp = fn({"symbol": order.symbol, "quantity": remaining, "price": market_price, "side": side_u, "order_id": order_id})
            except Exception:
                logger.exception("Execution adapter failed for %s", order_id)
                return
            # treat adapter resp as immediate fill
            filled = remaining
            with self._lock:
                order.filled_qty = float(order.filled_qty or 0.0) + filled
                order.status = "FILLED" if order.filled_qty >= order.quantity else "PARTIALLY_FILLED"
                if order.status == "FILLED":
                    key = self._key(order.symbol, order.side)
                    if key in self._active_by_symbol_side and self._active_by_symbol_side.get(key) == order_id:
                        del self._active_by_symbol_side[key]
            try:
                signed = filled if side_u == "BUY" else -filled
                self._portfolio.update_on_fill(order.symbol, signed, market_price)
            except Exception:
                logger.exception("Failed to notify portfolio on adapter fill for %s", order_id)
            try:
                get_event_bus().publish(FILL_EVENT, {"order_id": order_id, "symbol": order.symbol, "filled_qty": filled, "fill_price": market_price, "commission": 0.0})
            except Exception:
                logger.exception("Failed to publish FILL_EVENT for %s", order_id)
            return

        # use the execution model to simulate fills (respecting liquidity)
        try:
            fills = model.execute_order(order_payload, market_price=market_price, latency_ms=latency_ms, market_volume=market_volume)
        except Exception:
            logger.exception("ExecutionModel.execute_order failed for %s", order_id)
            return

        for f in fills:
            filled = float(f.get("filled_qty", 0.0))
            with self._lock:
                order.filled_qty = float(order.filled_qty or 0.0) + filled
                order.status = "PARTIALLY_FILLED" if order.filled_qty < order.quantity else "FILLED"
                if order.status == "FILLED":
                    key = self._key(order.symbol, order.side)
                    if key in self._active_by_symbol_side and self._active_by_symbol_side.get(key) == order_id:
                        del self._active_by_symbol_side[key]

            try:
                signed = filled if side_u == "BUY" else -filled
                self._portfolio.update_on_fill(order.symbol, signed, f.get("fill_price", market_price))
            except Exception:
                logger.exception("Failed to notify portfolio on simulated fill for %s", order_id)

            try:
                evt = {"order_id": order_id, "symbol": order.symbol, "filled_qty": filled, "fill_price": f.get("fill_price"), "commission": f.get("commission")}
                get_event_bus().publish(FILL_EVENT, evt)
                # track order filled metric
                try:
                    if METRICS is not None:
                        METRICS.incr("orders_filled")
                except Exception:
                    pass
            except Exception:
                logger.exception("Failed to publish FILL_EVENT from ExecutionModel for %s", order_id)


    def update_order_status(self, order_id: str, status: str, filled_qty: float = 0.0) -> Optional[Order]:
        """Update an existing order status. If FILLED, notify portfolio manager."""
        status_u = status.upper()
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                return None
            order.status = status_u
            order.filled_qty = float(filled_qty)
            order.updated_at = datetime.now(timezone.utc)

            # clear active map if order not open
            key = self._key(order.symbol, order.side)
            if status_u not in self.OPEN_STATUSES and key in self._active_by_symbol_side and self._active_by_symbol_side.get(key) == order_id:
                del self._active_by_symbol_side[key]

        # Notify portfolio on FILLED
        if status_u == "FILLED":
            try:
                # use filled_qty if provided, else use order.quantity
                qty = order.filled_qty if order.filled_qty else order.quantity
                self._portfolio.update_on_fill(order.symbol, qty if order.side == "BUY" else -qty, order.price)
            except Exception:
                logger.exception("Failed to notify portfolio on fill for %s", order_id)

            # publish fill event
            try:
                get_event_bus().publish(FILL_EVENT, {"order_id": order_id, "symbol": order.symbol, "filled_qty": qty})
            except Exception:
                logger.exception("Failed to publish FILL_EVENT from OrderManager")

        return order

    def get_open_orders(self) -> List[Order]:
        with self._lock:
            return [o for o in self._orders.values() if o.status in self.OPEN_STATUSES]

    def get_order(self, order_id: str) -> Optional[Order]:
        with self._lock:
            return self._orders.get(order_id)
