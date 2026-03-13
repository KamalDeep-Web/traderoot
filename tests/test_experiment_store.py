from __future__ import annotations

from datetime import datetime

from traderoot.models.experiment_result import ExperimentResult
from traderoot.research.experiment_store import ExperimentStore


def test_experiment_store_save_and_load():
    store = ExperimentStore(db_path=":memory:")
    res = ExperimentResult(
        strategy_name="Dummy",
        parameters={"lookback": 5},
        metrics={"sharpe": 1.23, "trades": []},
        equity_curve=[10000.0, 10050.0],
        timestamp=datetime.utcnow(),
    )

    eid = store.save(res)
    assert isinstance(eid, int)

    loaded = store.load(eid)
    assert loaded is not None
    assert loaded.strategy_name == res.strategy_name
    assert loaded.parameters == res.parameters
    assert isinstance(loaded.metrics, dict)
    assert loaded.equity_curve == res.equity_curve

    lst = store.list_experiments()
    assert any(item["experiment_id"] == eid for item in lst)

    store.close()
