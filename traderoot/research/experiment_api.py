from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime

from traderoot.research.experiment_store import ExperimentStore
from traderoot.models.experiment_result import ExperimentResult


class ExperimentAPI:
    """Query interface for persisted experiments backed by ExperimentStore."""

    def __init__(self, store: ExperimentStore) -> None:
        self.store = store

    def list_experiments(self) -> List[Dict[str, Any]]:
        return self.store.list_experiments()

    def filter_by_strategy(self, strategy_name: str) -> List[Dict[str, Any]]:
        return [e for e in self.list_experiments() if e.get("strategy_name") == strategy_name]

    def rank_by_metric(self, metric: str, top_n: Optional[int] = None, reverse: bool = True) -> List[Dict[str, Any]]:
        """Return experiments sorted by numeric `metric` in `metrics` dict.

        reverse=True yields descending (best first).
        """
        exps = self.list_experiments()
        def keyfn(e: Dict[str, Any]):
            m = e.get("metrics", {}) or {}
            val = m.get(metric)
            try:
                return float(val)
            except Exception:
                # missing or non-numeric metrics sort last
                return float("-inf") if reverse else float("inf")

        exps_sorted = sorted(exps, key=keyfn, reverse=reverse)
        if top_n is not None:
            return exps_sorted[: int(top_n) ]
        return exps_sorted

    def compare(self, id_a: int, id_b: int) -> Dict[str, Any]:
        """Compare two experiments by id and return a summary dict.

        The returned dict includes both ExperimentResult objects (when available),
        a metrics comparison with numeric differences, and the equity curves.
        """
        a = self.store.load(id_a)
        b = self.store.load(id_b)
        if a is None or b is None:
            return {"left": a, "right": b, "error": "one or both experiments not found"}

        # Build metric comparison
        metrics = {}
        keys = set(list(a.metrics.keys()) + list(b.metrics.keys()))
        for k in keys:
            va = a.metrics.get(k)
            vb = b.metrics.get(k)
            diff = None
            try:
                diff = float(va) - float(vb)
            except Exception:
                diff = None
            metrics[k] = {"a": va, "b": vb, "diff": diff}

        return {
            "left": a,
            "right": b,
            "metrics_comparison": metrics,
            "equity_curve_a": getattr(a, "equity_curve", []),
            "equity_curve_b": getattr(b, "equity_curve", []),
        }
