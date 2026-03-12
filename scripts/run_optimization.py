"""Demo script to run parameter optimization using EMA crossover strategy.

Usage:
    python scripts/run_optimization.py

Ensure `data/sample_data.csv` exists (timestamp,symbol,price,volume).
"""
from __future__ import annotations

import os
from trade_core.backtest.optimizer import Optimizer
from trade_core.signals.strategies.ema_cross_strategy import EMACrossStrategy


def strategy_factory(params):
    return EMACrossStrategy(short_window=int(params.get('short_window')), long_window=int(params.get('long_window')))


def main():
    param_grid = {
        "short_window": [5, 10, 20],
        "long_window": [30, 50, 100],
    }

    csv_path = os.path.join("data", "sample_data.csv")
    if not os.path.exists(csv_path):
        print(f"Sample data not found at {csv_path}. Create a CSV with headers timestamp,symbol,price,volume to run optimization.")
        return

    opt = Optimizer(strategy_factory, param_grid, mode='accelerated', speed=20.0)
    results = opt.run(csv_path)

    best = opt.best_by('sharpe_ratio')
    print("Best params:", best['params'])
    print("Best sharpe:", best['sharpe_ratio'])
    print("Best profit factor:", best['profit_factor'])

    out_csv = os.path.join("results", "optimizer_results.csv")
    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    opt.export_csv(out_csv)
    print(f"Exported results to {out_csv}")


if __name__ == '__main__':
    main()
