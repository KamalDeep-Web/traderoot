from __future__ import annotations

from typing import Dict, Any
import threading

try:
    from prometheus_client import Counter, Gauge, CollectorRegistry, generate_latest, start_http_server
except Exception:
    Counter = Gauge = None  # type: ignore


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: Dict[str, Any] = {}
        self._gauges: Dict[str, Any] = {}

    def incr(self, name: str, amount: int = 1) -> None:
        with self._lock:
            if Counter is None:
                # fallback no-op
                return
            if name not in self._counters:
                self._counters[name] = Counter(name, name)
            try:
                self._counters[name].inc(amount)
            except Exception:
                pass

    def set(self, name: str, value: int) -> None:
        with self._lock:
            if Gauge is None:
                return
            if name not in self._gauges:
                self._gauges[name] = Gauge(name, name)
            try:
                self._gauges[name].set(value)
            except Exception:
                pass

    def get(self, name: str) -> int:
        # not supported for Prometheus counters directly; return 0 as fallback
        return 0

    def snapshot(self):
        return {}


_REG = MetricsRegistry()


def get_registry() -> MetricsRegistry:
    return _REG


# simple module-level singleton for compatibility with existing code
METRICS = _REG
