from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from typing import Any, Iterable, List, Tuple, Optional
import importlib
import traceback

from traderoot.models.experiment_result import ExperimentResult
from traderoot.research.experiment_runner import ExperimentRunner


def _worker_run(strategy_path: str, params: dict, data: Iterable[dict], replay_engine: Optional[Any], execution_simulator: Optional[Any], ledger_class: Optional[Any]) -> Tuple[bool, Any]:
    """Top-level worker function executed in a subprocess.

    Returns (True, ExperimentResult) on success or (False, traceback_str) on failure.
    """
    try:
        # import strategy class by path
        mod_name, cls_name = strategy_path.rsplit('.', 1)
        mod = importlib.import_module(mod_name)
        StrategyCls = getattr(mod, cls_name)

        # preserve ExperimentRunner defaults: only pass ledger_class if provided
        if ledger_class is None:
            runner = ExperimentRunner(StrategyCls, data=data, replay_engine=replay_engine, execution_simulator=execution_simulator)
        else:
            runner = ExperimentRunner(StrategyCls, data=data, replay_engine=replay_engine, execution_simulator=execution_simulator, ledger_class=ledger_class)
        res = runner.run_single(params)
        return True, res
    except Exception:
        tb = traceback.format_exc()
        return False, tb


class ParallelExecutor:
    """Execute ExperimentRunner tasks in parallel using ProcessPoolExecutor.

    experiments: iterable of (strategy_cls_or_path, params_dict, data)
    """

    def __init__(self, workers: int = 4, replay_engine: Optional[Any] = None, execution_simulator: Optional[Any] = None, ledger_class: Optional[Any] = None) -> None:
        self.workers = int(workers)
        self.replay_engine = replay_engine
        self.execution_simulator = execution_simulator
        self.ledger_class = ledger_class

    def _to_path(self, strategy_cls_or_path: Any) -> str:
        # accept either a class object or a string path
        if isinstance(strategy_cls_or_path, str):
            return strategy_cls_or_path
        try:
            return f"{strategy_cls_or_path.__module__}.{strategy_cls_or_path.__name__}"
        except Exception:
            raise ValueError("strategy must be importable class or import-path string")

    def run(self, experiments: Iterable[Tuple[Any, dict, Iterable[dict]]]) -> List[ExperimentResult]:
        """Run experiments in parallel and return ordered list of ExperimentResult.

        If a worker fails, the corresponding entry will be an Exception raised
        in the main process to surface the failure.
        """
        exps = list(experiments)
        results: List[Optional[ExperimentResult]] = [None] * len(exps)

        with ProcessPoolExecutor(max_workers=self.workers) as exe:
            futures = []
            for idx, (strategy, params, data) in enumerate(exps):
                path = self._to_path(strategy)
                fut = exe.submit(_worker_run, path, params or {}, list(data) if data is not None else [], self.replay_engine, self.execution_simulator, self.ledger_class)
                futures.append((idx, fut))

            # collect in order of submission to preserve ordering
            for idx, fut in futures:
                ok, payload = fut.result()
                if not ok:
                    # raise exception in main process with worker traceback
                    raise RuntimeError(f"Worker failed for experiment {idx}: {payload}")
                results[idx] = payload

        # all entries should be ExperimentResult
        return results  # type: ignore[return-value]
