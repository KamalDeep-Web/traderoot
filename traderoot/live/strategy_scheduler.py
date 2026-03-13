from __future__ import annotations

import itertools
import heapq
from typing import Any, List, Tuple, Optional


class StrategyScheduler:
    """Lightweight priority-based scheduler for strategies.

    Usage:
      sched = StrategyScheduler()
      sched.schedule(strategy, priority=50)
      next_strategy = sched.pop_next()
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[int, int, Any]] = []
        self._seq = itertools.count()

    def schedule(self, strategy: Any, priority: int = 50) -> None:
        heapq.heappush(self._heap, (int(priority), next(self._seq), strategy))

    def pop_next(self) -> Optional[Any]:
        if not self._heap:
            return None
        _, _, strat = heapq.heappop(self._heap)
        return strat

    def peek(self) -> Optional[Any]:
        if not self._heap:
            return None
        return self._heap[0][2]

    def clear(self) -> None:
        self._heap.clear()
