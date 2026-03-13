from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional
import importlib

from traderoot.research.experiment_runner import ExperimentRunner
from traderoot.research.experiment_store import ExperimentStore
from traderoot.models.experiment_result import ExperimentResult


def _resolve_strategy(strategy_cls_or_path: Any):
    if isinstance(strategy_cls_or_path, str):
        mod_name, cls_name = strategy_cls_or_path.rsplit('.', 1)
        mod = importlib.import_module(mod_name)
        return getattr(mod, cls_name)
    return strategy_cls_or_path


def load_param_grid(path: str) -> Dict[str, Iterable[Any]]:
    with open(path, 'r', encoding='utf-8') as f:
        if path.lower().endswith(('.yml', '.yaml')):
            try:
                import yaml as _yaml

                return _yaml.safe_load(f) or {}
            except Exception:
                # PyYAML not installed in this environment; attempt JSON fallback
                f.seek(0)
                return json.load(f) or {}
        else:
            return json.load(f) or {}


def run_experiments_from_grid(strategy_cls_or_path: Any, data: Iterable[Dict[str, Any]], grid_path: str, db_path: str = "experiments.db") -> List[ExperimentResult]:
    """Load parameter grid, run experiments, persist results, and return results list."""
    StrategyCls = _resolve_strategy(strategy_cls_or_path)
    grid = load_param_grid(grid_path)
    runner = ExperimentRunner(StrategyCls, data=data)
    results: List[ExperimentResult] = runner.run_grid(grid)

    store = ExperimentStore(db_path=db_path)
    for r in results:
        try:
            store.save(r)
        except Exception:
            pass
    store.close()

    # print a simple summary
    for r in results:
        print(f"{r.strategy_name} params={r.parameters} metrics={r.metrics}")

    return results


if __name__ == "__main__":
    # simple CLI behaviour using YAML/JSON grid file and strategy import path
    import argparse

    parser = argparse.ArgumentParser(description="Run experiments from a parameter grid and save results.")
    parser.add_argument("strategy", help="Strategy class import path, e.g. module.StrategyClass")
    parser.add_argument("grid", help="Path to YAML or JSON file with parameter grid")
    parser.add_argument("--data-json", help="Path to JSON file with data bars (optional)")
    parser.add_argument("--db", default="experiments.db", help="SQLite DB path to store results")
    args = parser.parse_args()

    data = []
    if args.data_json:
        with open(args.data_json, 'r', encoding='utf-8') as f:
            data = json.load(f)

    run_experiments_from_grid(args.strategy, data, args.grid, db_path=args.db)
