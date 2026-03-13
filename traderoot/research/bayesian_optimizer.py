from __future__ import annotations

from random import Random
from typing import Any, Dict, List, Tuple, Type

import numpy as np
from scipy import stats


class BayesianOptimizer:
    """Simplified Bayesian optimizer using a basic surrogate and acquisition.

    This implementation uses a Gaussian kernel regression surrogate (Nadaraya-Watson)
    as a lightweight approximation in place of a full Gaussian Process.
    """

    def __init__(self, strategy_lab: Any | None = None, seed: int | None = None, iterations: int = 30, init_samples: int = 5) -> None:
        self.strategy_lab = strategy_lab
        self.seed = int(seed) if seed is not None else None
        self.iterations = int(iterations)
        self.init_samples = int(init_samples)

    def _sample_random(self, rng: Random, space: Dict[str, Tuple[float, float]]) -> Dict[str, float]:
        return {k: float(rng.uniform(v[0], v[1])) for k, v in space.items()}

    def optimize(self, strategy_class: Type[Any], data: List[Dict[str, Any]], parameter_space: Dict[str, Tuple[float, float]]) -> Dict[str, float]:
        rng = Random(self.seed or 0)
        X: List[List[float]] = []
        y: List[float] = []

        def fitness(params: Dict[str, float]) -> float:
            if self.strategy_lab is None:
                return 0.0
            res = self.strategy_lab.run_strategy(strategy_class, data, params)
            return float(res.metrics.get("sharpe_ratio") or 0.0)

        # initial samples
        for _ in range(self.init_samples):
            p = self._sample_random(rng, parameter_space)
            X.append(list(p.values()))
            y.append(fitness(p))

        for _ in range(self.iterations):
            # candidate pool
            candidates = [self._sample_random(rng, parameter_space) for _ in range(50)]
            # predict with kernel regression
            if len(X) == 0:
                scores = [0.0] * len(candidates)
            else:
                X_arr = np.array(X)
                y_arr = np.array(y)
                scores = []
                for c in candidates:
                    x_c = np.array(list(c.values()))
                    # compute RBF weights
                    d2 = np.sum((X_arr - x_c) ** 2, axis=1)
                    # bandwidth heuristic
                    bw = np.median(d2) + 1e-6
                    w = np.exp(-d2 / (2.0 * (bw + 1e-6)))
                    if w.sum() == 0:
                        mu = float(np.mean(y_arr))
                    else:
                        mu = float(np.sum(w * y_arr) / np.sum(w))
                    scores.append(mu)

            # pick best candidate according to surrogate + small exploration
            best_idx = int(np.argmax(scores))
            chosen = candidates[best_idx]
            val = fitness(chosen)
            X.append(list(chosen.values()))
            y.append(val)

        best_idx = int(np.argmax(y))
        best_params = dict(zip(parameter_space.keys(), X[best_idx]))
        return best_params
