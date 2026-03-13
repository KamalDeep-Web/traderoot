from __future__ import annotations

from collections import defaultdict
from typing import DefaultDict, Dict


class EventMetrics:
    """Simple in-memory event metrics collector for monitoring purposes."""

    def __init__(self) -> None:
        self._counts: DefaultDict[str, int] = defaultdict(int)

    def incr(self, event_name: str, amount: int = 1) -> None:
        self._counts[event_name] += int(amount)

    def get(self, event_name: str) -> int:
        return self._counts.get(event_name, 0)

    def snapshot(self) -> Dict[str, int]:
        return dict(self._counts)
