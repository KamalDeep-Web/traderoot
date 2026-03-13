from __future__ import annotations

from typing import Any, Iterable, List, Optional, Tuple
import traceback

from traderoot.models.experiment_result import ExperimentResult
from traderoot.research.parallel_executor import ParallelExecutor
from traderoot.research.experiment_runner import ExperimentRunner
from traderoot.research.experiment_store import ExperimentStore


class DistributedExecutor:
    """Coordinate experiment execution across workers.

    Uses `ParallelExecutor` to distribute tasks. On failure, falls back to
    running experiments sequentially to collect as many successful results
    as possible. Optionally accepts an `ExperimentStore` to persist results.
    """

    def __init__(self, workers: Optional[int] = None, store: Optional[ExperimentStore] = None, replay_engine: Optional[Any] = None, execution_simulator: Optional[Any] = None, ledger_class: Optional[Any] = None) -> None:
        self.workers = workers or 4
        self.store = store
        self.replay_engine = replay_engine
        self.execution_simulator = execution_simulator
        self.ledger_class = ledger_class

    def run(self, experiments: Iterable[Tuple[Any, dict, Iterable[dict]]]) -> List[ExperimentResult]:
        """Run experiments and return list of successful ExperimentResult.

        `experiments` is an iterable of (strategy_cls_or_path, params_dict, data_iterable).
        Worker failures are handled gracefully: failed experiments are retried
        sequentially in-process; any remaining failures are skipped but logged.
        """
        exps = list(experiments)
        results: List[ExperimentResult] = []

        # try fast parallel path
        pe = ParallelExecutor(workers=self.workers, replay_engine=self.replay_engine, execution_simulator=self.execution_simulator, ledger_class=self.ledger_class)
        try:
            parallel_results = pe.run(exps)
            for r in parallel_results:
                if isinstance(r, ExperimentResult):
                    results.append(r)
                    if self.store:
                        try:
                            self.store.save(r)
                        except Exception:
                            # don't fail the whole run on store errors
                            pass
            return results
        except Exception:
            # parallel execution failed; fall back to sequential per-experiment runs
            tb = traceback.format_exc()
            # best-effort logging to stderr via print
            print("Parallel execution failed, falling back to sequential. Trace:\n", tb)

        # sequential fallback
        for idx, (strategy, params, data) in enumerate(exps):
            try:
                # run single experiment synchronously
                # preserve ExperimentRunner defaults: only pass ledger_class when provided
                if self.ledger_class is None:
                    runner = ExperimentRunner(strategy, data=data, replay_engine=self.replay_engine, execution_simulator=self.execution_simulator)
                else:
                    runner = ExperimentRunner(strategy, data=data, replay_engine=self.replay_engine, execution_simulator=self.execution_simulator, ledger_class=self.ledger_class)
                res = runner.run_single(params or {})
                results.append(res)
                if self.store:
                    try:
                        self.store.save(res)
                    except Exception:
                        pass
            except Exception:
                # record failure and continue
                print(f"Experiment {idx} failed during sequential fallback:\n" + traceback.format_exc())
                continue

        return results
