from __future__ import annotations

from traderoot.dashboard.app import get_store, list_experiments, load_experiment
from traderoot.models.experiment_result import ExperimentResult
from datetime import datetime


def test_dashboard_data_loading(tmp_path):
    db = tmp_path / "ex.db"
    store = get_store(str(db))
    # create and save two simple results
    r1 = ExperimentResult(strategy_name="S", parameters={"a": 1}, metrics={"score": 1.0}, equity_curve=[100.0, 101.0], timestamp=datetime.utcnow())
    r2 = ExperimentResult(strategy_name="S", parameters={"a": 2}, metrics={"score": 2.0}, equity_curve=[100.0, 102.0], timestamp=datetime.utcnow())
    id1 = store.save(r1)
    id2 = store.save(r2)

    lst = list_experiments(store)
    assert any(item["experiment_id"] == id1 for item in lst)
    assert any(item["experiment_id"] == id2 for item in lst)

    loaded = load_experiment(store, id1)
    assert loaded is not None
    assert loaded.strategy_name == r1.strategy_name

    store.close()
