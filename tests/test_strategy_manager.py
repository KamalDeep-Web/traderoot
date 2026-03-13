from __future__ import annotations

import pytest

from traderoot.live.strategy_manager import StrategyManager
from traderoot.live.strategy_manager import StrategyManager as SMClass


class DummyStrategy:
    def __init__(self):
        self.started = False
        self.stopped = False

    def on_start(self):
        self.started = True

    def on_finish(self):
        self.stopped = True


def test_register_start_stop_list():
    mgr = StrategyManager()
    s = DummyStrategy()
    name = mgr.register_strategy(None, s)
    assert name in mgr.list_strategies()
    # runner should contain the strategy
    assert s in mgr.runner.strategies
    # start
    assert mgr.start_strategy(name) is True
    assert s.started is True
    # stop
    assert mgr.stop_strategy(name) is True
    assert s.stopped is True
    # strategy should be removed from runner
    assert s not in mgr.runner.strategies


def test_live_engine_integration(tmp_path):
    from traderoot.live.live_engine import LiveEngine

    class DummyStream:
        def __init__(self):
            self._bars = []

        async def start_stream(self, event_bus=None, interval=0.0, max_steps=None):
            return

    engine = LiveEngine(market_stream=DummyStream())
    # run engine briefly
    import asyncio

    asyncio.run(engine.run(max_steps=0))
    # engine should expose strategy_manager
    assert hasattr(engine, "strategy_manager")
    # strategy_manager may be None if an error, but should exist as attribute
