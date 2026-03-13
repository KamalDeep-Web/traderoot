from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, List

from traderoot.models.experiment_result import ExperimentResult


RESULTS_DIR = os.path.join(os.path.dirname(__file__), "results")


def _ensure_dir() -> None:
    os.makedirs(RESULTS_DIR, exist_ok=True)


def _serialize_result(result: ExperimentResult) -> Dict[str, Any]:
    return {
        "strategy_name": result.strategy_name,
        "parameters": result.parameters,
        "metrics": result.metrics,
        "equity_curve": result.equity_curve,
        "timestamp": result.timestamp.isoformat(),
    }


def save_result(result: ExperimentResult) -> str:
    """Save ExperimentResult to JSON and return path."""
    _ensure_dir()
    payload = _serialize_result(result)
    ts = result.timestamp.strftime("%Y%m%dT%H%M%S")
    safe_name = result.strategy_name.replace(" ", "_")
    fname = f"{safe_name}_{ts}.json"
    path = os.path.join(RESULTS_DIR, fname)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    return path


def load_results() -> List[Dict[str, Any]]:
    _ensure_dir()
    out = []
    for fn in sorted(os.listdir(RESULTS_DIR)):
        if not fn.endswith(".json"):
            continue
        path = os.path.join(RESULTS_DIR, fn)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                out.append(json.load(fh))
        except Exception:
            continue
    return out
