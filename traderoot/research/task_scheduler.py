from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime

from traderoot.models.experiment_result import ExperimentResult


@dataclass
class _Task:
    task_id: int
    strategy: Any
    params: Dict[str, Any]
    data: Iterable[Dict[str, Any]]
    priority: int = 0
    status: str = "pending"
    created_at: datetime = field(default_factory=datetime.utcnow)


class TaskScheduler:
    """Simple in-memory task scheduler for research experiments.

    Features:
    - queue experiment tasks
    - batch experiments efficiently
    - prioritize unfinished tasks
    - feed workers via an executor with a `run(experiments)` API
    """

    def __init__(self) -> None:
        self._next_id = 1
        self._tasks: List[_Task] = []

    def add_task(self, strategy: Any, params: Dict[str, Any], data: Iterable[Dict[str, Any]], priority: int = 0) -> int:
        tid = self._next_id
        self._next_id += 1
        t = _Task(task_id=tid, strategy=strategy, params=params or {}, data=data or [], priority=int(priority))
        self._tasks.append(t)
        return tid

    def get_pending(self) -> List[_Task]:
        return [t for t in self._tasks if t.status == "pending"]

    def get_next_batch(self, batch_size: int = 4) -> List[_Task]:
        pending = self.get_pending()
        # sort by priority desc, then by creation time
        pending_sorted = sorted(pending, key=lambda t: (-t.priority, t.created_at))
        return pending_sorted[:batch_size]

    def mark_done(self, task_ids: Iterable[int]) -> None:
        s = set(task_ids)
        for t in self._tasks:
            if t.task_id in s:
                t.status = "done"

    def mark_running(self, task_ids: Iterable[int]) -> None:
        s = set(task_ids)
        for t in self._tasks:
            if t.task_id in s:
                t.status = "running"

    def all_done(self) -> bool:
        return all(t.status == "done" for t in self._tasks)

    def remaining_count(self) -> int:
        return len([t for t in self._tasks if t.status != "done"])

    def run(self, executor: Any, batch_size: int = 4, store: Optional[Any] = None) -> List[ExperimentResult]:
        """Feed tasks to `executor` in batches. The executor must implement `run(experiments)`

        Each `experiments` entry is a tuple `(strategy, params, data)`.
        Returns a list of ExperimentResult objects for successful runs.
        """
        results: List[ExperimentResult] = []
        while True:
            batch = self.get_next_batch(batch_size)
            if not batch:
                break
            # mark running
            ids = [t.task_id for t in batch]
            self.mark_running(ids)

            exps = [(t.strategy, t.params, t.data) for t in batch]
            try:
                batch_results = executor.run(exps)
            except Exception:
                # If executor fails at batch level, try running each task individually
                batch_results = []
                for t in batch:
                    try:
                        single_res = executor.run([(t.strategy, t.params, t.data)])
                        # executor.run returns list
                        if isinstance(single_res, list):
                            batch_results.extend(single_res)
                        else:
                            batch_results.append(single_res)
                    except Exception:
                        # mark task back to pending so it can be retried later
                        t.status = "pending"
                # proceed with any successful results

            # if executor returned a list of ExperimentResult
            if batch_results:
                # assume order matches input experiments
                results.extend(batch_results)
                # mark corresponding tasks done
                # we mark tasks done in order of batch and number of results
                done_ids = [t.task_id for t in batch][: len(batch_results) ]
                self.mark_done(done_ids)
                if store is not None:
                    for r in batch_results:
                        try:
                            store.save(r)
                        except Exception:
                            pass

        return results
