from __future__ import annotations

from typing import Iterable
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from traderoot.research.trade_ledger import TradeLedger


def plot_equity_curve(ledger: TradeLedger) -> None:
    """Plot equity curve from a `TradeLedger` instance.

    Displays timestamps on the x-axis and equity on the y-axis.
    """
    if not ledger.timestamps or not ledger.equity_curve:
        raise ValueError("Ledger has no equity data to plot")

    dates = mdates.date2num(ledger.timestamps)
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot_date(dates, ledger.equity_curve, "-", label="Equity")
    ax.set_title("Equity Curve")
    ax.set_xlabel("Time")
    ax.set_ylabel("Equity")
    ax.grid(True)
    ax.legend()
    ax.xaxis.set_major_formatter(mdates.AutoDateFormatter(mdates.AutoDateLocator()))
    fig.autofmt_xdate()
    plt.show()


def plot_parameter_heatmap(results: Iterable[dict], param_x: str, param_y: str, metric: str) -> None:
    """Plot a heatmap of `metric` across two parameters from a list of result dicts.

    `results` may be ExperimentResult instances or plain dicts produced by
    `result_store.load_results()`.
    """
    import pandas as pd
    import numpy as np

    rows = []
    for r in results:
        if hasattr(r, "metrics"):
            params = getattr(r, "parameters", {})
            metrics = getattr(r, "metrics", {})
        else:
            params = r.get("parameters", {})
            metrics = r.get("metrics", {})
        rows.append({param_x: params.get(param_x), param_y: params.get(param_y), metric: metrics.get(metric)})

    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError("No results to plot")

    pivot = df.pivot(index=param_y, columns=param_x, values=metric)
    fig, ax = plt.subplots(figsize=(8, 6))
    c = ax.imshow(pivot.values.astype(float), aspect="auto", origin="lower", cmap="viridis")
    ax.set_xticks(range(len(pivot.columns)))
    ax.set_xticklabels([str(c) for c in pivot.columns], rotation=45)
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels([str(i) for i in pivot.index])
    ax.set_xlabel(param_x)
    ax.set_ylabel(param_y)
    ax.set_title(f"{metric} heatmap")
    fig.colorbar(c, ax=ax)
    plt.tight_layout()
    plt.show()


def plot_walk_forward_results(results: Iterable[dict]) -> None:
    """Plot final equity of each walk-forward period as a bar chart.

    `results` may be ExperimentResult instances or dicts.
    """
    import matplotlib.pyplot as plt
    import numpy as np

    vals = []
    labels = []
    for i, r in enumerate(results):
        if hasattr(r, "metrics"):
            m = r.metrics
        else:
            m = r.get("metrics", {})
        final = m.get("final_equity") or (m.get("total_return") and (1.0 + m.get("total_return"))) or None
        vals.append(float(final) if final is not None else 0.0)
        labels.append(str(i))

    fig, ax = plt.subplots(figsize=(8, 3))
    ax.bar(labels, vals)
    ax.set_title("Walk-Forward Final Equity per Period")
    ax.set_xlabel("Period")
    ax.set_ylabel("Final Equity")
    plt.tight_layout()
    plt.show()


def plot_portfolio_equity_curve(equity_curve: Iterable[float], timestamps: Iterable = None) -> None:
    import matplotlib.pyplot as plt
    if timestamps is None:
        plt.plot(list(equity_curve))
    else:
        import matplotlib.dates as mdates

        dates = mdates.date2num(list(timestamps))
        plt.plot_date(dates, list(equity_curve), "-")
        plt.gcf().autofmt_xdate()
    plt.title("Portfolio Equity")
    plt.xlabel("Time")
    plt.ylabel("Equity")
    plt.grid(True)
    plt.show()


def plot_strategy_comparison(metrics_table) -> None:
    import matplotlib.pyplot as plt
    import pandas as pd

    if not isinstance(metrics_table, pd.DataFrame):
        metrics_table = pd.DataFrame(metrics_table)

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(metrics_table["strategy"], metrics_table["sharpe"])
    ax.set_title("Strategy Sharpe Comparison")
    ax.set_xlabel("Strategy")
    ax.set_ylabel("Sharpe Ratio")
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.show()
