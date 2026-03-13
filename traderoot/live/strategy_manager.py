from __future__ import annotations

from typing import Any, Dict, List, Optional
from traderoot.live.strategy_runner import StrategyRunner


class StrategyManager:
    """Manage named strategies and coordinate with a StrategyRunner."""

    def __init__(self, allocator: Any | None = None) -> None:
        self._strategies: Dict[str, Any] = {}
        # StrategyRunner will be used to dispatch market data
        self.runner = StrategyRunner(strategies=[])
        self.allocator = allocator

    def register_strategy(self, name: Optional[str], strategy: Any) -> str:
        """Register a strategy under `name`. If name is None, generate one.

        Returns the actual name used.
        """
        if name is None:
            base = getattr(strategy, "__class__", type(strategy)).__name__
            idx = 1
            name = f"{base}_{idx}"
            while name in self._strategies:
                idx += 1
                name = f"{base}_{idx}"
        self._strategies[name] = strategy
        # keep runner's list in sync
        self.runner.strategies.append(strategy)
        # register with allocator (default weight 0.0) if provided
        try:
            if self.allocator is not None:
                self.allocator.allocate(name, 0.0)
        except Exception:
            pass
        return name

    def start_strategy(self, name: str) -> bool:
        s = self._strategies.get(name)
        if s is None:
            return False
        try:
            if hasattr(s, "on_start"):
                s.on_start()
        except Exception:
            pass
        return True

    def stop_strategy(self, name: str) -> bool:
        s = self._strategies.get(name)
        if s is None:
            return False
        try:
            if hasattr(s, "on_finish"):
                s.on_finish()
        except Exception:
            pass
        # remove from runner strategies if present
        try:
            if s in self.runner.strategies:
                self.runner.strategies.remove(s)
        except Exception:
            pass
        return True

    def list_strategies(self) -> List[str]:
        return list(self._strategies.keys())
