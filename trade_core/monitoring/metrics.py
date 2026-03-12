"""Simple in-memory metrics counters and periodic logger.

Uses only the standard library.
"""
from __future__ import annotations

import threading
import time
from typing import Dict
import logging

_logger = logging.getLogger(__name__)


class Metrics:
    """Thread-safe simple counters for the trading pipeline."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: Dict[str, int] = {
            "ticks_received": 0,
            "candles_closed": 0,
            "signals_generated": 0,
            "risk_rejections": 0,
            "orders_sent": 0,
            "orders_filled": 0,
        }

    def incr(self, key: str, amount: int = 1) -> None:
        with self._lock:
            if key not in self._counters:
                self._counters[key] = 0
            self._counters[key] += int(amount)

    def get(self, key: str) -> int:
        with self._lock:
            return int(self._counters.get(key, 0))

    def snapshot(self) -> Dict[str, int]:
        with self._lock:
            return dict(self._counters)


# singleton instance
_metrics = Metrics()


def get_metrics() -> Metrics:
    return _metrics


def _periodic_logger(interval: float = 10.0):
    while True:
        time.sleep(interval)
        snap = _metrics.snapshot()
        # compact output
        out = " ".join(f"{k}={v}" for k, v in snap.items())
        _logger.info("METRICS %s", out)


_logger_thread: threading.Thread | None = None


def start_metrics_logger(interval: float = 10.0) -> None:
    global _logger_thread
    if _logger_thread is not None and _logger_thread.is_alive():
        return
    t = threading.Thread(target=_periodic_logger, args=(interval,), daemon=True)
    t.start()
    _logger_thread = t
