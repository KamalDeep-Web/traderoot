from __future__ import annotations

import tempfile
import json
from traderoot.cli.run_experiment import run_experiments_from_grid
from traderoot.research.strategy import Strategy
from traderoot.research.experiment_store import ExperimentStore


class SimpleStrategy(Strategy):
    def __init__(self, **params):
        super().__init__(**params)

    def on_bar(self, bar):
        return None


def test_cli_runs_grid_and_persists(tmp_path):
    grid = {"lookback": [1, 2], "threshold": [0.1]}
    grid_file = tmp_path / "grid.json"
    grid_file.write_text(json.dumps(grid))

    db_file = tmp_path / "ex.db"
    db_path = str(db_file)
    results = run_experiments_from_grid(SimpleStrategy, data=[], grid_path=str(grid_file), db_path=db_path)
    assert isinstance(results, list)
    assert len(results) == 2

    # ensure store saved entries
    store = ExperimentStore(db_path=db_path)
    lst = store.list_experiments()
    assert len(lst) >= 2
    store.close()
