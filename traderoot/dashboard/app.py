from __future__ import annotations

from typing import Any, Dict, List, Optional

from traderoot.research.experiment_store import ExperimentStore
from traderoot.research.experiment_api import ExperimentAPI
from traderoot.research.visualize import plot_equity_curve, plot_drawdown, plot_param_heatmap


def get_store(db_path: str = "experiments.db") -> ExperimentStore:
    return ExperimentStore(db_path=db_path)


def list_experiments(store: ExperimentStore) -> List[Dict[str, Any]]:
    return store.list_experiments()


def load_experiment(store: ExperimentStore, experiment_id: int):
    return store.load(experiment_id)


def main(db_path: str = "experiments.db") -> None:
    # Lazy import Streamlit to avoid requiring it at import time (tests won't need it)
    try:
        import streamlit as st
    except Exception:
        raise RuntimeError("Streamlit is required to run the dashboard")

    store = get_store(db_path)
    api = ExperimentAPI(store)

    st.sidebar.title("Experiment Dashboard")
    exps = api.list_experiments()
    if not exps:
        st.sidebar.info("No experiments found in store")
    ids = [e["experiment_id"] for e in exps]
    selected = st.sidebar.selectbox("Select experiment", options=ids) if ids else None

    if selected is not None:
        res = load_experiment(store, selected)
        if res is None:
            st.error("Experiment not found")
        else:
            st.header(f"Experiment {selected} — {res.strategy_name}")
            st.subheader("Metrics")
            st.json(res.metrics)

            st.subheader("Equity Curve")
            fig = plot_equity_curve(res)
            st.pyplot(fig)

            st.subheader("Drawdown")
            fig2 = plot_drawdown(res)
            st.pyplot(fig2)

    st.sidebar.header("Parameter Heatmap")
    x_param = st.sidebar.text_input("X parameter", value="lookback")
    y_param = st.sidebar.text_input("Y parameter", value="threshold")
    metric = st.sidebar.text_input("Metric", value="sharpe")
    if st.sidebar.button("Show heatmap"):
        try:
            # load full ExperimentResult objects for visualization
            objs = [store.load(e["experiment_id"]) for e in exps]
            fig = plot_param_heatmap(objs, x_param, y_param, metric)
            st.pyplot(fig)
        except Exception as exc:
            st.error(str(exc))

    # keep the store open until the app exits


if __name__ == "__main__":
    main()
