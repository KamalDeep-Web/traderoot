from __future__ import annotations

from collections import defaultdict
from typing import DefaultDict, Dict


class EventMetrics:
    """Simple in-memory event metrics collector for monitoring purposes."""

    def __init__(self) -> None:
        self._counts: DefaultDict[str, int] = defaultdict(int)
        self._gauges: Dict[str, int] = {}

    def incr(self, event_name: str, amount: int = 1) -> None:
        self._counts[event_name] += int(amount)

    def set(self, name: str, value: int) -> None:
        self._gauges[name] = int(value)

    def get(self, event_name: str) -> int:
        # prefer counts, then gauges
        if event_name in self._counts:
            return self._counts.get(event_name, 0)
        return self._gauges.get(event_name, 0)

    def snapshot(self) -> Dict[str, int]:
        out = dict(self._counts)
        out.update(self._gauges)
        return out


# module-level singleton for easy import/use
METRICS = EventMetrics()
