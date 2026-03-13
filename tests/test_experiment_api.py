from __future__ import annotations

from datetime import datetime
import pytest

from traderoot.research.experiment_store import ExperimentStore
from traderoot.research.experiment_api import ExperimentAPI
from traderoot.models.experiment_result import ExperimentResult


def make_result(name: str, metric_val: float, timestamp: datetime = None) -> ExperimentResult:
    return ExperimentResult(
        strategy_name=name,
        parameters={"p": 1},
        metrics={"score": metric_val},
        equity_curve=[100.0, 100.0 + metric_val],
        timestamp=timestamp or datetime.utcnow(),
    )


def test_experiment_api_list_and_filter_and_rank():
    store = ExperimentStore(db_path=":memory:")
    a = make_result("S1", 1.0)
    b = make_result("S2", 2.0)
    c = make_result("S1", 3.0)
    ida = store.save(a)
    idb = store.save(b)
    idc = store.save(c)

    api = ExperimentAPI(store)
    all_exps = api.list_experiments()
    assert isinstance(all_exps, list)

    s1 = api.filter_by_strategy("S1")
    assert all(item["strategy_name"] == "S1" for item in s1)

    ranked = api.rank_by_metric("score")
    # highest score first
    assert ranked[0]["strategy_name"] == "S1"

    top1 = api.rank_by_metric("score", top_n=1)
    assert len(top1) == 1

    store.close()


def test_experiment_api_compare():
    store = ExperimentStore(db_path=":memory:")
    a = make_result("S1", 5.0)
    b = make_result("S1", 2.0)
    ida = store.save(a)
    idb = store.save(b)

    api = ExperimentAPI(store)
    comp = api.compare(ida, idb)
    assert "metrics_comparison" in comp
    cmp_score = comp["metrics_comparison"].get("score")
    assert cmp_score is not None
    assert cmp_score["diff"] == pytest.approx(5.0 - 2.0)

    store.close()
