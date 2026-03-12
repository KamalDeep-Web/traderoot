from __future__ import annotations

from typing import Protocol, Any, Optional
import importlib
import pkgutil
import os
import logging
from trade_core.market.candle_builder import Candle
from trade_core.core.event_bus import get_event_bus, SIGNAL_EVENT

logger = logging.getLogger(__name__)


class Strategy(Protocol):
    """Strategy interface for signal generation.

    Implement `generate` to return one of: "BUY", "SELL", "HOLD".
    """

    def generate(self, candle: Any) -> str:  # pragma: no cover - interface
        ...


class SignalEngine:
    """Receives candles and returns signals using a dynamically-loaded strategy.

    If `strategy` passed to constructor is a Strategy instance it will be used.
    If `strategy` is a string it is treated as the strategy module/class name to load.
    If `strategy` is None, the engine will attempt to auto-discover strategies
    under `trade_core.strategies` and `trade_core.signals.strategies`.
    """

    VALID = {"BUY", "SELL", "HOLD"}

    def __init__(self, strategy: Optional[object] = None) -> None:
        self._debug_signal_count = 0
        self._strategy_name = None
        self.strategy = None
        # allow passing an instantiated strategy
        if strategy is None:
            self._auto_load_strategy()
        elif hasattr(strategy, "generate"):
            self.strategy = strategy
            self._strategy_name = getattr(strategy, "__class__", type(strategy)).__name__
        elif isinstance(strategy, str):
            self._auto_load_strategy(strategy)
        else:
            # fallback to auto discovery
            self._auto_load_strategy()

    def _extract_symbol(self, candle: object) -> str:
        """Robustly extract symbol from a Candle-like object or dict."""
        try:
            # dict-like (could be wrapper {'symbol':..., 'candle':...} or raw dict)
            if isinstance(candle, dict):
                # top-level symbol
                s = candle.get("symbol") or candle.get("ticker") or candle.get("instrument")
                if s:
                    return s
                # nested candle
                inner = candle.get("candle")
                if isinstance(inner, dict):
                    return inner.get("symbol") or inner.get("ticker") or inner.get("instrument") or "UNKNOWN"
                if inner is not None:
                    return getattr(inner, "symbol", getattr(inner, "ticker", "UNKNOWN"))

            # object-like (dataclass Candle)
            s = getattr(candle, "symbol", None)
            if s:
                return s
            s = getattr(candle, "ticker", None) or getattr(candle, "instrument", None)
            if s:
                return s
        except Exception:
            pass
        return "UNKNOWN"

    def _discover_packages(self) -> list[str]:
        # prefer these package paths
        candidates = ["trade_core.strategies", "trade_core.signals.strategies"]
        found: list[str] = []
        for pkg in candidates:
            try:
                m = importlib.import_module(pkg)
                # ensure package path exists
                path = getattr(m, "__path__", None)
                if path:
                    found.append(pkg)
            except Exception:
                continue
        return found

    def _auto_load_strategy(self, name: Optional[str] = None) -> None:
        """Auto-discover and load a strategy by name or pick the first available."""
        packages = self._discover_packages()
        for pkg in packages:
            try:
                mod = importlib.import_module(pkg)
                for finder, modname, ispkg in pkgutil.iter_modules(mod.__path__):
                    # skip private modules
                    if modname.startswith("_"):
                        continue
                    full = f"{pkg}.{modname}"
                    try:
                        m = importlib.import_module(full)
                    except Exception:
                        continue
                    # find a Strategy-like class
                    for attr in dir(m):
                        if attr.startswith("_"):
                            continue
                        obj = getattr(m, attr)
                        if callable(obj):
                            # skip functions
                            continue
                        # check for class with generate method
                        try:
                            cls = obj
                            inst = None
                            if isinstance(cls, type) and hasattr(cls, "generate"):
                                # instantiate if possible
                                try:
                                    inst = cls()
                                except Exception:
                                    # try to skip constructors requiring args
                                    continue
                                self.strategy = inst
                                self._strategy_name = attr
                                logger.info("Loaded strategy %s from %s", attr, full)
                                return
                        except Exception:
                            continue
            except Exception:
                continue
        logger.info("No strategy auto-loaded; defaulting to HOLD behavior")

    def on_candle(self, candle: Candle) -> str:
        """Generate a signal for the provided candle.

        Returns one of: "BUY", "SELL", "HOLD".
        Invalid strategy outputs are mapped to "HOLD".
        """
        logger.debug("SignalEngine received candle: %s", candle)
        sig = self.strategy.generate(candle)
        sig = (sig or "HOLD").upper()
        out = sig if sig in self.VALID else "HOLD"
        logger.debug("SignalEngine generated signal: %s", out)
        # emit signal event on the bus and stdout debug (limited to first ~20 signals)
        try:
            symbol = self._extract_symbol(candle)
            payload = {"symbol": symbol, "signal": out, "strategy": self._strategy_name, "candle": candle}
            try:
                get_event_bus().publish(SIGNAL_EVENT, payload)
            except Exception:
                logger.exception("Failed to publish SIGNAL_EVENT from SignalEngine")

            if getattr(self, "_debug_signal_count", 0) < 20:
                print("[SIGNAL DEBUG]", "strategy=", self._strategy_name, "symbol=", symbol, "signal=", out)
                self._debug_signal_count += 1
        except Exception:
            logger.exception("SignalEngine debug/publish failed")
        return out
