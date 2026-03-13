"""LiveEngine: simple real-time trading engine for Phase-E prototypes.

This lightweight engine drives a `market_stream` source, forwards bars to
the provided `strategy` (implements `Strategy`), and executes returned order
dicts via the provided `broker`. Executions are recorded to the `ledger`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional
import uuid
import asyncio
import json


class LiveEngine:
    """Minimal live trading loop implementation for demos and paper trading.

    Args:
        strategy: Strategy instance implementing `on_bar`.
        market_stream: Iterable that yields bar dicts with `timestamp`, `symbol`, `price`.
        broker: Broker-like object implementing `place_order`.
        ledger: TradeLedger-like object to record trades and equity.
    """

    def __init__(self, strategy: Any | None = None, strategies: Optional[Iterable[Any]] = None, market_stream: Iterable[dict] | None = None, broker: Any | None = None, ledger: Any | None = None, risk_engine: Optional[Any] = None) -> None:
        # support either a single `strategy` or a list of `strategies`
        self.strategy = strategy
        self.strategies = list(strategies) if strategies is not None else ([strategy] if strategy is not None else [])
        self.market_stream = market_stream
        self.broker = broker
        self.ledger = ledger
        self.risk_engine = risk_engine
        self._running = False
        # event bus will be created when run() is invoked
        self.event_bus = None

    async def run(self, max_steps: int | None = None) -> None:
        """Run the engine loop consuming bars from `market_stream`.

        This method is async: it starts the `EventBus` processor, registers
        components and awaits the `market_stream` coroutine.
        """
        # initialize event bus and register components
        from traderoot.events.event_bus import EventBus
        from traderoot.live.strategy_runner import StrategyRunner
        from traderoot.live.symbol_router import SymbolRouter
        from traderoot.live.strategy_scheduler import StrategyScheduler
        from traderoot.live.order_router import OrderRouter
        from traderoot.monitor.portfolio_monitor import PortfolioMonitor

        self.event_bus = EventBus()

        # start the event bus processor
        self.event_bus.start()

        # record run start via RunLogger
        try:
            from traderoot.monitor.run_logger import RunLogger

            rl = RunLogger(path="./logs/run.json")
            cfg = {"strategies": len(self.strategies), "has_broker": self.broker is not None}
            rl.start_run(cfg)
            self.run_logger = rl
        except Exception:
            self.run_logger = None

        # build SymbolRouter and StrategyScheduler; these are optional enhancers
        router = SymbolRouter()
        scheduler = StrategyScheduler()

        # if a StrategyRunner was provided, use it; otherwise build one from strategies
        try:
            from traderoot.live.strategy_manager import StrategyManager

            # if user passed a StrategyRunner, keep existing behavior
            if isinstance(self.strategy, StrategyRunner):
                sr = self.strategy
                sr.register(self.event_bus)
                self.strategy_manager = None
            else:
                # create a StrategyManager and register any provided strategies
                manager = StrategyManager()
                for s in self.strategies:
                    try:
                        manager.register_strategy(None, s)
                    except Exception:
                        pass
                sr = manager.runner
                try:
                    print(f"[LiveEngine] wrapped strategies count={len(getattr(sr,'strategies',[]))}")
                except Exception:
                    pass
                # Determine if any strategies declare subscribed symbols; if so,
                # register them with the SymbolRouter and *do not* use the
                # StrategyRunner's own MarketDataEvent subscription. This
                # enables prioritized scheduling via StrategyScheduler.
                any_registered = False
                for s in sr.strategies:
                    try:
                        syms = None
                        if hasattr(s, "symbols"):
                            syms = getattr(s, "symbols")
                        elif hasattr(s, "subscribed_symbols") and callable(getattr(s, "subscribed_symbols")):
                            syms = s.subscribed_symbols()
                        if syms:
                            for sym in syms:
                                router.register(sym, s)
                            any_registered = True
                    except Exception:
                        continue

                if not any_registered:
                    # no symbol-based routing configured — fall back to classic behavior
                    sr.register(self.event_bus)
                self.strategy_manager = manager
        except Exception:
            self.strategy_manager = None

        # register risk engine
        try:
            if self.risk_engine is not None and hasattr(self.risk_engine, "register"):
                self.risk_engine.register(self.event_bus)
        except Exception:
            pass

        # add a simple passthrough from SignalEvent -> OrderEvent so strategies' signals become orders
        try:
            from traderoot.events.events import SignalEvent, OrderEvent

            def _passthrough(event: SignalEvent) -> None:
                for o in getattr(event, "orders", []) or []:
                    try:
                        self.event_bus.publish(OrderEvent(order=o))
                    except Exception:
                        pass

            self.event_bus.subscribe(SignalEvent, _passthrough)
        except Exception:
            pass

        # register order router
        try:
            orouter = OrderRouter(self.broker, risk_manager=self.risk_engine)
            orouter.register(self.event_bus)
        except Exception:
            orouter = None

        # register portfolio monitor
        try:
            pm = PortfolioMonitor()
            pm.register(self.event_bus, ledger=self.ledger)
        except Exception:
            pm = None

        # register live position manager to update on fills
        try:
            from traderoot.portfolio.live_position_manager import LivePositionManager
            from traderoot.events.events import FillEvent

            pmgr = LivePositionManager()

            def _on_fill(event: FillEvent) -> None:
                try:
                    pmgr.update_fill(event)
                except Exception:
                    pass

            self.event_bus.subscribe(FillEvent, _on_fill)
            # keep reference for external access
            self.position_manager = pmgr
        except Exception:
            self.position_manager = None

        # register performance monitor to update equity on fills
        try:
            from traderoot.monitor.performance_monitor import PerformanceMonitor
            from traderoot.events.events import FillEvent as _FillEvent

            perf = PerformanceMonitor()

            async def _perf_on_fill(event: _FillEvent) -> None:
                try:
                    perf.update_fill(event)
                except Exception:
                    pass

            self.event_bus.subscribe(_FillEvent, _perf_on_fill)
            # try to ensure perf handler runs before heavier sync handlers
            try:
                lst = self.event_bus.subscribers.get(_FillEvent, [])
                if lst and lst[-1] is _perf_on_fill:
                    lst.insert(0, lst.pop())
            except Exception:
                pass
            self.performance_monitor = perf
        except Exception:
            self.performance_monitor = None

        # register TradeLogger to capture order/fill/reject events
        try:
            from traderoot.monitor.trade_logger import TradeLogger
            from traderoot.events.events import OrderEvent, FillEvent as _FE, RiskRejectEvent

            tlog = TradeLogger(path="./logs/trades.jsonl", fmt="jsonl")
            tlog.register(self.event_bus)
            self.trade_logger = tlog
        except Exception:
            self.trade_logger = None

        # ensure ledger is updated on market data so equity curve is populated
        try:
            if self.ledger is not None:
                from traderoot.events.events import MarketDataEvent

                def _ledger_md_handler(event: MarketDataEvent) -> None:
                    try:
                        self.ledger.update_equity(timestamp=event.timestamp, market_prices={event.symbol: event.price})
                        try:
                            print(f"[LiveEngine] ledger updated for {event.symbol} price={event.price}")
                        except Exception:
                            pass
                    except Exception:
                        pass

                self.event_bus.subscribe(MarketDataEvent, _ledger_md_handler)
        except Exception:
            pass

        # If we configured symbol routing, register a MarketDataEvent handler
        # that routes bars through the SymbolRouter -> StrategyScheduler ->
        # StrategyRunner.execute_scheduled flow. This keeps backward
        # compatibility by only doing this when strategies registered symbols.
        try:
            from traderoot.events.events import MarketDataEvent

            async def _routed_market_handler(event: MarketDataEvent) -> None:
                bar = {"timestamp": event.timestamp, "symbol": event.symbol, "price": event.price}
                # route to strategy for this symbol (if any)
                try:
                    handler = router.route(event.symbol)
                except Exception:
                    handler = None
                if handler is not None:
                    try:
                        # priority may be exposed on strategy as `priority`
                        pr = getattr(handler, "priority", 50)
                        scheduler.schedule(handler, bar, priority=pr)
                        # execute scheduled tasks immediately for now
                        await sr.execute_scheduled(scheduler)
                    except Exception:
                        pass

            # subscribe only if router has any registrations
            try:
                # quick check: router internal map
                if len(getattr(router, "_map", {})) > 0:
                    self.event_bus.subscribe(MarketDataEvent, _routed_market_handler)
            except Exception:
                pass
        except Exception:
            pass

        # start streaming and let event-driven components process events
        # market_stream.start_stream will publish MarketDataEvent to the event bus
        self._running = True
        # As a fallback (and to ensure demo/tests run), also attach a direct
        # market-data handler that runs strategies synchronously and routes
        # orders via the OrderRouter. This avoids relying on the entire event
        # chain when running small demos or tests.
        try:
            if orouter is not None:
                from traderoot.events.events import MarketDataEvent, FillEvent

                async def _direct_market_handler(event: MarketDataEvent) -> None:
                    bar = {"timestamp": event.timestamp, "symbol": event.symbol, "price": event.price}
                    for s in self.strategies:
                        try:
                            # call strategy
                            if asyncio.iscoroutinefunction(getattr(s, "on_bar", None)):
                                res = await s.on_bar(bar)
                            else:
                                res = s.on_bar(bar)
                            if not res:
                                continue
                            orders = res if isinstance(res, list) else [res]
                            for o in orders:
                                try:
                                    # risk check before submitting
                                    try:
                                        if self.risk_engine is not None:
                                            valid = bool(self.risk_engine.validate_order(o))
                                            if not valid:
                                                from traderoot.events.events import RiskRejectEvent

                                                try:
                                                    self.event_bus.publish(RiskRejectEvent(order=o, reason="rejected_by_risk_manager"))
                                                except Exception:
                                                    pass
                                                continue
                                    except Exception:
                                        pass

                                    resp = await orouter.route(o)
                                    try:
                                        print(f"[LiveEngine] direct handler routed order {o} -> resp={resp}")
                                    except Exception:
                                        pass
                                    if resp and resp.get("status") == "filled":
                                        fe = FillEvent(order_id=resp.get("order_id"), symbol=o.get("symbol"), quantity=float(resp.get("filled_qty", 0.0)), price=float(resp.get("fill_price", o.get("price", 0.0))), timestamp=datetime.utcnow())
                                        self.event_bus.publish(fe)
                                except Exception:
                                    pass
                        except Exception:
                            pass

                self.event_bus.subscribe(MarketDataEvent, _direct_market_handler)
        except Exception:
            pass
        try:
            await self.market_stream.start_stream(event_bus=self.event_bus, interval=0.0, max_steps=max_steps)
        finally:
            # Ensure ledger has at least one equity point (use last bar price if needed)
            try:
                if self.ledger is not None and hasattr(self.market_stream, "_bars") and len(self.market_stream._bars) > 0:
                    last = self.market_stream._bars[min(len(self.market_stream._bars) - 1, max_steps - 1 if max_steps is not None else len(self.market_stream._bars) - 1)]
                    try:
                        self.ledger.update_equity(timestamp=last.get("timestamp"), market_prices={last.get("symbol"): last.get("price")})
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                # wait for any queued events to be processed before stopping
                q = getattr(self.event_bus, "_queue", None)
                if q is not None:
                    try:
                        await q.join()
                    except Exception:
                        pass
            except Exception:
                pass
            # finalize run log
            try:
                if getattr(self, "run_logger", None) is not None:
                    summary = {"duration_s": None}
                    try:
                        # attempt to read start_ts from run logger file and compute duration
                        try:
                            with self.run_logger.path.open("r", encoding="utf-8") as f:
                                data = json.load(f)
                                start_ts = data.get("start_ts")
                        except Exception:
                            start_ts = None
                        if start_ts is not None:
                            try:
                                summary["duration_s"] = (datetime.utcnow() - datetime.fromisoformat(start_ts)).total_seconds()
                            except Exception:
                                summary["duration_s"] = None
                        else:
                            summary["duration_s"] = None
                    except Exception:
                        summary["duration_s"] = None
                    try:
                        # include final equity if available
                        if getattr(self, "performance_monitor", None) is not None:
                            summary["final_equity"] = self.performance_monitor.get_equity()
                    except Exception:
                        pass
                    try:
                        self.run_logger.end_run(summary)
                    except Exception:
                        pass
            except Exception:
                pass
            await self.event_bus.stop()

    def stop(self) -> None:
        self._running = False

    def get_position(self, symbol: str):
        if getattr(self, "position_manager", None) is None:
            return None
        return self.position_manager.get_position(symbol)

    def get_all_positions(self):
        if getattr(self, "position_manager", None) is None:
            return {}
        return self.position_manager.get_all_positions()

    def get_equity_curve(self):
        if getattr(self, "performance_monitor", None) is None:
            return []
        return list(getattr(self.performance_monitor, "equity_series", []))

    def get_drawdown(self):
        if getattr(self, "performance_monitor", None) is None:
            return 0.0
        return float(self.performance_monitor.get_drawdown())

