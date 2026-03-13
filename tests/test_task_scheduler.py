from __future__ import annotations

from traderoot.research.task_scheduler import TaskScheduler
from traderoot.models.experiment_result import ExperimentResult
from datetime import datetime


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def run(self, experiments):
        # return a simple ExperimentResult per experiment
        res = []
        for (strategy, params, data) in experiments:
            name = strategy.__name__ if hasattr(strategy, "__name__") else str(strategy)
            r = ExperimentResult(strategy_name=name, parameters=params, metrics={"ok": True}, equity_curve=[100.0], timestamp=datetime.utcnow())
            res.append(r)
        self.calls.append(experiments)
        return res


def test_scheduler_priority_and_batching():
    sched = TaskScheduler()
    class S: pass
    # add lower priority then higher
    id1 = sched.add_task(S, {}, [], priority=0)
    id2 = sched.add_task(S, {}, [], priority=10)
    batch = sched.get_next_batch(2)
    assert batch[0].task_id == id2
    assert batch[1].task_id == id1


def test_scheduler_run_feeds_executor_and_marks_done(tmp_path):
    sched = TaskScheduler()
    class S: pass
    ids = [sched.add_task(S, {"p": i}, [], priority=0) for i in range(5)]
    fake = FakeExecutor()
    results = sched.run(fake, batch_size=2)
    assert len(results) == 5
    assert sched.all_done()
    # ensure executor was called with batches of size 2 (last may be 1)
    # there should be ceil(5/2)=3 calls
    assert len(fake.calls) == 3
