from __future__ import annotations

import itertools
import heapq
from typing import Any, List, Tuple, Optional


class StrategyScheduler:
    """Lightweight priority-based scheduler for strategies and bars.

    Schedules entries as (priority, seq, (strategy, bar)). Lower `priority`
    values are executed first. FIFO ordering is preserved for identical
    priorities via the sequence counter.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[int, int, Tuple[Any, dict]]] = []
        self._seq = itertools.count()

    def schedule(self, strategy: Any, bar: dict, priority: int = 50) -> None:
        heapq.heappush(self._heap, (int(priority), next(self._seq), (strategy, bar)))

    def pop_next(self) -> Optional[Tuple[Any, dict]]:
        if not self._heap:
            return None
        _, _, payload = heapq.heappop(self._heap)
        return payload

    def peek(self) -> Optional[Tuple[Any, dict]]:
        if not self._heap:
            return None
        return self._heap[0][2]

    def clear(self) -> None:
        self._heap.clear()
