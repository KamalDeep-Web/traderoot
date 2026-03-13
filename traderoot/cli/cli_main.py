"""CLI runner relocated into `traderoot.cli` package.
This module provides `main()` used by `traderoot.cli.__main__`.
"""
from __future__ import annotations

import argparse
import asyncio
import logging


def _setup_logging():
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler.setFormatter(fmt)
    root.handlers[:] = [handler]


def run_live(args: argparse.Namespace) -> None:
    from traderoot.live.live_engine import LiveEngine
    from traderoot.data_feed.market_stream import MarketDataStream
    from traderoot.brokers.paper_broker import PaperBroker
    from traderoot.research.trade_ledger import TradeLedger
    from traderoot.portfolio.portfolio_allocator import PortfolioAllocator
    from traderoot.live.strategy_manager import StrategyManager

    mds = MarketDataStream()
    if args.file:
        try:
            import csv
            from datetime import datetime

            bars = []
            with open(args.file, "r", newline="") as fh:
                reader = csv.DictReader(fh)
                for r in reader:
                    ts = r.get("timestamp") or r.get("time")
                    bars.append({"timestamp": datetime.fromisoformat(ts) if ts else None, "symbol": r.get("symbol"), "price": float(r.get("price", 0.0))})
            mds.set_bars(bars)
        except Exception:
            pass
    else:
        mds.load_price_walk(symbol="DEMO", start_price=100.0, steps=max(1, args.steps or 10), vol=1.0, seed=42)

    broker = PaperBroker()
    ledger = TradeLedger(initial_capital=args.capital or 100000.0)
    allocator = PortfolioAllocator(args.capital or 100000.0)
    # initialize RiskManager from config and pass to LiveEngine
    try:
        from traderoot.risk.risk_manager import RiskManager

        risk_mgr = RiskManager()
    except Exception:
        risk_mgr = None

    # --- Preflight validations ---
    try:
        from traderoot.config.config_loader import load_config

        cfg = load_config()
    except Exception:
        cfg = None

    # If risk is enabled in config, ensure we have a RiskManager
    try:
        if cfg is not None and getattr(cfg, "risk", None) is not None and getattr(cfg.risk, "enabled", True):
            if risk_mgr is None:
                import logging

                logging.getLogger(__name__).error("Risk is enabled in config but RiskManager could not be initialized; aborting live run")
                return
    except Exception:
        pass

    # Ensure event store path is writable if enabled
    try:
        ev = getattr(cfg, "event_store", None)
        if ev is not None and getattr(ev, "enabled", False):
            p = getattr(ev, "path", "data/events.log")
            import os, logging

            d = os.path.dirname(p) or "."
            try:
                os.makedirs(d, exist_ok=True)
                # attempt to open for append
                with open(p, "a", encoding="utf-8"):
                    pass
            except Exception as e:
                logging.getLogger(__name__).error("Event store path not writable: %s (%s)", p, e)
                return
    except Exception:
        pass

    # attempt to load configured strategies from `traderoot.strategies`
    strategies_list = []
    try:
        from traderoot.config.config_loader import load_config
        from traderoot.strategies.strategy_manager import StrategyManager as StrategyLoader

        cfg = load_config()
        loader = StrategyLoader()
        instances = loader.load_strategies(cfg)
        if instances:
            strategies_list = instances
    except Exception:
        strategies_list = []

    # fallback demo strategy if none loaded
    if not strategies_list:
        class _DemoStrategy:
            def __init__(self):
                self._cnt = 0

            def on_bar(self, bar: dict):
                # every 10th bar submit a small market buy order
                self._cnt += 1
                if self._cnt % 10 != 0:
                    return None
                return {"symbol": bar.get("symbol"), "qty": 1, "side": "BUY", "type": "market", "price": bar.get("price")}

        strategies_list = [ _DemoStrategy() ]
    engine = LiveEngine(strategies=strategies_list, market_stream=mds, broker=broker, ledger=ledger, risk_engine=risk_mgr, portfolio_allocator=allocator)
    try:
        asyncio.run(engine.run(max_steps=args.steps))
    except Exception:
        logging.getLogger(__name__).exception("LiveEngine raised an exception")


