"""Strategy runner for live trading.

This module will bridge Strategy instances to the LiveEngine event loop,
manage per-strategy state, and submit orders via the Order Router.
"""

from __future__ import annotations

from typing import Any


class StrategyRunner:
    def __init__(self, strategy: Any, broker: Any, risk_engine: Any) -> None:
        self.strategy = strategy
        self.broker = broker
        self.risk_engine = risk_engine

    def on_tick(self, tick: dict) -> None:
        """Process an incoming market tick for the attached strategy."""
        raise NotImplementedError
