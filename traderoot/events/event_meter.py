from __future__ import annotations

from typing import Any
from time import time

from traderoot.metrics.metrics_registry import get_registry, METRICS


class EventMeter:
    """Record event-level metrics using the central METRICS registry."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = bool(enabled)
        self._metrics = METRICS

    def record_publish(self, event: Any) -> None:
        if not self.enabled or self._metrics is None:
            return
        try:
            self._metrics.incr("events_published_total", 1)
            et = getattr(type(event), "__name__", str(type(event)))
            self._metrics.incr(f"events_by_type_total_{et}", 1)
        except Exception:
            pass

    def record_dispatch_latency(self, latency_ms: float, event: Any) -> None:
        if not self.enabled or self._metrics is None:
            return
        try:
            # record latency as integer ms
            self._metrics.incr("event_dispatch_latency_ms", int(latency_ms))
        except Exception:
            pass
