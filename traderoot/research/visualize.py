from __future__ import annotations

from typing import Any, Iterable, List, Optional
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from traderoot.models.experiment_result import ExperimentResult


def _extract_equity(result: Any) -> List[float]:
    if hasattr(result, "equity_curve"):
        return list(getattr(result, "equity_curve") or [])
    if isinstance(result, dict):
        return list(result.get("equity_curve") or [])
    raise ValueError("result must be ExperimentResult or dict with 'equity_curve'")


def plot_equity_curve(result: Any):
    """Plot equity curve and return matplotlib Figure."""
    eq = _extract_equity(result)
    if not eq:
        raise ValueError("Equity curve is empty")

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(range(len(eq)), eq, marker=".")
    ax.set_title("Equity Curve")
    ax.set_xlabel("Step")
    ax.set_ylabel("Equity")
    ax.grid(True)
    fig.tight_layout()
    return fig


def plot_drawdown(result: Any):
    """Compute drawdown from equity curve and return Figure."""
    eq = _extract_equity(result)
    if not eq:
        raise ValueError("Equity curve is empty")

    peak = -math.inf
    drawdowns = []
    for v in eq:
        if v > peak:
            peak = v
        dd = (v - peak) / peak if peak and peak != 0 else 0.0
        drawdowns.append(dd)

    fig, ax = plt.subplots(figsize=(8, 3))
    ax.fill_between(range(len(drawdowns)), drawdowns, 0.0, where=[d < 0 for d in drawdowns], color="red", alpha=0.6)
    ax.set_title("Drawdown")
    ax.set_xlabel("Step")
    ax.set_ylabel("Drawdown")
    ax.grid(True)
    fig.tight_layout()
    return fig


def plot_param_heatmap(results: Iterable[Any], x_param: str, y_param: str, metric: str = "sharpe"):
    """Create a heatmap figure of metric over two parameters and return Figure.

    `results` may be ExperimentResult objects or dicts with `parameters` and `metrics`.
    """
    import numpy as np
    import pandas as pd

    rows = []
    for r in results:
        if hasattr(r, "metrics"):
            params = getattr(r, "parameters", {}) or {}
            metrics = getattr(r, "metrics", {}) or {}
        else:
            params = r.get("parameters", {}) or {}
            metrics = r.get("metrics", {}) or {}
        rows.append({x_param: params.get(x_param), y_param: params.get(y_param), metric: metrics.get(metric)})

    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError("No results to plot")

    pivot = df.pivot(index=y_param, columns=x_param, values=metric)
    if pivot.empty:
        raise ValueError("Pivot resulted in empty data")

    fig, ax = plt.subplots(figsize=(6, 5))
    c = ax.imshow(pivot.values.astype(float), aspect="auto", origin="lower", cmap="viridis")
    ax.set_xticks(range(len(pivot.columns)))
    ax.set_xticklabels([str(c) for c in pivot.columns], rotation=45)
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels([str(i) for i in pivot.index])
    ax.set_xlabel(x_param)
    ax.set_ylabel(y_param)
    ax.set_title(f"{metric} heatmap")
    fig.colorbar(c, ax=ax)
    fig.tight_layout()
    return fig
