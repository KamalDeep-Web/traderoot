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
import logging


class LiveEngine:
    """Minimal live trading loop implementation for demos and paper trading.

    Args:
        strategy: Strategy instance implementing `on_bar`.
        market_stream: Iterable that yields bar dicts with `timestamp`, `symbol`, `price`.
        broker: Broker-like object implementing `place_order`.
        ledger: TradeLedger-like object to record trades and equity.
    """

    def __init__(self, strategy: Any | None = None, strategies: Optional[Iterable[Any]] = None, market_stream: Iterable[dict] | None = None, broker: Any | None = None, ledger: Any | None = None, risk_engine: Optional[Any] = None, portfolio_allocator: Any | None = None) -> None:
        # support either a single `strategy` or a list of `strategies`
        self.strategy = strategy
        self.strategies = list(strategies) if strategies is not None else ([strategy] if strategy is not None else [])
        self.market_stream = market_stream
        self.broker = broker
        self.ledger = ledger
        self.risk_engine = risk_engine
        self.portfolio_allocator = portfolio_allocator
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

        # load engine settings (control fallbacks, passthroughs)
        try:
            from traderoot.config.config_loader import load_config

            _settings = load_config()
        except Exception:
            _settings = None

        engine_cfg = getattr(_settings, "engine", None)
        allow_direct_market_handler = bool(getattr(engine_cfg, "allow_direct_market_handler", False)) if engine_cfg is not None else False
        enable_signal_to_order_passthrough = bool(getattr(engine_cfg, "enable_signal_to_order_passthrough", False)) if engine_cfg is not None else False

        # structured logger
        logger = logging.getLogger("traderoot.live")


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
                manager = StrategyManager(allocator=self.portfolio_allocator)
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
                        # If other subscribers exist for SignalEvent (e.g. OrderRouter),
                        # prefer those handlers and avoid publishing a duplicate suggestion.
                        try:
                            handlers = self.event_bus.subscribers.get(SignalEvent, [])
                        except Exception:
                            handlers = []
                        other_handlers = [h for h in handlers if h is not _passthrough]
                        if other_handlers:
                            continue
                        # publish a TradeSuggestionEvent only if passthrough explicitly enabled
                        if enable_signal_to_order_passthrough:
                            try:
                                from traderoot.events.events import TradeSuggestionEvent

                                ts = float(o.get("price", o.get("limit_price", 0.0)) or 0.0)
                            except Exception:
                                ts = 0.0
                            try:
                                sug = TradeSuggestionEvent(symbol=o.get("symbol"), side=o.get("side", "BUY"), entry_price=ts, quantity=float(o.get("quantity", o.get("qty", 0.0)) or 0.0), stop_loss=o.get("stop_loss"), target_price=o.get("target_price"), strategy_name=o.get("strategy"))
                                self.event_bus.publish(sug)
                            except Exception:
                                pass
                    except Exception:
                        pass

            if enable_signal_to_order_passthrough:
                self.event_bus.subscribe(SignalEvent, _passthrough)
        except Exception:
            pass

        # register order router
        try:
            orouter = OrderRouter(self.broker, risk_manager=self.risk_engine, portfolio_allocator=self.portfolio_allocator)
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
            # expose a helper for risk manager to query positions
            try:
                if self.risk_engine is not None:
                    def _pos_get(sym: str):
                        try:
                            p = self.get_position(sym)
                            if isinstance(p, dict):
                                return float(p.get("quantity", p.get("qty", 0.0)) or 0.0)
                            return float(p or 0.0)
                        except Exception:
                            return 0.0

                    try:
                        self.risk_engine.get_position = _pos_get
                    except Exception:
                        pass
            except Exception:
                pass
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
            # expose portfolio equity getter to risk manager
            try:
                if self.risk_engine is not None:
                    try:
                        self.risk_engine.get_portfolio_equity = lambda: float(perf.get_equity())
                    except Exception:
                        pass
            except Exception:
                pass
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

        # register SuggestionMonitor to track missed trades and validity
        try:
            from traderoot.monitor.suggestion_monitor import SuggestionMonitor

            sm = SuggestionMonitor()
            try:
                sm.register(self.event_bus)
                self.suggestion_monitor = sm
                try:
                    print("[LiveEngine] SuggestionMonitor registered")
                except Exception:
                    pass
            except Exception:
                self.suggestion_monitor = None
        except Exception:
            self.suggestion_monitor = None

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
        # Optionally attach a direct market-data handler that runs strategies
        # synchronously and routes orders via the OrderRouter. Disabled by
        # default to preserve the event-driven pipeline; enable via config.
        try:
            if orouter is not None and allow_direct_market_handler:
                from traderoot.events.events import MarketDataEvent, FillEvent

                async def _direct_market_handler(event: MarketDataEvent) -> None:
                    bar = {"timestamp": event.timestamp, "symbol": event.symbol, "price": event.price}
                    for s in self.strategies:
                        try:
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
                                        logger.info("direct_market_handler routed order", extra={"order": o, "resp": resp})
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

        # Add lightweight structured logging for key event types and simple
        # runtime validation hooks (duplicate detection already in EventBus).
        try:
            from traderoot.events.events import MarketDataEvent as _MDE, SignalEvent as _SE, OrderEvent as _OE, FillEvent as _FE

            def _log_market(event: _MDE) -> None:
                try:
                    logger.info("MarketDataEvent", extra={"symbol": event.symbol, "price": event.price, "ts": getattr(event, "timestamp", None), "id": getattr(event, "_trace_id", None)})
                except Exception:
                    pass

            async def _log_signal(event: _SE) -> None:
                try:
                    logger.info("SignalEvent", extra={"symbol": getattr(event, "symbol", None), "side": getattr(event, "side", None), "qty": getattr(event, "qty", getattr(event, "quantity", None)), "reason": getattr(event, "reason", None), "id": getattr(event, "_trace_id", None)})
                except Exception:
                    pass

            async def _log_order(event: _OE) -> None:
                try:
                    # simple validation: warn if no SignalEvent subscribers exist
                    sig_handlers = list(self.event_bus.subscribers.get(_SE, []))
                    if not sig_handlers:
                        logger.warning("OrderEvent published but no SignalEvent handlers registered", extra={"order": getattr(event, "order", None), "id": getattr(event, "_trace_id", None)})
                    else:
                        logger.info("OrderEvent", extra={"order": getattr(event, "order", None), "id": getattr(event, "_trace_id", None)})
                except Exception:
                    pass

            def _log_fill(event: _FE) -> None:
                try:
                    logger.info("FillEvent", extra={"order_id": getattr(event, "order_id", None), "symbol": getattr(event, "symbol", None), "qty": getattr(event, "quantity", getattr(event, "qty", None)), "price": getattr(event, "price", None), "id": getattr(event, "_trace_id", None)})
                except Exception:
                    pass

            # subscribe logging handlers (sync or async as appropriate)
            try:
                self.event_bus.subscribe(_MDE, _log_market)
            except Exception:
                pass
            try:
                self.event_bus.subscribe(_SE, _log_signal)
            except Exception:
                pass
            try:
                self.event_bus.subscribe(_OE, _log_order)
            except Exception:
                pass
            try:
                self.event_bus.subscribe(_FE, _log_fill)
            except Exception:
                pass
        except Exception:
            pass
        # Optionally start websocket bridge (in-process) to broadcast events
        try:
            from traderoot.config.config_loader import load_config

            cfg = load_config()
            ws_cfg = getattr(getattr(cfg, "dashboard", None), "websocket", None)
            ws_enabled = bool(getattr(ws_cfg, "enabled", False)) if ws_cfg is not None else False
            ws_host = getattr(ws_cfg, "host", "0.0.0.0") if ws_cfg is not None else "0.0.0.0"
            ws_port = int(getattr(ws_cfg, "port", 8765)) if ws_cfg is not None else 8765
        except Exception:
            ws_enabled = False
            ws_host = "0.0.0.0"
            ws_port = 8765

        self._ws_bridge = None
        if ws_enabled:
            try:
                from traderoot.dashboard.websocket_bridge import WebSocketBridge

                self._ws_bridge = WebSocketBridge(self.event_bus, host=ws_host, port=ws_port)
                # start bridge (non-blocking)
                try:
                    await self._ws_bridge.start()
                    try:
                        print(f"[LiveEngine] started WebSocketBridge on {ws_host}:{ws_port}")
                    except Exception:
                        pass
                except Exception:
                    self._ws_bridge = None
            except Exception:
                self._ws_bridge = None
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
            # stop websocket bridge if running
            try:
                if getattr(self, "_ws_bridge", None) is not None:
                    try:
                        await self._ws_bridge.stop()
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

