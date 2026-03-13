from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List
from random import Random

import numpy as np


@dataclass
class MonteCarloTester:
    """Monte Carlo tester for trade sequence robustness."""

    num_simulations: int = 1000
    seed: int | None = None

    def simulate_trade_shuffle(self, trades: Iterable[Any]) -> Dict[str, Any]:
        """Shuffle trade order and recompute returns/drawdowns.

        Accepts `trades` as an iterable of trade-like dicts or objects with `pnl`.
        Returns distribution statistics including mean_return and worst_drawdown.
        """
        pnl_list: List[float] = []
        for t in trades:
            # t may be dict or object
            if isinstance(t, dict):
                pnl_list.append(float(t.get("pnl", 0.0)))
            else:
                pnl_list.append(float(getattr(t, "pnl", 0.0)))

        rng = Random(self.seed or 0)
        returns = []
        drawdowns = []
        n = len(pnl_list)
        if n == 0:
            return {"mean_return": 0.0, "worst_drawdown": 0.0, "median_return": 0.0, "return_distribution": []}

        for i in range(self.num_simulations):
            perm = list(pnl_list)
            rng.shuffle(perm)
            # build equity curve starting at 1.0
            eq = np.cumsum(perm) + 1.0
            total_ret = float(eq[-1] - 1.0)
            peak = np.maximum.accumulate(eq)
            with np.errstate(divide="ignore", invalid="ignore"):
                dd = (eq - peak) / peak
            worst = float(np.nanmin(dd)) if dd.size > 0 else 0.0
            returns.append(total_ret)
            drawdowns.append(worst)

        arr = np.array(returns, dtype=float)
        return {
            "mean_return": float(np.mean(arr)),
            "worst_drawdown": float(np.min(drawdowns)) if drawdowns else 0.0,
            "median_return": float(np.median(arr)),
            "return_distribution": list(arr.tolist()),
        }
