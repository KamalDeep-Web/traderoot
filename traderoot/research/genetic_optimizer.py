from __future__ import annotations

from random import Random
from typing import Any, Dict, List, Tuple, Type

import numpy as np


class GeneticOptimizer:
    """Basic genetic parameter optimizer using StrategyLab evaluations.

    This implementation is intentionally simple: parameters are treated as
    numeric and represented as floats. Crossover averages parents' values;
    mutation perturbs by a fraction of the range.
    """

    def __init__(self, population_size: int = 30, generations: int = 20, mutation_rate: float = 0.1, seed: int | None = None, strategy_lab: Any | None = None) -> None:
        self.population_size = int(population_size)
        self.generations = int(generations)
        self.mutation_rate = float(mutation_rate)
        self.seed = int(seed) if seed is not None else None
        self.strategy_lab = strategy_lab

    def _random_param(self, rng: Random, space: Dict[str, Tuple[float, float]]) -> Dict[str, float]:
        return {k: float(rng.uniform(v[0], v[1])) for k, v in space.items()}

    def optimize(self, strategy_class: Type[Any], data: List[Dict[str, Any]], parameter_space: Dict[str, Tuple[float, float]]) -> Dict[str, float]:
        rng = Random(self.seed or 0)

        # initialize population
        pop: List[Dict[str, float]] = [self._random_param(rng, parameter_space) for _ in range(self.population_size)]

        def fitness(params: Dict[str, float]) -> float:
            if self.strategy_lab is None:
                return 0.0
            res = self.strategy_lab.run_strategy(strategy_class, data, params)
            return float(res.metrics.get("sharpe_ratio") or 0.0)

        # evaluate initial fitness
        fitness_vals = [fitness(p) for p in pop]

        for gen in range(self.generations):
            # select top 50%
            idx = np.argsort(fitness_vals)[::-1]
            topk = [pop[i] for i in idx[: max(2, len(pop) // 2)]]

            # produce children
            children: List[Dict[str, float]] = []
            while len(children) + len(topk) < self.population_size:
                a, b = rng.choice(topk), rng.choice(topk)
                child = {k: 0.5 * (a[k] + b[k]) for k in parameter_space.keys()}
                # mutate
                for k, (lo, hi) in parameter_space.items():
                    if rng.random() < self.mutation_rate:
                        span = float(hi) - float(lo)
                        child[k] = float(np.clip(child[k] + rng.uniform(-0.1 * span, 0.1 * span), lo, hi))
                children.append(child)

            pop = topk + children
            fitness_vals = [fitness(p) for p in pop]

        # return best
        best_idx = int(np.argmax(fitness_vals))
        return pop[best_idx]
