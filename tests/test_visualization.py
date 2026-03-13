from __future__ import annotations

import matplotlib
matplotlib.use("Agg")

from traderoot.models.experiment_result import ExperimentResult
from traderoot.research.visualize import plot_equity_curve, plot_drawdown, plot_param_heatmap
from datetime import datetime


def make_result(eq_values):
    return ExperimentResult(strategy_name="S", parameters={"x": 1}, metrics={"sharpe": 0.5}, equity_curve=eq_values, timestamp=datetime.utcnow())


def test_plot_equity_and_drawdown_return_figures():
    r = make_result([100.0, 105.0, 102.0, 110.0])
    fig1 = plot_equity_curve(r)
    fig2 = plot_drawdown(r)
    assert fig1 is not None
    assert fig2 is not None


def test_plot_param_heatmap_returns_figure():
    results = [
        ExperimentResult(strategy_name="S", parameters={"a": 1, "b": 10}, metrics={"sharpe": 0.1}, equity_curve=[100], timestamp=datetime.utcnow()),
        ExperimentResult(strategy_name="S", parameters={"a": 2, "b": 10}, metrics={"sharpe": 0.2}, equity_curve=[100], timestamp=datetime.utcnow()),
        ExperimentResult(strategy_name="S", parameters={"a": 1, "b": 20}, metrics={"sharpe": 0.3}, equity_curve=[100], timestamp=datetime.utcnow()),
    ]
    fig = plot_param_heatmap(results, x_param="a", y_param="b", metric="sharpe")
    assert fig is not None
