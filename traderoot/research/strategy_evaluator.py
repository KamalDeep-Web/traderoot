from __future__ import annotations

from typing import Any, Dict, Iterable, List

import numpy as np
import pandas as pd

from traderoot.models.experiment_result import ExperimentResult


class StrategyEvaluator:
    """Evaluate and compare multiple ExperimentResult objects."""

    def compare(self, results: Iterable[ExperimentResult]) -> pd.DataFrame:
        rows: List[Dict[str, Any]] = []
        for r in results:
            metrics = r.metrics or {}
            trades = metrics.get("trades", [])
            wins = 0
            for t in trades:
                pnl = float(t.get("pnl", 0.0)) if isinstance(t, dict) else float(getattr(t, "pnl", 0.0))
                if pnl > 0:
                    wins += 1
            win_rate = float(wins) / len(trades) if trades else 0.0
            rows.append(
                {
                    "strategy": r.strategy_name,
                    "sharpe": float(metrics.get("sharpe_ratio") or 0.0),
                    "max_drawdown": float(metrics.get("max_drawdown") or 0.0),
                    "total_return": float(metrics.get("total_return") or 0.0),
                    "win_rate": win_rate,
                }
            )

        df = pd.DataFrame(rows)
        return df