def run_trade(args: argparse.Namespace) -> None:
    """Simple manual trade execution helper invoked via `--mode trade`.

    Expected extra args on command-line (passed via `--mode-opts` as a JSON
    string or environment) are not required for simple tests; instead we
    accept env var/manual input. For convenience, this function will look
    for attributes on `args` such as `symbol`, `side`, `qty`, and `price`.
    """
    import asyncio
    import json
    from traderoot.events.event_bus import EventBus
    from traderoot.brokers.paper_broker import PaperBroker
    from traderoot.monitor.trade_logger import TradeLogger
    from traderoot.live.order_router import OrderRouter
    from traderoot.events.events import OrderEvent

    # parse simple mode-opts if provided (JSON payload)
    opts = {}
    try:
        if getattr(args, "mode_opts", None):
            opts = json.loads(args.mode_opts)
    except Exception:
        opts = {}

    sym = opts.get("symbol") or getattr(args, "symbol", None)
    side = (opts.get("side") or getattr(args, "side", "BUY")).upper()
    qty = float(opts.get("qty") or getattr(args, "qty", 1))
    price = float(opts.get("price") or getattr(args, "price", 0.0) or 0.0)

    if not sym:
        print("No symbol provided for trade execution. Use --mode-opts '{\"symbol\":\"BTC\",...}' or pass args via environment.")
        return

    async def _run_once():
        eb = EventBus()
        eb.start()
        broker = PaperBroker()
        router = OrderRouter(broker, risk_manager=None)
        router.register(eb)
        tlog = TradeLogger(path="./logs/trades.jsonl")
        tlog.register(eb)

        # publish a manual OrderEvent which OrderRouter will honor when origin==manual_user
        evt = OrderEvent(order={"symbol": sym, "qty": qty, "quantity": qty, "side": side, "price": price}, approved=True, origin="manual_user")
        print(f"[manual] publishing manual OrderEvent for {sym} {side} qty={qty} price={price}")
        eb.publish(evt)

        # wait briefly for routing/processing
        await asyncio.sleep(0.5)
        # join queue then stop
        try:
            q = getattr(eb, "_queue", None)
            if q is not None:
                await q.join()
        except Exception:
            pass
        await eb.stop()

    try:
        asyncio.run(_run_once())
    except Exception:
        logging.getLogger(__name__).exception("manual trade execution failed")


def run_replay(args: argparse.Namespace) -> None:
    from trade_core.backtest.replay_engine import ReplayEngine
    from trade_core.analytics.performance import PerformanceTracker
    from trade_core.core.event_bus import get_event_bus

    bus = get_event_bus()
    perf = PerformanceTracker()

    replay = ReplayEngine(event_bus=bus, mode=(args.mode_opts or "accelerated"), speed=(args.speed or 10.0), debug=args.debug)
    replay.run(args.file, background=False)
    try:
        perf.print_summary()
    except Exception:
        pass


def run_simulate(args: argparse.Namespace) -> None:
    from traderoot.data_feed.market_stream import MarketDataStream
    from traderoot.research.trade_ledger import TradeLedger

    mds = MarketDataStream()
    mds.load_price_walk(symbol="SIM", start_price=10.0, steps=max(1, args.steps or 100), vol=0.5)

    async def _run():
        from traderoot.events.event_bus import EventBus

        bus = EventBus()
        bus.start()
        await mds.start_stream(event_bus=bus, interval=0.0, max_steps=args.steps)
        await bus.stop()

    try:
        asyncio.run(_run())
    except Exception:
        logging.getLogger(__name__).exception("Simulate run failed")


def run_research(args: argparse.Namespace) -> None:
    logging.getLogger(__name__).info("Research mode: see traderoot.research for experiment APIs")


def main(argv: list[str] | None = None) -> None:
    _setup_logging()
    # init metrics exporter if configured
    try:
        from traderoot.metrics.metrics_collector import initialize_metrics

        initialize_metrics()
    except Exception:
        pass
    parser = argparse.ArgumentParser(prog="traderoot")
    parser.add_argument("--mode", choices=["live", "replay", "research", "simulate"], required=True)
    parser.add_argument("--file", help="Path to data file (for replay/live)")
    parser.add_argument("--steps", type=int, help="Max steps for live/simulate", default=100)
    parser.add_argument("--capital", type=float, help="Starting capital", default=100000.0)
    parser.add_argument("--speed", type=float, help="Replay speed (accelerated)")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--mode-opts", help="mode specific option")

    args = parser.parse_args(argv)

    if args.mode == "live":
        run_live(args)
    elif args.mode == "replay":
        if not args.file:
            parser.error("--file is required for replay mode")
        run_replay(args)
    elif args.mode == "simulate":
        run_simulate(args)
    elif args.mode == "research":
        run_research(args)


if __name__ == "__main__":
    main()
