"""LiveEngine: simple real-time trading engine for Phase-E prototypes.

This lightweight engine drives a `market_stream` source, forwards bars to
the provided `strategy` (implements `Strategy`), and executes returned order
dicts via the provided `broker`. Executions are recorded to the `ledger`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional
import uuid


class LiveEngine:
    """Minimal live trading loop implementation for demos and paper trading.

    Args:
        strategy: Strategy instance implementing `on_bar`.
        market_stream: Iterable that yields bar dicts with `timestamp`, `symbol`, `price`.
        broker: Broker-like object implementing `place_order`.
        ledger: TradeLedger-like object to record trades and equity.
    """

    def __init__(self, strategy: Any, market_stream: Iterable[dict], broker: Any, ledger: Any, risk_engine: Optional[Any] = None) -> None:
        self.strategy = strategy
        self.market_stream = market_stream
        self.broker = broker
        self.ledger = ledger
        self.risk_engine = risk_engine
        self._running = False

    def run(self, max_steps: int | None = None) -> None:
        """Run the engine loop consuming bars from `market_stream`.

        This method is synchronous and intended for simple demos and tests.
        """
        self._running = True
        steps = 0
        for bar in self.market_stream:
            if not self._running:
                break
            ts = bar.get("timestamp") or datetime.utcnow()

            # pass bar to strategy
            try:
                orders = self.strategy.on_bar(bar)
            except Exception:
                orders = None

            if orders:
                for o in orders:
                    order = dict(o)
                    order.setdefault("order_id", uuid.uuid4().hex)
                    order.setdefault("price", bar.get("price"))
                    order.setdefault("quantity", float(o.get("qty", 1.0)))
                    # optional risk check
                    if self.risk_engine is not None:
                        try:
                            if not self.risk_engine.authorize(order):
                                continue
                        except Exception:
                            pass

                    # submit to broker (paper broker returns immediate fill stub)
                    try:
                        resp = self.broker.place_order(order)
                    except Exception:
                        resp = {"status": "error"}

                    # reflect execution in ledger
                    status = (resp or {}).get("status")
                    sym = order.get("symbol")
                    qty = float(order.get("quantity", 0.0))
                    price = float(order.get("price", bar.get("price", 0.0)))
                    side = (order.get("side") or "LONG").upper()

                    try:
                        if status == "filled":
                            if side == "LONG":
                                # open position
                                self.ledger.open_trade(sym, price, qty, "LONG", ts)
                            else:
                                # for short, if position exists close, else open short
                                if sym in self.ledger.open_positions:
                                    self.ledger.close_trade(sym, price, ts)
                                else:
                                    self.ledger.open_trade(sym, price, qty, "SHORT", ts)
                    except Exception:
                        # ignore ledger errors in demo engine
                        pass

            # update equity for this bar
            try:
                self.ledger.update_equity(timestamp=ts, market_prices={bar.get("symbol"): bar.get("price")})
            except Exception:
                pass

            steps += 1
            if max_steps is not None and steps >= int(max_steps):
                break

    def stop(self) -> None:
        self._running = False

